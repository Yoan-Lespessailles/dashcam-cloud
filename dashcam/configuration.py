import os

from pathlib import Path
from dotenv import load_dotenv


# Chemins du projet
RACINE_PROJET = Path(__file__).resolve().parent.parent

CHEMIN_ENV = RACINE_PROJET / ".env"

DOSSIER_STOCKAGE_LOCAL = RACINE_PROJET / "stockage_local"


# Configuration vidéo
FPS_CIBLE = 30


# Configuration de la transmission
INTERVALLE_ENVOI = 0.5
TAILLE_LOT_MAX = 250
TIMEOUT_SUPABASE = 3


# Configuration Supabase
def charger_configuration_supabase():

    load_dotenv(CHEMIN_ENV)

    url = os.environ["SUPABASE_URL"]
    cle = os.environ["SUPABASE_KEY"]

    return url, cle