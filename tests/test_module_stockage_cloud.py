import os
import hashlib

from uuid import uuid4
from datetime import datetime, timezone

from dashcam.configuration import charger_configuration_supabase
from dashcam.authentification import connecter_utilisateur
from dashcam.stockage_cloud import StockageCloud


# Authentification
charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_C1"],
    os.environ["SUPABASE_PASSWORD_C1"]
)

cloud = StockageCloud(supabase)


# Test 1 : récupération des véhicules
vehicules = cloud.recuperer_vehicules()

assert len(vehicules) == 1

print("TEST RÉCUPÉRATION VÉHICULES VALIDÉ")

vehicule_id = vehicules[0]["id"]


# Test 2 : création du trajet
trajet_id = cloud.creer_trajet(
    utilisateur.id,
    vehicule_id
)

print("Trajet créé :", trajet_id)
print("TEST CRÉATION TRAJET VALIDÉ")


# Création de trois empreintes
lot = []

for numero in range(3):

    lot.append({
        "id": str(uuid4()),
        "trajet_id": trajet_id,
        "numero_image": numero,
        "hash": hashlib.sha256(
            str(numero).encode()
        ).hexdigest(),
        "date_capture": datetime.now(timezone.utc).isoformat()
    })


# Test 3 : transmission
cloud.envoyer_lot(lot)

print("TEST TRANSMISSION VALIDÉ")


# Test 4 : relecture et conformité
distantes = cloud.relire_lot(
    trajet_id,
    [0, 1, 2]
)

assert cloud.verifier_lot(lot, distantes)

print("TEST RELECTURE ET CONFORMITÉ VALIDÉ")


# Test 5 : retransmission
cloud.envoyer_lot(lot)

distantes = cloud.relire_lot(
    trajet_id,
    [0, 1, 2]
)

assert len(distantes) == 3
assert cloud.verifier_lot(lot, distantes)

print("TEST RETRANSMISSION SANS DOUBLON VALIDÉ")


print("\nMODULE STOCKAGE CLOUD VALIDÉ")