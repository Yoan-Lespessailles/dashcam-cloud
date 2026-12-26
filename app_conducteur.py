import streamlit as st
from io import StringIO

from dashcam.lecture_empreintes import (
    lire_empreintes_flux
)

from dashcam.authentification import (
    connecter_utilisateur,
    deconnecter_utilisateur
)

from dashcam.stockage_cloud import StockageCloud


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


# Gestion du compte
with st.expander("👤 Mon compte"):

    st.write(
        f"**{profil['prenom']} {profil['nom']}**"
    )

    st.caption(utilisateur.email)

    if st.button(
        "Se déconnecter",
        width="stretch"
    ):

        try:

            deconnecter_utilisateur(supabase)

        except Exception:

            pass

        st.session_state.clear()

        st.rerun()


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


# Préparation du lancement
if st.button(
    "Démarrer le trajet",
    type="primary",
    width="stretch",
    disabled=not demarrage_autorise
):

    st.info(
        "Source sélectionnée. "
        "L'intégration de l'encodeur sera "
        "réalisée à la prochaine étape."
    )