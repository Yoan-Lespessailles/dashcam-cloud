import os
import hashlib

from uuid import uuid4
from datetime import datetime, timezone

from dotenv import load_dotenv
from postgrest.exceptions import APIError

from dashcam.configuration import CHEMIN_ENV
from dashcam.authentification import connecter_utilisateur
from dashcam.stockage_cloud import StockageCloud


load_dotenv(CHEMIN_ENV)

# Authentification
supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_C1"],
    os.environ["SUPABASE_PASSWORD_C1"]
)

cloud = StockageCloud(supabase)

print("Compte connecté :", utilisateur.email)

# Récupération du véhicule
vehicules = cloud.recuperer_vehicules()

if not vehicules:
    raise RuntimeError("Aucun véhicule disponible.")

vehicule_id = vehicules[0]["id"]

# Création du trajet
trajet_id = cloud.creer_trajet(
    utilisateur.id,
    vehicule_id
)

print("\nTrajet créé :", trajet_id)

trajet = cloud.recuperer_trajet(trajet_id)

assert trajet["statut"] == "en_cours"

print("Statut initial :", trajet["statut"])

# Génération de trois empreintes de test
empreintes = []

for numero in range(3):

    empreintes.append({
        "id": str(uuid4()),
        "trajet_id": trajet_id,
        "numero_image": numero,
        "hash": hashlib.sha256(
            f"image_{numero}".encode()
        ).hexdigest(),
        "date_capture": datetime.now(
            timezone.utc
        ).isoformat()
    })

# Transmission des deux premières empreintes
cloud.envoyer_lot(empreintes[:2])

print("Empreintes transmises : 2 / 3")

# Fin de l'acquisition
date_fin = datetime.now(timezone.utc).isoformat()

cloud.terminer_acquisition(
    trajet_id,
    date_fin,
    3
)

trajet = cloud.recuperer_trajet(trajet_id)

assert trajet["statut"] == "synchronisation"
assert trajet["nombre_images"] == 3

print("Statut :", trajet["statut"])
print("Nombre d'images attendu :", trajet["nombre_images"])

# Tentative de finalisation prématurée
try:

    cloud.finaliser_trajet(trajet_id)

except APIError as erreur:

    if (
        erreur.code != "P0001"
        or "Nombre incorrect" not in str(erreur.message)
    ):
        raise

    print("Finalisation prématurée : REFUSÉE")

else:

    raise AssertionError(
        "La finalisation aurait dû être refusée."
    )

assert (
    cloud.recuperer_trajet(trajet_id)["statut"]
    == "synchronisation"
)

# Transmission de la dernière empreinte
cloud.envoyer_lot(empreintes[2:])

print("Empreintes transmises : 3 / 3")

# Vérification du contenu distant
distantes = cloud.relire_lot(
    trajet_id,
    [0, 1, 2]
)

assert cloud.verifier_lot(empreintes, distantes)

print("Conformité des empreintes : VALIDÉE")

# Finalisation
cloud.finaliser_trajet(trajet_id)

trajet = cloud.recuperer_trajet(trajet_id)

assert trajet["statut"] == "termine"

print("Statut final :", trajet["statut"])
print("Date d'expiration :", trajet["date_expiration"])

# Vérification de l'idempotence
cloud.terminer_acquisition(
    trajet_id,
    date_fin,
    3
)

cloud.finaliser_trajet(trajet_id)

assert (
    cloud.recuperer_trajet(trajet_id)["statut"]
    == "termine"
)

print("Répétition des appels RPC : VALIDÉE")

print("\nTEST DU CYCLE DE VIE PYTHON VALIDÉ")