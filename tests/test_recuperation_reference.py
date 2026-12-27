import os

from dashcam.configuration import charger_configuration_supabase
from dashcam.authentification import connecter_utilisateur
from dashcam.stockage_cloud import StockageCloud


TRAJET_ID = "d807228e-eb38-4bd4-9bc4-d6ecb14053ce"


# Authentification de l'assureur
charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_A"],
    os.environ["SUPABASE_PASSWORD_A"]
)

print("Compte connecté :", utilisateur.email)

cloud = StockageCloud(supabase)


# Récupération du trajet
trajet = cloud.recuperer_trajet(TRAJET_ID)

print("\n--- Trajet de référence ---")

print("Identifiant :", trajet["id"])
print("Statut :", trajet["statut"])
print("Nombre d'images déclaré :", trajet["nombre_images"])
print("Date de début :", trajet["date_debut"])
print("Date de fin :", trajet["date_fin"])
print("Date d'expiration :", trajet["date_expiration"])


# Vérification du statut
assert trajet["statut"] == "termine"


# Récupération des empreintes
empreintes = cloud.recuperer_empreintes(TRAJET_ID)

nombre_attendu = trajet["nombre_images"]

print("\n--- Empreintes de référence ---")

print("Empreintes attendues :", nombre_attendu)
print("Empreintes récupérées :", len(empreintes))


# Vérification de la complétude
assert nombre_attendu > 0
assert len(empreintes) == nombre_attendu

print("Complétude : VALIDÉE")


# Vérification de la continuité
numeros = [
    empreinte["numero_image"]
    for empreinte in empreintes
]

assert numeros == list(range(nombre_attendu))

print("Continuité de la séquence : VALIDÉE")


# Affichage des bornes de la séquence
print("\nPremière empreinte :", empreintes[0])
print("Dernière empreinte :", empreintes[-1])

print("\nTEST DE RÉCUPÉRATION DE LA RÉFÉRENCE VALIDÉ")