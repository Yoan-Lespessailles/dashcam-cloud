import os
import signal
import argparse
import re

from pathlib import Path
from unittest.mock import patch

from dashcam.configuration import (
    charger_configuration_supabase,
    DOSSIER_STOCKAGE_LOCAL
)

from dashcam.authentification import connecter_utilisateur
from dashcam.stockage_local import StockageLocal
from dashcam.stockage_cloud import StockageCloud
from dashcam.transmission import Transmission
from dashcam.encodeur import Encodeur


# Configuration du test
NOMBRE_ATTENDU = 600
DEBUT_COUPURE = 300

TRAJET_REFERENCE = "e9435bad-3d7e-4c3d-9a61-0f5c6c4f1a9d"

CHEMIN_VIDEO = (
    Path(__file__).parent
    / "videos_test"
    / "video_test_30fps.mp4"
)


# Paramètres
parser = argparse.ArgumentParser()

parser.add_argument(
    "--reprise",
    type=Path,
    help="Journal du trajet interrompu"
)

args = parser.parse_args()


# Authentification
charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_C1"],
    os.environ["SUPABASE_PASSWORD_C1"]
)

cloud = StockageCloud(supabase)


# ==================================================
# PHASE 1 : INTERRUPTION BRUTALE
# ==================================================

if args.reprise is None:

    vehicules = cloud.recuperer_vehicules()

    assert len(vehicules) == 1

    # Conservation des méthodes originales
    enregistrer_original = StockageLocal.enregistrer
    envoyer_original = StockageCloud.envoyer_lot


    def enregistrer_avec_interruption(self, empreinte):

        # Véritable écriture et commit SQLite
        enregistrer_original(self, empreinte)

        if empreinte[2] == NOMBRE_ATTENDU - 1:

            print(
                "Images persistées :", NOMBRE_ATTENDU,
                flush=True
            )

            print(
                "ARRÊT BRUTAL APRÈS COMMIT SQLITE",
                flush=True
            )

            os.kill(os.getpid(), signal.SIGKILL)


    def envoyer_avec_coupure(self, lot):

        if any(
            e["numero_image"] >= DEBUT_COUPURE
            for e in lot
        ):

            raise ConnectionError(
                "Réseau indisponible (simulation)"
            )

        return envoyer_original(self, lot)


    encodeur = Encodeur(
        supabase,
        utilisateur.id,
        vehicules[0]["id"]
    )

    with patch.object(
        StockageLocal,
        "enregistrer",
        enregistrer_avec_interruption
    ), patch.object(
        StockageCloud,
        "envoyer_lot",
        envoyer_avec_coupure
    ):

        encodeur.executer(CHEMIN_VIDEO)


# ==================================================
# PHASE 2 : REPRISE DES TRANSMISSIONS
# ==================================================

else:

    journal = args.reprise.read_text(
        encoding="utf-8"
    )

    correspondance = re.search(
        r"Trajet créé : ([0-9a-fA-F-]+)",
        journal
    )

    if correspondance is None:
        raise RuntimeError("Trajet introuvable.")

    assert "ARRÊT BRUTAL APRÈS COMMIT SQLITE" in journal

    trajet_id = correspondance.group(1)

    chemin_bdd = (
        DOSSIER_STOCKAGE_LOCAL
        / f"{trajet_id}.db"
    )

    if not chemin_bdd.is_file():
        raise FileNotFoundError(chemin_bdd)

    stockage = StockageLocal(chemin_bdd)

    try:

        # Vérification de l'intégrité SQLite
        assert stockage.verifier_integrite()

        print("Intégrité SQLite : VALIDÉE")

        locales = stockage.lire_lot(
            taille_max=NOMBRE_ATTENDU
        )

        distantes = cloud.recuperer_empreintes(
            trajet_id
        )

        print("\n--- Avant reprise ---")

        print("Trajet :", trajet_id)
        print("Empreintes SQLite :", len(locales))
        print("Empreintes Supabase :", len(distantes))

        assert len(locales) > 0
        assert len(distantes) > 0

        # Référence issue de l'ancienne architecture
        reference = cloud.recuperer_empreintes(
            TRAJET_REFERENCE
        )[:NOMBRE_ATTENDU]

        numeros_attendus = list(range(NOMBRE_ATTENDU))

        assert len(reference) == NOMBRE_ATTENDU

        assert [
            e["numero_image"] for e in reference
        ] == numeros_attendus

        reference_indexee = {
            e["numero_image"]: e["hash"]
            for e in reference
        }

        # Vérification avant reprise
        ensemble = {}

        for empreinte in locales + distantes:

            numero = empreinte["numero_image"]

            assert numero in reference_indexee

            assert empreinte["hash"] == reference_indexee[numero]

            ensemble[numero] = empreinte["hash"]

        assert ensemble == reference_indexee

        print("Séquence avant reprise : CONFORME")

        # Reprise avec le module Transmission
        transmission = Transmission(
            chemin_bdd,
            cloud
        )

        print("\n--- Reprise des transmissions ---")

        while stockage.compter() > 0:

            nombre = transmission.transmettre_lot(
                stockage
            )

            assert nombre > 0

            print(
                f"Lot confirmé : {nombre} empreintes | "
                f"File restante : {stockage.compter()}"
            )

        # Vérification finale
        finales = cloud.recuperer_empreintes(
            trajet_id
        )

        assert len(finales) == NOMBRE_ATTENDU
        assert stockage.compter() == 0

        assert [
            e["numero_image"] for e in finales
        ] == numeros_attendus

        assert finales == reference

        print("\n--- Bilan de la reprise ---")

        print("Empreintes attendues :", NOMBRE_ATTENDU)

        print(
            "Empreintes récupérées :",
            transmission.empreintes_confirmees
        )

        print("Nombre de lots :", transmission.nombre_lots)

        print("Empreintes finales Supabase :", len(finales))

        print("Empreintes restantes SQLite :", stockage.compter())

        print("Doublons : 0")
        print("Continuité : VALIDÉE")
        print("Conformité : 100 %")

        print("\nTEST DE REPRISE MODULARISÉE VALIDÉ")

    finally:

        stockage.fermer()