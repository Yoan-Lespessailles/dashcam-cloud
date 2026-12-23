import os
import argparse

from pathlib import Path

from dashcam.configuration import (
    charger_configuration_supabase,
    DOSSIER_STOCKAGE_LOCAL
)
from dashcam.authentification import connecter_utilisateur
from dashcam.stockage_cloud import StockageCloud
from dashcam.stockage_local import StockageLocal
from dashcam.encodeur import Encodeur


# Configuration du test
NOMBRE_IMAGES_ATTENDUES = 2339
SEUIL_INTERRUPTION = 300

parser = argparse.ArgumentParser()

parser.add_argument(
    "--phase",
    choices=["interruption", "reprise"],
    required=True
)

parser.add_argument("--trajet-id")

args = parser.parse_args()

if args.phase == "reprise" and not args.trajet_id:

    parser.error("--trajet-id est obligatoire.")


# Authentification
charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_C1"],
    os.environ["SUPABASE_PASSWORD_C1"]
)

cloud = StockageCloud(supabase)

vehicules = cloud.recuperer_vehicules()

assert len(vehicules) == 1

encodeur = Encodeur(
    supabase,
    utilisateur.id,
    vehicules[0]["id"]
)


# Phase 1 : interruption pendant l'acquisition
if args.phase == "interruption":

    chemin_video = (
        Path(__file__).parent
        / "videos_test"
        / "video_test_30fps.mp4"
    )

    enregistrer_original = StockageLocal.enregistrer

    def enregistrer_avec_interruption(self, empreinte):

        # Écriture réelle et validation dans SQLite
        enregistrer_original(self, empreinte)

        numero_image = empreinte[2]

        if numero_image == SEUIL_INTERRUPTION - 1:

            trajet = self.recuperer_trajet()

            assert trajet["statut"] == "en_cours"
            assert trajet["date_fin"] is None
            assert trajet["nombre_images"] is None

            print("\n--- État avant interruption ---")
            print("Trajet :", trajet["trajet_id"])
            print("Statut SQLite :", trajet["statut"])
            print("Images enregistrées :", numero_image + 1)
            print("Images attendues :", NOMBRE_IMAGES_ATTENDUES)
            print("Date de fin :", trajet["date_fin"])
            print("Empreintes en attente :", self.compter())

            print(
                "\nARRÊT BRUTAL PENDANT L'ACQUISITION",
                flush=True
            )

            os._exit(95)

    StockageLocal.enregistrer = enregistrer_avec_interruption

    encodeur.executer(chemin_video)

    raise RuntimeError(
        "L'interruption aurait dû se produire."
    )


# Phase 2 : tentative de reprise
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

        assert trajet_initial["statut"] == "en_cours"
        assert trajet_initial["date_fin"] is None
        assert trajet_initial["nombre_images"] is None

        empreintes_locales = stockage.lire_lot(
            taille_max=SEUIL_INTERRUPTION
        )

    finally:

        stockage.fermer()

    trajet_distant = cloud.recuperer_trajet(trajet_id)

    assert trajet_distant["statut"] == "en_cours"
    assert trajet_distant["date_fin"] is None
    assert trajet_distant["nombre_images"] is None

    empreintes_distantes = cloud.recuperer_empreintes(
        trajet_id
    )

    # Reconstitution des empreintes persistantes
    locales = {
        e["numero_image"]: e["hash"]
        for e in empreintes_locales
    }

    distantes = {
        e["numero_image"]: e["hash"]
        for e in empreintes_distantes
    }

    # Contrôle des éventuels doublons local/cloud
    for numero in locales.keys() & distantes.keys():

        assert locales[numero] == distantes[numero]

    numeros_conserves = (
        locales.keys() | distantes.keys()
    )

    assert numeros_conserves == set(
        range(SEUIL_INTERRUPTION)
    )

    print("\n--- État après redémarrage ---")
    print("Trajet :", trajet_id)
    print("Intégrité SQLite : VALIDÉE")
    print("Statut SQLite :", trajet_initial["statut"])
    print("Statut Supabase :", trajet_distant["statut"])
    print("Empreintes locales :", len(locales))
    print("Empreintes distantes :", len(distantes))
    print("Empreintes distinctes conservées :", len(numeros_conserves))

    # Interdire tout appel RPC pendant ce test
    def rpc_interdit(*args, **kwargs):

        raise AssertionError(
            "Un RPC ne doit pas être exécuté."
        )

    encodeur.cloud.terminer_acquisition = rpc_interdit
    encodeur.cloud.finaliser_trajet = rpc_interdit

    # Tentative réelle de reprise
    try:

        encodeur.reprendre_trajet(trajet_id)

    except RuntimeError as erreur:

        assert (
            "Acquisition interrompue" in str(erreur)
        )

        print("\nRefus attendu :", erreur)

    else:

        raise AssertionError(
            "La finalisation aurait dû être refusée."
        )

    # Vérification finale de SQLite
    stockage = StockageLocal(chemin_bdd)

    try:

        assert stockage.verifier_integrite()

        assert (
            stockage.recuperer_trajet()
            == trajet_initial
        )

        assert (
            stockage.lire_lot(
                taille_max=SEUIL_INTERRUPTION
            )
            == empreintes_locales
        )

    finally:

        stockage.fermer()

    # Vérification finale de Supabase
    trajet_final = cloud.recuperer_trajet(trajet_id)

    assert trajet_final["statut"] == "en_cours"
    assert trajet_final["date_fin"] is None
    assert trajet_final["nombre_images"] is None

    print("\n--- Vérifications finales ---")
    print("Métadonnées locales conservées : VALIDÉ")
    print("Empreintes locales conservées : VALIDÉ")
    print("Absence de RPC : VALIDÉE")
    print("Refus de finalisation automatique : VALIDÉ")
    print("Statut final SQLite : en_cours")
    print("Statut final Supabase : en_cours")

    print("\nTEST D'ACQUISITION INTERROMPUE VALIDÉ")