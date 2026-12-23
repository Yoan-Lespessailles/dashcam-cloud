import os
import argparse

from pathlib import Path
from datetime import datetime

from dashcam.configuration import (
    charger_configuration_supabase,
    DOSSIER_STOCKAGE_LOCAL
)
from dashcam.authentification import connecter_utilisateur
from dashcam.stockage_cloud import StockageCloud
from dashcam.stockage_local import StockageLocal
from dashcam.encodeur import Encodeur


# Configuration du test
parser = argparse.ArgumentParser()

parser.add_argument(
    "--scenario",
    choices=["avant", "reponse_perdue"],
    required=True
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


# Conservation de la véritable méthode RPC
rpc_original = encodeur.cloud.finaliser_trajet

tentatives = []
nombre_pannes = 0


# Injection de fautes
def rpc_avec_panne(trajet_id):

    global nombre_pannes

    tentatives.append(trajet_id)

    print(
        "\nTentative RPC finalisation :",
        len(tentatives),
        flush=True
    )

    # Vérification des données locales
    chemin_bdd = (
        DOSSIER_STOCKAGE_LOCAL
        / f"{trajet_id}.db"
    )

    stockage = StockageLocal(chemin_bdd)

    try:

        trajet_local = stockage.recuperer_trajet()
        restantes = stockage.compter()

        print(
            "Statut SQLite :",
            trajet_local["statut"],
            flush=True
        )

        print(
            "Empreintes en attente :",
            restantes,
            flush=True
        )

        assert trajet_local["statut"] == "synchronisation"
        assert restantes == 0
        assert trajet_local["nombre_images"] == 2339

    finally:

        stockage.fermer()

    # Observation du statut distant
    trajet_distant = cloud.recuperer_trajet(trajet_id)

    print(
        "Statut Supabase avant RPC :",
        trajet_distant["statut"],
        flush=True
    )

    # Vérification de la présence des empreintes
    resultat_cloud = (
        supabase.table("empreinte")
        .select("id", count="exact")
        .eq("trajet_id", trajet_id)
        .limit(1)
        .execute()
    )

    assert resultat_cloud.count == 2339

    print(
        "Empreintes présentes dans Supabase :",
        resultat_cloud.count,
        flush=True
    )

    # Scénario A : requête non envoyée
    if args.scenario == "avant" and nombre_pannes < 3:

        nombre_pannes += 1

        assert trajet_distant["statut"] == "synchronisation"

        print(
            "PANNE INJECTÉE : requête non envoyée.",
            flush=True
        )

        raise TimeoutError(
            "Interruption simulée avant la finalisation"
        )

    # Exécution réelle du RPC
    rpc_original(trajet_id)

    # Scénario B : perte de la confirmation
    if (
        args.scenario == "reponse_perdue"
        and nombre_pannes == 0
    ):

        nombre_pannes += 1

        trajet_distant = cloud.recuperer_trajet(trajet_id)

        assert trajet_distant["statut"] == "termine"

        print(
            "Finalisation exécutée dans Supabase.",
            flush=True
        )

        print(
            "PANNE INJECTÉE : confirmation perdue.",
            flush=True
        )

        raise TimeoutError(
            "Perte simulée de la confirmation finale"
        )

    print("RPC finalisation confirmé.", flush=True)


# Remplacement temporaire de la méthode
encodeur.cloud.finaliser_trajet = rpc_avec_panne


# Exécution de l'encodeur
print("Scénario :", args.scenario)

resultats = encodeur.executer(chemin_video)


# Bilan
print("\n--- Bilan de la résilience du second RPC ---")

for cle, valeur in resultats.items():
    print(f"{cle} : {valeur}")

print("Pannes injectées :", nombre_pannes)
print("Tentatives RPC :", len(tentatives))


# Vérification du rejeu
assert all(
    tentative == resultats["trajet_id"]
    for tentative in tentatives
)

print("Identifiant du trajet conservé : VALIDÉ")


# Vérification des compteurs
pannes_attendues = (
    3 if args.scenario == "avant" else 1
)

assert nombre_pannes == pannes_attendues
assert resultats["nombre_echecs_rpc"] == pannes_attendues
assert len(tentatives) == pannes_attendues + 1

assert resultats["images_attendues"] == 2339
assert resultats["images_traitees"] == 2339
assert resultats["empreintes_confirmees"] == 2339
assert resultats["empreintes_restantes"] == 0
assert resultats["nombre_echecs"] == 0

assert resultats["statut_local"] == "termine"
assert resultats["nombre_images_declare"] == 2339


# Vérification indépendante après réouverture de SQLite
trajet_id = resultats["trajet_id"]

chemin_bdd = (
    DOSSIER_STOCKAGE_LOCAL
    / f"{trajet_id}.db"
)

stockage = StockageLocal(chemin_bdd)

try:

    trajet_local = stockage.recuperer_trajet()

    assert trajet_local["statut"] == "termine"
    assert trajet_local["nombre_images"] == 2339
    assert stockage.compter() == 0
    assert stockage.verifier_integrite()

finally:

    stockage.fermer()

print("Persistance du statut final : VALIDÉE")


# Vérification indépendante dans Supabase
trajet = cloud.recuperer_trajet(trajet_id)

assert trajet["statut"] == "termine"
assert trajet["nombre_images"] == 2339

assert (
    datetime.fromisoformat(trajet["date_fin"])
    == datetime.fromisoformat(trajet_local["date_fin"])
)

resultat_cloud = (
    supabase.table("empreinte")
    .select("id", count="exact")
    .eq("trajet_id", trajet_id)
    .limit(1)
    .execute()
)

assert resultat_cloud.count == 2339

print("Empreintes en base :", resultat_cloud.count)
print("Statut Supabase :", trajet["statut"])
print("Date de fin conservée : VALIDÉE")

print("\nTEST DE RÉSILIENCE DU SECOND RPC VALIDÉ")