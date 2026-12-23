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
    "--phase",
    choices=["interruption", "reprise"],
    required=True
)

parser.add_argument(
    "--trajet-id",
    type=str
)

parser.add_argument(
    "--scenario",
    choices=["avant", "apres"],
    default="avant"
)

parser.add_argument(
    "--rpc",
    type=int,
    choices=[1, 2],
    default=1
)

args = parser.parse_args()

if args.phase == "reprise" and not args.trajet_id:
    parser.error("--trajet-id est obligatoire pour la reprise.")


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


# Initialisation de l'encodeur
encodeur = Encodeur(
    supabase,
    utilisateur.id,
    vehicule_id
)


# Première phase : interruption brutale
if args.phase == "interruption":

    chemin_video = (
        Path(__file__).parent
        / "videos_test"
        / "video_test_30fps.mp4"
    )

    rpc_original = encodeur.cloud.terminer_acquisition

    def rpc_avec_arret(
        trajet_id,
        date_fin,
        nombre_images
    ):

        chemin_bdd = (
            DOSSIER_STOCKAGE_LOCAL
            / f"{trajet_id}.db"
        )

        stockage = StockageLocal(chemin_bdd)

        try:

            trajet_local = stockage.recuperer_trajet()

            assert trajet_local["statut"] == "fin_acquisition"
            assert trajet_local["date_fin"] == date_fin
            assert trajet_local["nombre_images"] == 2339

            print("\n--- État avant interruption ---")
            print("Trajet :", trajet_id)
            print("Statut SQLite :", trajet_local["statut"])
            print("Date de fin :", date_fin)
            print("Nombre d'images :", nombre_images)
            print("Empreintes en attente :", stockage.compter())

        finally:

            stockage.fermer()

        trajet_distant = cloud.recuperer_trajet(trajet_id)

        assert trajet_distant["statut"] == "en_cours"

        print(
            "Statut Supabase :",
            trajet_distant["statut"]
        )

        if args.scenario == "avant":

            print(
                "\nARRÊT BRUTAL AVANT LE PREMIER RPC",
                flush=True
            )

            os._exit(91)

        # Exécution réelle du premier RPC
        rpc_original(
            trajet_id,
            date_fin,
            nombre_images
        )

        trajet_distant = cloud.recuperer_trajet(trajet_id)

        assert trajet_distant["statut"] == "synchronisation"

        assert trajet_distant["nombre_images"] == nombre_images

        assert (
            datetime.fromisoformat(trajet_distant["date_fin"])
            == datetime.fromisoformat(date_fin)
        )

        # Vérification du statut local
        stockage = StockageLocal(chemin_bdd)

        try:

            trajet_local = stockage.recuperer_trajet()

            assert trajet_local["statut"] == "fin_acquisition"

            print("\n--- État après exécution du RPC ---")
            print("Statut SQLite :", trajet_local["statut"])
            print("Statut Supabase :", trajet_distant["statut"])
            print("Empreintes en attente :", stockage.compter())

        finally:

            stockage.fermer()

        print(
            "\nARRÊT BRUTAL APRÈS LE PREMIER RPC",
            flush=True
        )

        os._exit(92)

    rpc_finalisation_original = encodeur.cloud.finaliser_trajet

    def rpc_finalisation_avec_arret(trajet_id):

        chemin_bdd = (
            DOSSIER_STOCKAGE_LOCAL
            / f"{trajet_id}.db"
        )

        stockage = StockageLocal(chemin_bdd)

        try:

            trajet_local = stockage.recuperer_trajet()

            assert stockage.verifier_integrite()

            assert trajet_local["statut"] == "synchronisation"
            assert trajet_local["nombre_images"] == 2339
            assert stockage.compter() == 0

            print("\n--- État avant interruption ---")
            print("Trajet :", trajet_id)
            print("Statut SQLite :", trajet_local["statut"])
            print("Date de fin :", trajet_local["date_fin"])
            print("Empreintes en attente :", stockage.compter())

        finally:

            stockage.fermer()

        trajet_distant = cloud.recuperer_trajet(trajet_id)

        assert trajet_distant["statut"] == "synchronisation"

        empreintes = cloud.recuperer_empreintes(trajet_id)

        assert len(empreintes) == 2339

        assert [
            empreinte["numero_image"]
            for empreinte in empreintes
        ] == list(range(2339))

        print("Statut Supabase :", trajet_distant["statut"])
        print("Empreintes dans Supabase :", len(empreintes))

        if args.scenario == "avant":

            print(
                "\nARRÊT BRUTAL AVANT LE SECOND RPC",
                flush=True
            )

            os._exit(93)

        # Préparation du scénario D.5.4
        rpc_finalisation_original(trajet_id)

        trajet_distant = cloud.recuperer_trajet(trajet_id)

        assert trajet_distant["statut"] == "termine"

        print("Statut Supabase :", trajet_distant["statut"])

        print(
            "\nARRÊT BRUTAL APRÈS LE SECOND RPC",
            flush=True
        )

        os._exit(94)

    if args.rpc == 1:

        encodeur.cloud.terminer_acquisition = rpc_avec_arret

    else:

        encodeur.cloud.finaliser_trajet = rpc_finalisation_avec_arret

    encodeur.executer(chemin_video)

    raise RuntimeError(
        "L'arrêt brutal aurait dû se produire."
    )


# Deuxième phase : reprise après redémarrage
elif args.phase == "reprise":

    trajet_id = args.trajet_id

    chemin_bdd = (
        DOSSIER_STOCKAGE_LOCAL
        / f"{trajet_id}.db"
    )

    assert chemin_bdd.is_file()

    stockage = StockageLocal(chemin_bdd)

    try:

        assert stockage.verifier_integrite()

        trajet_initial = stockage.recuperer_trajet()

        statut_local_attendu = (
            "fin_acquisition"
            if args.rpc == 1
            else "synchronisation"
        )

        assert trajet_initial["statut"] == statut_local_attendu

        if args.rpc == 2:

            assert stockage.compter() == 0

        empreintes_initiales = stockage.compter()

        lot_initial = stockage.lire_lot(
            taille_max=2339
        )

        print("\n--- État après redémarrage ---")
        print("Intégrité SQLite : VALIDÉE")
        print("Trajet :", trajet_id)
        print("Statut SQLite :", trajet_initial["statut"])
        print("Empreintes en attente :", empreintes_initiales)

    finally:

        stockage.fermer()

    trajet_distant = cloud.recuperer_trajet(trajet_id)

    statuts_attendus = {
        (1, "avant"): "en_cours",
        (1, "apres"): "synchronisation",
        (2, "avant"): "synchronisation",
        (2, "apres"): "termine"
    }

    statut_distant_attendu = statuts_attendus[
        (args.rpc, args.scenario)
    ]

    assert (
        trajet_distant["statut"]
        == statut_distant_attendu
    )

    print("Statut Supabase :", trajet_distant["statut"])


    # Reprise de la synchronisation
    resultats = encodeur.reprendre_trajet(trajet_id)

    print("\n--- Bilan de la reprise ---")

    for cle, valeur in resultats.items():
        print(f"{cle} : {valeur}")

    assert resultats["statut_final"] == "termine"
    assert resultats["empreintes_restantes"] == 0

    if args.rpc == 2:

        assert resultats["empreintes_initiales"] == 0
        assert resultats["empreintes_confirmees"] == 0
        assert resultats["nombre_lots"] == 0

        print("Absence de retransmission inutile : VALIDÉE")

    # Vérification indépendante de SQLite
    stockage = StockageLocal(chemin_bdd)

    try:

        trajet_final = stockage.recuperer_trajet()

        assert stockage.verifier_integrite()
        assert stockage.compter() == 0

        assert trajet_final["statut"] == "termine"

        assert (
            trajet_final["date_fin"]
            == trajet_initial["date_fin"]
        )

        assert (
            trajet_final["nombre_images"]
            == trajet_initial["nombre_images"]
        )

    finally:

        stockage.fermer()


    # Vérification indépendante de Supabase
    trajet_distant = cloud.recuperer_trajet(trajet_id)

    assert trajet_distant["statut"] == "termine"
    assert trajet_distant["nombre_images"] == 2339

    assert (
        datetime.fromisoformat(trajet_distant["date_fin"])
        == datetime.fromisoformat(trajet_initial["date_fin"])
    )

    empreintes = cloud.recuperer_empreintes(trajet_id)

    assert len(empreintes) == 2339

    numeros = [
        empreinte["numero_image"]
        for empreinte in empreintes
    ]

    assert numeros == list(range(2339))


    # Vérification des empreintes en attente avant reprise
    distantes = {
        empreinte["numero_image"]: empreinte["hash"]
        for empreinte in empreintes
    }

    for empreinte in lot_initial:

        assert (
            distantes[empreinte["numero_image"]]
            == empreinte["hash"]
        )

    print("\n--- Vérifications finales ---")
    print("Intégrité SQLite : VALIDÉE")
    print("Métadonnées conservées : VALIDÉ")
    print("Ordre et complétude : VALIDÉS")
    print("Conformité des empreintes retransmises : VALIDÉE")
    print("Empreintes dans Supabase :", len(empreintes))
    print("Statut Supabase :", trajet_distant["statut"])

    print("\nTEST DE REPRISE DU CYCLE DE VIE VALIDÉ")