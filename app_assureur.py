"""Smart Dashcam : interface web de l'assureur."""

import streamlit as st

from dashcam.authentification import (
    connecter_utilisateur,
    deconnecter_utilisateur,
)
from dashcam.profil_assureur import verifier_profil_assureur
from dashcam.consultation_assureur import (
    lire_trajets_assureur, etat_reference, nom_conducteur, nom_vehicule,
)
from dashcam.selection_video import EXTENSIONS_VIDEO, inspecter_video
from dashcam.verification_assureur import identite_video, verifier_video_assureur
from dashcam.historique import (
    STATUTS, formater_date, formater_duree_trajet, libelle_statut, nombre_declare,
)


st.set_page_config(
    page_title="Smart Dashcam - Assureur",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .block-container {
        max-width: 1280px;
        padding-top: 3rem;
        padding-bottom: 2rem;
    }
    .stButton button, .stFormSubmitButton button {
        min-height: 44px;
        border-radius: 9px;
    }
    @media (max-width: 700px) {
        .block-container {
            padding: 1.5rem 1rem;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def fermer_session(client):
    """Fermer la session distante lorsque possible, sans bloquer la sortie."""
    try:
        deconnecter_utilisateur(client)
    except Exception:
        return False
    return True


def afficher_connexion():
    _, centre, _ = st.columns([1, 1.4, 1])

    with centre:
        st.subheader("Connexion")

        with st.form("connexion_assureur", clear_on_submit=True):
            email = st.text_input(
                "Adresse e-mail",
                placeholder="assureur@exemple.com",
            )
            mot_de_passe = st.text_input(
                "Mot de passe",
                type="password",
                placeholder="Votre mot de passe",
            )
            connexion = st.form_submit_button(
                "Se connecter",
                type="primary",
                width="stretch",
            )

        if not connexion:
            return

        if not email.strip() or not mot_de_passe:
            st.warning("Veuillez renseigner vos identifiants.")
            return

        client = None
        try:
            with st.spinner("Connexion en cours..."):
                client, utilisateur = connecter_utilisateur(
                    email.strip(), mot_de_passe
                )
        except Exception:
            st.error(
                "Connexion impossible. Vérifiez vos identifiants "
                "et votre connexion réseau."
            )
            return

        try:
            autorise = verifier_profil_assureur(client, utilisateur.id)
        except Exception:
            fermer_session(client)
            st.error(
                "Impossible de vérifier le profil assureur. "
                "Vérifiez votre connexion réseau."
            )
            return

        if not autorise:
            fermer_session(client)
            st.error("Ce compte ne possède pas de profil assureur.")
            return

        # Ne conserver le client authentifié qu'après contrôle du profil.
        st.session_state.session_assureur = (client, utilisateur)
        st.rerun()


def afficher_accueil(client, utilisateur):
    gauche, droite = st.columns([3, 1])
    with gauche:
        st.header("Tableau de bord")
        st.caption("Consultation des trajets et vérification d'intégrité")
    with droite:
        with st.expander("👤 Mon compte"):
            st.write("**Profil assureur**")
            st.caption(utilisateur.email)

            if st.button("Se déconnecter", width="stretch"):
                fermeture_confirmee = fermer_session(client)
                st.session_state.clear()
                if not fermeture_confirmee:
                    st.session_state.deconnexion_locale = True
                st.rerun()

    st.success("Accès assureur autorisé.")
    if st.session_state.get("consultation_ouverte", False):
        if st.button("Retour au tableau de bord"):
            st.session_state.consultation_ouverte = False
            st.session_state.pop("trajet_selectionne", None)
            st.session_state.pop("verification_assureur", None)
            st.rerun()
        afficher_consultation(client, utilisateur)
    elif st.button("Consulter les trajets", type="primary"):
        st.session_state.consultation_ouverte = True
        st.rerun()



def changer_page(delta):
    st.session_state.page_assureur = max(
        0, st.session_state.get("page_assureur", 0) + delta
    )


def afficher_selection_video(client, trajet):
    """Contrôler le fichier puis lancer la vérification à la demande."""
    st.divider()
    st.subheader("Vidéo à authentifier")
    st.caption(
        "Sélectionnez la vidéo à examiner. "
        "Le fichier est traité sur le serveur de l'application, "
        "sans transmission à Supabase."
    )
    fichier = st.file_uploader(
        "Choisissez une vidéo",
        type=list(EXTENSIONS_VIDEO),
        accept_multiple_files=False,
        key=f"video_assureur_{trajet['id']}",
    )
    valides = None
    identite = None
    if fichier is not None:
        try:
            with st.spinner("Contrôle du fichier vidéo..."):
                with fichier.getbuffer() as contenu:
                    valides = inspecter_video(fichier.name, contenu)
                    identite = identite_video(trajet["id"], fichier.name, contenu)
        except ValueError as erreur:
            st.error(str(erreur))
        except Exception:
            st.error("Impossible de contrôler le fichier vidéo.")

        if valides is not None:
            st.success("Vidéo lisible. Contrôle préalable validé.")
            with st.container(border=True):
                st.write(f"Fichier : {valides['nom']}")
                st.write(f"Taille : {valides['taille'] / 1024:.2f} Kio")
                st.write(f"Résolution : {valides['largeur']} × {valides['hauteur']}")
                st.write(f"Cadence : {valides['fps']:.2f} FPS")
                nombre = valides["images_annoncees"]
                st.write(f"Images annoncées : {nombre if nombre is not None else 'Inconnu'}")
                duree = valides["duree_estimee_s"]
                if duree is not None:
                    st.caption(f"Durée estimée : {duree:.2f} s")
                if nombre is not None and nombre != trajet["nombre_images"]:
                    st.warning(
                        "Le nombre d'images annoncé diffère de la référence. "
                        "La vérification reste possible."
                    )
            st.caption(
                "Le contrôle préalable ne prouve pas l'intégrité de la vidéo."
            )

    # Ne jamais afficher un verdict d'un autre fichier ou d'un autre trajet.
    conserve = st.session_state.get("verification_assureur")
    if valides is None or conserve is None or conserve["identite"] != identite:
        st.session_state.pop("verification_assureur", None)

    if st.button(
        "Vérifier l'intégrité",
        type="primary",
        disabled=valides is None,
        key=f"verifier_video_{trajet['id']}",
    ):
        st.session_state.pop("verification_assureur", None)
        with st.spinner("Vérification d'intégrité en cours..."):
            with fichier.getbuffer() as contenu:
                resultat = verifier_video_assureur(client, trajet, fichier.name, contenu)
        st.session_state.verification_assureur = {
            "identite": identite,
            "resultat": resultat,
        }

    conserve = st.session_state.get("verification_assureur")
    if conserve is not None:
        afficher_verdict(conserve["resultat"])


def afficher_verdict(resultat):
    """Verdict et bilan minimal ; le diagnostic détaillé sera ajouté en A5."""
    st.divider()
    st.subheader("Résultat de la vérification")
    verdict = resultat["verdict"]
    if verdict == "CONFORME":
        st.success("Verdict : CONFORME")
    elif verdict == "NON CONFORME":
        st.error("Verdict : NON CONFORME")
    else:
        st.warning("Verdict : VÉRIFICATION IMPOSSIBLE")
        st.write(resultat["motif"])
        return

    st.write(f"Images attendues : {resultat['images_attendues']}")
    st.write(f"Images analysées : {resultat['images_analysees']}")
    st.write(f"Images conformes : {resultat['images_conformes']}")
    st.write(f"Images divergentes : {resultat['nombre_divergences']}")
    st.write(f"Images manquantes : {resultat['nombre_manquantes']}")
    st.write(f"Images supplémentaires : {resultat['nombre_supplementaires']}")
    st.caption("Le verdict porte sur les images comparées à la référence cloud.")


def afficher_consultation(client, utilisateur):
    st.divider()
    st.subheader("Recherche des trajets")
    # Vérifier à nouveau le profil avant chaque consultation. La RLS
    # continue d'appliquer les autorisations indépendamment de ce contrôle.
    try:
        autorise = verifier_profil_assureur(client, utilisateur.id)
    except Exception:
        st.session_state.pop("verification_assureur", None)
        st.error("Impossible de vérifier le profil assureur.")
        return
    if not autorise:
        fermer_session(client)
        st.session_state.clear()
        st.rerun()

    if "page_assureur" not in st.session_state:
        st.session_state.page_assureur = 0
    if "filtres_assureur" not in st.session_state:
        st.session_state.filtres_assureur = {}

    trajet_selectionne = st.session_state.get("trajet_selectionne")
    if trajet_selectionne:
        if st.button("Retour aux résultats"):
            st.session_state.pop("trajet_selectionne", None)
            st.session_state.pop("verification_assureur", None)
            st.rerun()
        try:
            lignes, _ = lire_trajets_assureur(client, trajet_id=trajet_selectionne)
        except Exception:
            st.session_state.pop("verification_assureur", None)
            st.error("Impossible de récupérer ce trajet.")
            return
        if not lignes:
            st.session_state.pop("verification_assureur", None)
            st.warning("Ce trajet n'est plus disponible.")
            return
        trajet = lignes[0]
        st.subheader("Détail du trajet")
        st.code(trajet["id"], language=None)
        a, b = st.columns(2)
        with a:
            st.write(f"Conducteur : {nom_conducteur(trajet)}")
            st.caption(f"UUID conducteur : {trajet['conducteur_id']}")
            st.write(f"Véhicule : {nom_vehicule(trajet)}")
            st.write(f"Statut : {libelle_statut(trajet.get('statut'))}")
            st.write(f"Empreintes déclarées : {nombre_declare(trajet.get('nombre_images'))}")
        with b:
            st.write(f"Début : {formater_date(trajet.get('date_debut'))}")
            st.write(f"Fin : {formater_date(trajet.get('date_fin'))}")
            st.write(f"Durée : {formater_duree_trajet(trajet.get('date_debut'), trajet.get('date_fin'))}")
            st.write(f"Expiration : {formater_date(trajet.get('date_expiration'))}")
        eligible, motif = etat_reference(trajet)
        (st.success if eligible else st.warning)(motif)
        if eligible:
            st.caption("Le décodeur devra encore contrôler la complétude et l'intégrité de la référence.")
            afficher_selection_video(client, trajet)
        else:
            st.session_state.pop("verification_assureur", None)
        return

    # Les clés des widgets restent stables entre deux recherches.
    # Les critères soumis sont conservés séparément des saisies en cours.
    filtres = st.session_state.filtres_assureur
    for cle, valeur in (
        ("filtre_assureur_trajet", filtres.get("trajet_id") or ""),
        ("filtre_assureur_conducteur", filtres.get("conducteur_id") or ""),
        ("filtre_assureur_plaque", filtres.get("immatriculation") or ""),
        ("filtre_assureur_statut", filtres.get("statut") or "tous"),
    ):
        if cle not in st.session_state:
            st.session_state[cle] = valeur

    with st.form("filtres_assureur_form"):
        a, b = st.columns(2)
        with a:
            trajet_id = st.text_input(
                "UUID du trajet",
                placeholder="UUID du trajet",
                key="filtre_assureur_trajet",
            )
            conducteur_id = st.text_input(
                "UUID du conducteur",
                placeholder="UUID du conducteur",
                key="filtre_assureur_conducteur",
            )
        with b:
            immatriculation = st.text_input(
                "Immatriculation",
                placeholder="CT 564 YY",
                key="filtre_assureur_plaque",
            )
            statut = st.selectbox(
                "Statut du trajet", ["tous", *STATUTS],
                format_func=lambda x: "Tous les statuts" if x == "tous" else STATUTS[x],
                key="filtre_assureur_statut",
            )
        rechercher = st.form_submit_button("Rechercher", type="primary")
    if rechercher:
        st.session_state.filtres_assureur = {
            "trajet_id": trajet_id.strip() or None,
            "conducteur_id": conducteur_id.strip() or None,
            "immatriculation": immatriculation.strip() or None,
            "statut": None if statut == "tous" else statut,
        }
        st.session_state.page_assureur = 0

    if st.button("Actualiser les résultats"):
        st.session_state.page_assureur = 0

    # Rendre visibles les critères réellement soumis, pas les modifications
    # non validées du formulaire. Utile aussi pour synchroniser les tests UI.
    filtres = st.session_state.filtres_assureur
    criteres = []
    for cle, libelle in (
        ("trajet_id", "trajet"),
        ("conducteur_id", "conducteur"),
        ("immatriculation", "immatriculation"),
        ("statut", "statut"),
    ):
        valeur = filtres.get(cle)
        if valeur:
            if cle == "statut":
                valeur = STATUTS[valeur]
            criteres.append(f"{libelle}={valeur}")
    resume = "Critères soumis : " + (" | ".join(criteres) or "aucun filtre")

    try:
        lignes, suivants = lire_trajets_assureur(
            client, page=st.session_state.page_assureur,
            **st.session_state.filtres_assureur
        )
    except ValueError as erreur:
        st.warning(str(erreur))
        st.caption(resume)
        return
    except Exception:
        st.error("Impossible de consulter les trajets. Vérifiez votre connexion réseau.")
        st.caption(resume)
        return

    st.caption(f"Page {st.session_state.page_assureur + 1}")
    if not lignes:
        st.info("Aucun trajet ne correspond à la recherche.")
    for trajet in lignes:
        with st.container(border=True):
            a, b, c = st.columns([2, 2, 1])
            with a:
                st.write(nom_conducteur(trajet))
                st.write(nom_vehicule(trajet))
                st.code(trajet["id"], language=None)
            with b:
                st.write(f"Début : {formater_date(trajet.get('date_debut'))}")
                st.write(f"Statut : {libelle_statut(trajet.get('statut'))}")
                st.caption(f"Empreintes déclarées : {nombre_declare(trajet.get('nombre_images'))}")
            with c:
                if st.button("Voir le trajet", key=f"voir_{trajet['id']}", width="stretch"):
                    st.session_state.trajet_selectionne = trajet["id"]
                    st.rerun()

    a, _, b = st.columns([1, 3, 1])
    with a:
        st.button("Précédent", disabled=st.session_state.page_assureur == 0,
                  on_click=changer_page, args=(-1,))
    with b:
        st.button("Suivant", disabled=not suivants, on_click=changer_page, args=(1,))
    st.caption(resume)


if "session_assureur" not in st.session_state:
    st.session_state.session_assureur = None

st.title("🛡️ Smart Dashcam")
st.caption("Application assureur")
st.divider()

if st.session_state.pop("deconnexion_locale", False):
    st.warning(
        "Session locale fermée. La déconnexion distante n'a pas pu "
        "être confirmée."
    )

if st.session_state.session_assureur is None:
    afficher_connexion()
else:
    afficher_accueil(*st.session_state.session_assureur)
