from supabase import create_client
from supabase.client import ClientOptions

from dashcam.configuration import (
    charger_configuration_supabase,
    TIMEOUT_SUPABASE
)


def connecter_utilisateur(email, mot_de_passe):

    url, cle = charger_configuration_supabase()

    supabase = create_client(
        url,
        cle,
        options=ClientOptions(
            postgrest_client_timeout=TIMEOUT_SUPABASE
        )
    )

    auth = supabase.auth.sign_in_with_password({
        "email": email,
        "password": mot_de_passe
    })

    return supabase, auth.user


def deconnecter_utilisateur(supabase):

    supabase.auth.sign_out()