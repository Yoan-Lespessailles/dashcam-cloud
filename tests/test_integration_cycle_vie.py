import os
import argparse

from pathlib import Path

from dashcam.configuration import charger_configuration_supabase
from dashcam.authentification import connecter_utilisateur
from dashcam.stockage_cloud import StockageCloud
from dashcam.encodeur import Encodeur

parser = argparse.ArgumentParser()

parser.add_argument(
    "--coupure",
    action="store_true",
    help="Test avec une coupure réseau"
)

args = parser.parse_args()

# Authentification
charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_C1"],
    os.environ["SUPABASE_PASSWORD_C1"]
)

cloud = StockageCloud(supabase)

vehicules = cloud.recuperer_vehicules()

assert len(vehicules) == 1

vehicule_id = vehicules[0]["id"]


# Vidéo de référence
chemin_video = (
    Path(__file__).parent
    / "videos_test"
    / "video_test_30fps.mp4"
)


# Initialisation de l'encodeur
encodeur = Encodeur(
    supabase,
    utilisateur.id,
    vehicule_id
)


# Exécution
resultats = encodeur.executer(chemin_video)


print("\n--- Bilan de l'encodeur ---")

for cle, valeur in resultats.items():

    print(f"{cle} : {valeur}")


# Comptage indépendant dans Supabase
resultat_cloud = (
    supabase.table("empreinte")
    .select("id", count="exact")
    .eq("trajet_id", resultats["trajet_id"])
    .limit(1)
    .execute()
)

print("Empreintes en base :", resultat_cloud.count)


# Vérification
assert resultats["images_attendues"] == 2339
assert resultats["images_traitees"] == 2339
assert resultats["empreintes_confirmees"] == 2339
assert resultats["empreintes_restantes"] == 0
if args.coupure:

    assert resultats["nombre_echecs"] > 0
else:

    assert resultats["nombre_echecs"] == 0
assert resultat_cloud.count == 2339

# Vérification du cycle de vie local
assert resultats["statut_local"] == "termine"
assert resultats["nombre_images_declare"] == 2339
assert resultats["nombre_echecs_rpc"] == 0

print("Cycle de vie local : VALIDÉ")

# Vérification indépendante dans Supabase
trajet = cloud.recuperer_trajet(
    resultats["trajet_id"]
)

assert trajet["statut"] == "termine"
assert trajet["nombre_images"] == 2339
assert trajet["date_fin"] is not None
assert trajet["date_expiration"] is not None

print("Cycle de vie distant : VALIDÉ")
print("Statut Supabase :", trajet["statut"])
print("Date de fin :", trajet["date_fin"])
print("Date d'expiration :", trajet["date_expiration"])

print("\nTEST D'INTÉGRATION DU CYCLE DE VIE VALIDÉ")

print("\nTEST D'INTÉGRATION DE L'ENCODEUR VALIDÉ")