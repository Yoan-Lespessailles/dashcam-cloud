import os

from pathlib import Path

from dashcam.configuration import charger_configuration_supabase
from dashcam.authentification import connecter_utilisateur
from dashcam.decodeur import Decodeur


TRAJET_ID = "d807228e-eb38-4bd4-9bc4-d6ecb14053ce"

CHEMIN_VIDEO = (
    Path(__file__).parent
    / "videos_test"
    / "video_test_30fps.mp4"
)


# Authentification de l'assureur
charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_A"],
    os.environ["SUPABASE_PASSWORD_A"]
)

print("Compte connecté :", utilisateur.email)
print("Vidéo analysée :", CHEMIN_VIDEO.name)


# Initialisation du décodeur
decodeur = Decodeur(supabase)


# Vérification de la vidéo originale
resultats = decodeur.verifier_video(
    TRAJET_ID,
    CHEMIN_VIDEO
)


# Affichage des résultats
print("\n--- Bilan du décodeur ---")

for cle, valeur in resultats.items():

    print(f"{cle} : {valeur}")


# Vérification des résultats attendus
assert resultats["verdict"] == "CONFORME", resultats

assert resultats["images_attendues"] == 2339
assert resultats["images_analysees"] == 2339
assert resultats["images_conformes"] == 2339

assert resultats["nombre_divergences"] == 0
assert resultats["nombre_manquantes"] == 0
assert resultats["nombre_supplementaires"] == 0

assert resultats["taux_conformite"] == 100

print("\nTEST DE VERIFICATION VIDEO ORIGINALE VALIDE")