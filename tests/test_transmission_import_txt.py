import os
import hashlib
import argparse

from pathlib import Path
from datetime import datetime
from tempfile import TemporaryDirectory

from dashcam.configuration import charger_configuration_supabase
from dashcam.authentification import connecter_utilisateur
from dashcam.encodeur import Encodeur


# Configuration
parser = argparse.ArgumentParser()

parser.add_argument(
    "--coupure",
    action="store_true",
    help="Activer le scénario de coupure réseau"
)

args = parser.parse_args()

CADENCE = 30

NOMBRE_EMPREINTES = (
    1800 if args.coupure else 300
)

VEHICULE_ID = "e2d74c7f-5948-470f-b3c3-1a09cf12933c"


# Génération des empreintes de référence
empreintes = [
    hashlib.sha256(
        f"Image {numero}".encode()
    ).hexdigest()
    for numero in range(NOMBRE_EMPREINTES)
]


# Authentification
charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_C1"],
    os.environ["SUPABASE_PASSWORD_C1"]
)

print("Compte connecté :", utilisateur.email)


# Initialisation de l'encodeur
encodeur = Encodeur(
    supabase,
    utilisateur.id,
    VEHICULE_ID
)


# Création du fichier TXT temporaire
with TemporaryDirectory() as dossier:

    chemin_txt = Path(dossier) / "empreintes.txt"

    chemin_txt.write_text(
        "\n".join(empreintes) + "\n",
        encoding="utf-8"
    )

    print("\n--- Configuration du test ---")

    print("Fichier TXT :", chemin_txt.name)
    print("Empreintes générées :", NOMBRE_EMPREINTES)
    print("Cadence :", CADENCE, "empreintes/s")

    print(
        "Durée théorique :",
        NOMBRE_EMPREINTES / CADENCE,
        "secondes"
    )

    # Exécution de l'encodeur
    resultats = encodeur.executer_txt(
        chemin_txt,
        cadence=CADENCE
    )


# Affichage des résultats
print("\n--- Bilan de l'encodeur ---")

for cle, valeur in resultats.items():

    print(f"{cle} : {valeur}")


trajet_id = resultats["trajet_id"]


# T3.1 - Vérification du traitement
assert resultats["source"] == "txt"

assert (
    resultats["images_traitees"]
    == NOMBRE_EMPREINTES
)

print("\nT3.1 - Traitement complet : VALIDÉ")


# T3.2 - Vérification de la transmission
assert (
    resultats["empreintes_confirmees"]
    == NOMBRE_EMPREINTES
)

print("T3.2 - Transmission complète : VALIDÉ")


# Récupération des empreintes dans Supabase
# Récupération paginée des empreintes
donnees_cloud = []

TAILLE_PAGE = 500

debut = 0

while True:

    page = (
        supabase.table("empreinte")
        .select(
            "numero_image, hash, "
            "date_capture, date_reception"
        )
        .eq("trajet_id", trajet_id)
        .order("numero_image")
        .range(
            debut,
            debut + TAILLE_PAGE - 1
        )
        .execute()
    ).data

    donnees_cloud.extend(page)

    if len(page) < TAILLE_PAGE:
        break

    debut += TAILLE_PAGE

print(
    "\nEmpreintes présentes dans Supabase :",
    len(donnees_cloud)
)


# T3.3 - Vérification du stockage distant
assert len(donnees_cloud) == NOMBRE_EMPREINTES

print("T3.3 - Stockage cloud : VALIDÉ")


# T3.4 - Vérification de la numérotation
numeros_cloud = [
    ligne["numero_image"]
    for ligne in donnees_cloud
]

assert numeros_cloud == list(
    range(NOMBRE_EMPREINTES)
)

print("T3.4 - Numérotation et séquence : VALIDÉ")


# T3.5 - Vérification de l'intégrité
hashs_cloud = [
    ligne["hash"]
    for ligne in donnees_cloud
]

assert hashs_cloud == empreintes

print("T3.5 - Intégrité des empreintes : VALIDÉ")


# T3.6 - Vérification de l'horodatage
dates_capture = []

for ligne in donnees_cloud:

    assert ligne["date_capture"] is not None
    assert ligne["date_reception"] is not None

    date_capture = datetime.fromisoformat(
        ligne["date_capture"]
    )

    date_reception = datetime.fromisoformat(
        ligne["date_reception"]
    )

    assert date_capture.utcoffset() is not None
    assert date_reception.utcoffset() is not None

    dates_capture.append(date_capture)


assert dates_capture == sorted(dates_capture)

duree_capture = (
    dates_capture[-1] - dates_capture[0]
).total_seconds()

print(
    "Durée entre première et dernière acquisition :",
    round(duree_capture, 3),
    "secondes"
)

print("T3.6 - Horodatage : VALIDÉ")


# T3.7 - Vérification de la file SQLite
assert resultats["empreintes_restantes"] == 0

print("T3.7 - File SQLite vidée : VALIDÉ")


# T3.8 - Vérification du cycle de vie
trajet_cloud = (
    supabase.table("trajet")
    .select("*")
    .eq("id", trajet_id)
    .single()
    .execute()
).data

assert resultats["statut_local"] == "termine"

assert trajet_cloud["statut"] == "termine"

assert trajet_cloud["date_fin"] is not None

assert (
    resultats["nombre_images_declare"]
    == NOMBRE_EMPREINTES
)

print("T3.8 - Finalisation du trajet : VALIDÉ")

# Vérification du scénario de coupure réseau
if args.coupure:

    print("\n--- Vérification de la résilience ---")

    print(
        "Échecs de transmission :",
        resultats["nombre_echecs"]
    )

    print(
        "Échecs RPC :",
        resultats["nombre_echecs_rpc"]
    )

    assert resultats["nombre_echecs"] > 0, (
        "Aucun échec de transmission détecté : "
        "la coupure réseau n'a pas été démontrée."
    )

    assert (
        resultats["empreintes_confirmees"]
        == NOMBRE_EMPREINTES
    )

    assert resultats["empreintes_restantes"] == 0

    assert hashs_cloud == empreintes

    assert trajet_cloud["statut"] == "termine"

    print("Reprise des transmissions : VALIDÉE")
    print("Absence de pertes : VALIDÉE")
    print("Absence de doublons : VALIDÉE")
    print("Intégrité après reconnexion : VALIDÉE")

    print("\nTEST DE RÉSILIENCE TXT VALIDÉ")

print("\n--- Bilan final ---")

print("Trajet :", trajet_id)
print("Empreintes initiales :", NOMBRE_EMPREINTES)
print("Empreintes dans le cloud :", len(donnees_cloud))
print("Empreintes restantes :", resultats["empreintes_restantes"])
print("Statut cloud :", trajet_cloud["statut"])
print("Tests validés : 8 / 8")

print("\nTEST DE TRANSMISSION TXT VALIDÉ")