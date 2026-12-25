import os

from pathlib import Path

from dashcam.configuration import charger_configuration_supabase
from dashcam.authentification import connecter_utilisateur
from dashcam.encodeur import Encodeur
from dashcam.decodeur import Decodeur


# Configuration
CHEMIN_VIDEO = (
    Path(__file__).parent
    / "videos_test"
    / "video_test_30fps.mp4"
)

VEHICULE_ID = "e2d74c7f-5948-470f-b3c3-1a09cf12933c"

NOMBRE_IMAGES_ATTENDUES = 2339


assert CHEMIN_VIDEO.is_file()


# Authentification du conducteur
charger_configuration_supabase()

supabase, conducteur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_C1"],
    os.environ["SUPABASE_PASSWORD_C1"]
)

print("Conducteur connecté :", conducteur.email)


# Exécution de l'encodeur
encodeur = Encodeur(
    supabase,
    conducteur.id,
    VEHICULE_ID
)

print("\n--- Encodage de la vidéo ---")

resultats_encodeur = encodeur.executer(
    CHEMIN_VIDEO
)


# Bilan de l'encodeur
print("\n--- Bilan de l'encodeur ---")

for cle, valeur in resultats_encodeur.items():

    print(f"{cle} : {valeur}")


trajet_id = resultats_encodeur["trajet_id"]


# T5.1 - Source vidéo
assert resultats_encodeur["source"] == "video"

assert resultats_encodeur["fps_video"] == 30

print("\nT5.1 - Source vidéo : VALIDÉ")


# T5.2 - Acquisition complète
assert (
    resultats_encodeur["images_traitees"]
    == NOMBRE_IMAGES_ATTENDUES
)

print("T5.2 - Acquisition complète : VALIDÉ")


# T5.3 - Transmission complète
assert (
    resultats_encodeur["empreintes_confirmees"]
    == NOMBRE_IMAGES_ATTENDUES
)

print("T5.3 - Transmission complète : VALIDÉ")


# T5.4 - File SQLite
assert (
    resultats_encodeur["empreintes_restantes"]
    == 0
)

print("T5.4 - File SQLite vidée : VALIDÉ")


# T5.5 - Finalisation du trajet
assert (
    resultats_encodeur["statut_local"]
    == "termine"
)

trajet_cloud = (
    supabase.table("trajet")
    .select("*")
    .eq("id", trajet_id)
    .single()
    .execute()
).data

assert trajet_cloud["statut"] == "termine"

print("T5.5 - Finalisation du trajet : VALIDÉ")


# Authentification de l'assureur
supabase_assureur, assureur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_A"],
    os.environ["SUPABASE_PASSWORD_A"]
)

print("\nAssureur connecté :", assureur.email)


# Vérification de la vidéo
decodeur = Decodeur(supabase_assureur)

print("\n--- Vérification de la vidéo ---")

resultats_decodeur = decodeur.verifier_video(
    trajet_id,
    CHEMIN_VIDEO
)


# Bilan du décodeur
print("\n--- Bilan du décodeur ---")

for cle, valeur in resultats_decodeur.items():

    print(f"{cle} : {valeur}")


# T5.6 - Vérification complète
assert (
    resultats_decodeur["images_analysees"]
    == NOMBRE_IMAGES_ATTENDUES
)

assert (
    resultats_decodeur["images_conformes"]
    == NOMBRE_IMAGES_ATTENDUES
)

print("\nT5.6 - Vérification complète : VALIDÉ")


# T5.7 - Absence d'anomalies
assert resultats_decodeur["nombre_divergences"] == 0

assert resultats_decodeur["nombre_manquantes"] == 0

assert resultats_decodeur["nombre_supplementaires"] == 0

print("T5.7 - Absence d'anomalies : VALIDÉ")


# T5.8 - Verdict final
assert resultats_decodeur["verdict"] == "CONFORME"

print("T5.8 - Verdict du décodeur : VALIDÉ")


print("\n--- Bilan final ---")

print("Trajet :", trajet_id)

print("Tests validés : 8 / 8")

print("TEST DE NON-RÉGRESSION VIDÉO VALIDÉ")