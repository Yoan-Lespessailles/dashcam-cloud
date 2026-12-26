import streamlit as st
from io import StringIO
import time
import os

from dashcam.gestionnaire_trajet import GestionnaireTrajet
from dashcam.lecture_empreintes import (
    lire_empreintes_flux
)
from dashcam.authentification import (
    connecter_utilisateur,
    deconnecter_utilisateur
)
from dashcam.stockage_cloud import StockageCloud
from dashcam.reprise import lister_trajets_recuperables


# Configuration de la page
st.set_page_config(
    page_title="Smart Dashcam - Conducteur",
    page_icon="🚘",
    layout="centered",
    initial_sidebar_state="collapsed"
)


# Personnalisation de l'interface mobile
st.markdown(
    """
    <style>

    .block-container {
        max-width: 480px;
        padding-top: 2rem;
        padding-bottom: 2rem;
        padding-left: 1rem;
        padding-right: 1rem;
    }

    .stButton button,
    .stFormSubmitButton button {
        width: 100%;
        min-height: 48px;
        border-radius: 12px;
        font-size: 16px;
    }

    .stTextInput input {
        min-height: 48px;
        font-size: 16px;
    }

    h1 {
        font-size: 28px !important;
    }

    h2 {
        font-size: 22px !important;
    }

    h3 {
        font-size: 18px !important;
    }

    @media (max-width: 480px) {

        .block-container {
            padding-top: 1.5rem;
            padding-left: 1rem;
            padding-right: 1rem;
        }

    }

    </style>
    """,
    unsafe_allow_html=True
)


# Initialisation de la session
if "supabase" not in st.session_state:

    st.session_state.supabase = None

if "utilisateur" not in st.session_state:

    st.session_state.utilisateur = None

if "profil" not in st.session_state:

    st.session_state.profil = None

if "gestionnaire" not in st.session_state:

    st.session_state.gestionnaire = None

if "debut_trajet" not in st.session_state:

    st.session_state.debut_trajet = None

# Formatage du chronomètre
def formater_duree(duree):

    secondes = int(duree)

    heures, reste = divmod(secondes, 3600)

    minutes, secondes = divmod(reste, 60)

    return (
        f"{heures:02d}:"
        f"{minutes:02d}:"
        f"{secondes:02d}"
    )


# Affichage dynamique du trajet
@st.fragment(run_every=0.5)
def afficher_suivi_trajet():

    gestionnaire = st.session_state.gestionnaire

    if gestionnaire.est_termine():

        st.rerun()

    etat = gestionnaire.lire_etat()

    duree = (
        time.monotonic()
        - st.session_state.debut_trajet
    )

    st.subheader("Reprise de synchronisation" if gestionnaire.mode_reprise else "Trajet en cours")

    # Statut de l'acquisition
    if etat["statut"] == "preparation":

        st.info("Initialisation du trajet...")

    elif etat["statut"] == "en_cours":

        if gestionnaire.arret_demande():

            st.info("Arrêt demandé. Finalisation de l'acquisition...")

        else:

            st.success("Acquisition en cours")

    elif etat["statut"] == "synchronisation":

        st.info("Synchronisation des empreintes...")

    elif etat["statut"] == "fin_acquisition":

        st.info("Fin d'acquisition enregistrée.")

    elif etat["statut"] == "erreur":

        st.warning("Une erreur a été détectée.")

    # Ce statut reflète les opérations Supabase, pas le Wi-Fi lui-même.
    if etat["etat_cloud"] == "indisponible":
        st.warning(
            "Synchronisation cloud indisponible. "
            "Les empreintes restent conservées localement."
        )
    elif etat["etat_cloud"] == "disponible":
        if etat["nombre_reprises_cloud"] > 0:
            st.success("Synchronisation cloud rétablie.")
        else:
            st.success("Synchronisation cloud disponible.")
    else:
        st.caption("Synchronisation cloud : en attente de confirmation.")

    if gestionnaire.mode_test_reseau:
        with st.expander("Simulation réseau (mode test)", expanded=True):
            coupure = gestionnaire.coupure_simulee_active()
            st.caption("Simulation locale des échecs d'appels Supabase.")
            if st.button(
                "Rétablir le cloud" if coupure else "Simuler une coupure cloud",
                disabled=etat["trajet_id"] is None,
                width="stretch"
            ):
                gestionnaire.simuler_coupure(not coupure)
                st.rerun()

    if not gestionnaire.mode_reprise:
        # Arrêt coopératif : l'encodeur conserve la responsabilité
        # de la persistance et de la finalisation.
        arret_autorise = (
            etat["statut"] == "en_cours"
            and 0 < etat["empreintes_traitees"] < etat["images_attendues"]
            and not gestionnaire.arret_demande()
        )

        if st.button(
            "Arrêter le trajet",
            type="primary",
            width="stretch",
            disabled=not arret_autorise
        ):

            if gestionnaire.demander_arret():

                st.info("Arrêt demandé. Les empreintes acquises seront synchronisées.")

            st.rerun()

    # Chronomètre
    st.metric(
        "Temps écoulé",
        formater_duree(duree)
    )

    # Progression
    attendues = etat["images_attendues"]

    traitees = etat["empreintes_traitees"]

    numerateur = etat["empreintes_confirmees"] if gestionnaire.mode_reprise else traitees

    progression = (
        min(numerateur / attendues, 1.0)
        if attendues > 0
        else 0.0
    )

    st.progress(
        progression,
        text=f"Progression : {progression * 100:.0f} %"
    )

    st.caption(
        f"{numerateur} / {attendues} empreintes"
    )

    # Indicateurs
    with st.container(border=True):

        st.metric(
            "Empreintes traitées",
            traitees
        )

        st.metric(
            "Empreintes confirmées",
            etat["empreintes_confirmees"]
        )

        st.metric(
            "Empreintes non confirmées",
            etat["empreintes_non_confirmees"]
        )

    with st.container(border=True):

        st.metric(
            "Lots transmis",
            etat["nombre_lots"]
        )

        st.metric(
            "Échecs de transmission",
            etat["nombre_echecs"]
        )

        st.metric(
            "Échecs RPC",
            etat["nombre_echecs_rpc"]
        )

    if etat["cadence"] is not None:

        st.metric(
            "Cadence cible",
            f"{etat['cadence']:.1f} empreintes/s"
        )

    if etat["trajet_id"] is not None:

        with st.expander("Informations du trajet"):

            st.code(
                etat["trajet_id"],
                language=None
            )

def afficher_bilan_trajet(gestionnaire):

    try:

        resultat = gestionnaire.recuperer_resultat()

    except Exception as erreur:

        if gestionnaire.mode_reprise:
            st.error("Impossible de reprendre ce trajet. Les données locales restent conservées.")
            if st.button("Retour à l'accueil", type="primary", width="stretch"):
                st.session_state.gestionnaire = None
                st.session_state.debut_trajet = None
                st.rerun()
            return
        st.error(
            f"Impossible de terminer le trajet : "
            f"{erreur}"
        )

    else:

        if gestionnaire.mode_reprise:
            afficher_resultat_reprise(resultat)
            return

        st.subheader("Bilan du trajet")

        if (
            resultat["statut_local"] == "termine"
            and resultat["empreintes_restantes"] == 0
            and resultat["empreintes_confirmees"]
                == resultat["images_traitees"]
        ):

            st.success(
                "Trajet terminé et synchronisé."
            )

        else:

            st.warning(
                "Trajet non entièrement synchronisé. "
                "Les données locales sont conservées."
            )

        if resultat.get("arret_volontaire", False):

            st.info("Acquisition arrêtée volontairement.")

            st.caption(
                f"{resultat['images_traitees']} empreintes acquises "
                f"sur {resultat['images_attendues']} prévues."
            )

        st.caption("Identifiant du trajet")

        st.code(
            resultat["trajet_id"],
            language=None
        )

        st.metric(
            "Empreintes traitées",
            resultat["images_traitees"]
        )

        st.metric(
            "Empreintes confirmées",
            resultat["empreintes_confirmees"]
        )

        st.metric(
            "Empreintes en attente",
            resultat["empreintes_restantes"]
        )

        st.metric(
            "Lots transmis",
            resultat["nombre_lots"]
        )

        st.metric(
            "Durée totale",
            f"{resultat['duree_totale_s']:.2f} s"
        )

        st.metric("Échecs de transmission", resultat["nombre_echecs"])
        st.metric("Échecs RPC", resultat["nombre_echecs_rpc"])
        st.metric("Reprises cloud", resultat["nombre_reprises_cloud"])

        if resultat["statut_local"] != "termine":
            st.info("Une reprise de synchronisation sera nécessaire.")

        st.write(
            "Statut du trajet :",
            resultat["statut_local"]
        )

    if st.button(
        "Préparer un nouveau trajet",
        type="primary",
        width="stretch"
    ):

        st.session_state.gestionnaire = None

        st.session_state.debut_trajet = None

        st.rerun()

def afficher_resultat_reprise(resultat):
    st.subheader("Bilan de la reprise")
    if (
        resultat["statut_final"] == "termine"
        and resultat["empreintes_restantes"] == 0
        and resultat["empreintes_confirmees_totales"] == resultat["nombre_images"]
    ):
        st.success("Synchronisation reprise et trajet terminé.")
    else:
        st.warning("Reprise incomplète. Les données locales sont conservées.")

    st.caption("Identifiant du trajet")
    st.code(resultat["trajet_id"], language=None)
    st.metric("Empreintes du trajet", resultat["nombre_images"])
    st.metric("Confirmées avant la reprise", resultat["empreintes_confirmees_avant"])
    st.metric("Confirmées pendant la reprise", resultat["empreintes_confirmees"])
    st.metric("Empreintes confirmées", resultat["empreintes_confirmees_totales"])
    st.metric("Empreintes en attente", resultat["empreintes_restantes"])
    st.metric("Échecs de transmission", resultat["nombre_echecs"])
    st.metric("Échecs RPC", resultat["nombre_echecs_rpc"])
    st.metric("Durée de la reprise", f"{resultat['duree_reprise_s']:.2f} s")
    st.write("Statut du trajet :", resultat["statut_final"])
    if st.button("Retour à l'accueil", type="primary", width="stretch"):
        st.session_state.gestionnaire = None
        st.session_state.debut_trajet = None
        st.rerun()


# En-tête
st.title("🚘 Smart Dashcam")

st.caption("Application conducteur")


# Écran de connexion
if st.session_state.utilisateur is None:

    st.divider()

    st.subheader("Connexion")

    with st.form(
        "formulaire_connexion",
        clear_on_submit=True
    ):

        email = st.text_input(
            "Adresse e-mail",
            placeholder="conducteur@exemple.com"
        )

        mot_de_passe = st.text_input(
            "Mot de passe",
            type="password",
            placeholder="Votre mot de passe"
        )

        connexion = st.form_submit_button(
            "Se connecter",
            type="primary",
            width="stretch"
        )

    if connexion:

        if not email.strip() or not mot_de_passe:

            st.warning(
                "Veuillez renseigner vos identifiants."
            )

        else:

            client = None

            try:

                with st.spinner("Connexion en cours..."):

                    client, utilisateur = (
                        connecter_utilisateur(
                            email.strip(),
                            mot_de_passe
                        )
                    )

                    # Vérification du profil conducteur
                    profil = (
                        client.table("conducteur")
                        .select("id, nom, prenom")
                        .eq("id", utilisateur.id)
                        .execute()
                    ).data

                    if not profil:

                        deconnecter_utilisateur(client)

                        st.error(
                            "Ce compte ne possède pas "
                            "de profil conducteur."
                        )

                    else:

                        st.session_state.supabase = client

                        st.session_state.utilisateur = (
                            utilisateur
                        )

                        st.session_state.profil = profil[0]

                        st.rerun()

            except Exception:

                if client is not None:

                    try:

                        deconnecter_utilisateur(client)

                    except Exception:

                        pass

                st.error(
                    "Connexion impossible. "
                    "Vérifiez vos identifiants "
                    "et votre connexion réseau."
                )

    st.stop()


# Utilisateur authentifié
supabase = st.session_state.supabase

utilisateur = st.session_state.utilisateur

profil = st.session_state.profil

gestionnaire = st.session_state.gestionnaire

trajet_en_cours = (
    gestionnaire is not None
    and not gestionnaire.est_termine()
)

# Gestion du compte
with st.expander("👤 Mon compte"):

    st.write(
        f"**{profil['prenom']} {profil['nom']}**"
    )

    st.caption(utilisateur.email)

    if st.button(
        "Se déconnecter",
        width="stretch",
        disabled=trajet_en_cours
    ):

        try:

            deconnecter_utilisateur(supabase)

        except Exception:

            pass

        st.session_state.clear()

        st.rerun()

# Affichage du trajet actif ou de son bilan
if gestionnaire is not None:

    st.divider()

    if gestionnaire.est_termine():

        afficher_bilan_trajet(gestionnaire)

    else:

        afficher_suivi_trajet()

    st.stop()

# Accueil conducteur
st.subheader(
    f"Bienvenue, {profil['prenom']}"
)

st.divider()


# Récupération des véhicules
cloud = StockageCloud(supabase)

try:

    with st.spinner("Récupération de vos véhicules..."):

        vehicules = cloud.recuperer_vehicules()

except Exception:

    st.error(
        "Impossible de récupérer vos véhicules. "
        "Vérifiez votre connexion réseau."
    )

    st.stop()


# Sélection du véhicule
st.subheader("Mon véhicule")

if not vehicules:

    st.info(
        "Aucun véhicule n'est associé "
        "à votre compte."
    )

    st.stop()


# Choix du véhicule
vehicule = st.selectbox(

    "Choisissez votre véhicule",

    options=vehicules,

    format_func=lambda v: (
        f"{v['marque']} {v['modele']}"
        f" - {v['immatriculation']}"
    )
)


# Informations sur le véhicule
with st.container(border=True):

    st.subheader(
        f"🚗 {vehicule['marque']} "
        f"{vehicule['modele']}"
    )

    st.caption("Immatriculation")

    st.write(
        f"**{vehicule['immatriculation']}**"
    )


st.success("Véhicule sélectionné.")

# Trajets récupérables du conducteur et du véhicule sélectionné.
# La lecture seule de SQLite ne dépend pas du contenu du fichier vidéo/TXT.
recuperables = lister_trajets_recuperables(utilisateur.id, vehicule["id"])
if recuperables:
    st.divider()
    with st.expander("Trajets à synchroniser", expanded=False):
        st.warning(f"{len(recuperables)} trajet(s) à synchroniser.")
        trajet_reprise = st.selectbox(
            "Choisissez le trajet à reprendre",
            options=[t["trajet_id"] for t in recuperables],
            format_func=lambda identifiant: next(
                f"{t['date_fin']} | "
                f"{t['empreintes_restantes']} en attente | {identifiant}"
                for t in recuperables if t["trajet_id"] == identifiant
            ),
            key="trajet_reprise"
        )
        local = next(t for t in recuperables if t["trajet_id"] == trajet_reprise)
        st.code(trajet_reprise, language=None)
        st.metric("Empreintes à synchroniser", local["empreintes_restantes"])
        st.caption("Statut local : " + local["statut"])
        if st.button("Reprendre la synchronisation", type="primary", width="stretch"):
            try:
                gestionnaire = GestionnaireTrajet(
                    supabase, utilisateur.id, vehicule["id"],
                    mode_test_reseau=os.getenv("DASHCAM_MODE_TEST_RESEAU") == "1"
                )
                gestionnaire.reprendre(trajet_reprise)
                st.session_state.gestionnaire = gestionnaire
                st.session_state.debut_trajet = time.monotonic()
            except Exception:
                st.error("Impossible de reprendre ce trajet. Actualisez la page et réessayez.")
            else:
                st.rerun()

# Préparation d'un nouveau trajet
st.divider()

st.subheader("Nouveau trajet")

source = st.radio(
    "Source d'acquisition",
    options=["video", "txt"],
    format_func=lambda choix: (
        "Simulation vidéo"
        if choix == "video"
        else "Fichier d'empreintes TXT"
    )
)


# Initialisation
fichier = None
cadence = None
empreintes = None
demarrage_autorise = False


# Source vidéo
if source == "video":

    st.caption(
        "Sélectionnez une vidéo pour simuler "
        "la caméra embarquée."
    )

    fichier = st.file_uploader(
        "Choisissez une vidéo",
        type=["mp4", "avi", "mkv", "mov"],
        key="source_video"
    )

    if fichier is not None:

        if fichier.size > 0:

            demarrage_autorise = True

        else:

            st.error(
                "Le fichier sélectionné est vide."
            )


# Source TXT
else:

    st.caption(
        "Sélectionnez un fichier contenant "
        "une empreinte SHA-256 par ligne."
    )

    fichier = st.file_uploader(
        "Choisissez un fichier TXT",
        type=["txt"],
        key="source_txt"
    )

    if fichier is not None:

        try:

            contenu = fichier.getvalue().decode("utf-8")

            with StringIO(
                contenu,
                newline=None
            ) as flux_txt:

                empreintes = lire_empreintes_flux(
                    flux_txt
                )

            demarrage_autorise = True

            st.success(
                f"{len(empreintes)} empreintes valides."
            )

        except UnicodeDecodeError:

            st.error(
                "Le fichier doit être encodé en UTF-8."
            )

        except ValueError as erreur:

            st.error(str(erreur))

    cadence = st.selectbox(
        "Cadence simulée (empreintes/s)",
        options=[15, 25, 30, 50],
        index=2
    )


# Informations sur le fichier sélectionné
if fichier is not None and demarrage_autorise:

    with st.container(border=True):

        st.write(f"**{fichier.name}**")

        st.caption(
            f"Taille : "
            f"{fichier.size / 1024 / 1024:.2f} Mo"
        )

        st.success("Fichier sélectionné.")

# Lancement du trajet
if st.button(
    "Démarrer le trajet",
    type="primary",
    width="stretch",
    disabled=not demarrage_autorise
):

    try:

        gestionnaire = GestionnaireTrajet(
            supabase,
            utilisateur.id,
            vehicule["id"],
            mode_test_reseau=os.getenv("DASHCAM_MODE_TEST_RESEAU") == "1"
        )

        debut_trajet = time.monotonic()

        gestionnaire.demarrer(
            source,
            fichier.name,
            fichier.getvalue(),
            cadence if source == "txt" else 30
        )

        st.session_state.gestionnaire = gestionnaire

        st.session_state.debut_trajet = debut_trajet

    except Exception as erreur:

        st.error(
            f"Impossible de démarrer le trajet : "
            f"{erreur}"
        )

    else:

        st.rerun()

