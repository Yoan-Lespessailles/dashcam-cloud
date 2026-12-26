"""Smart Dashcam : interface web de l'assureur."""

import streamlit as st

from dashcam.authentification import (
    connecter_utilisateur,
    deconnecter_utilisateur,
)
from dashcam.profil_assureur import verifier_profil_assureur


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
