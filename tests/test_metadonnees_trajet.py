from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from datetime import datetime, timezone

from dashcam.stockage_local import StockageLocal


with TemporaryDirectory() as dossier:

    chemin_bdd = Path(dossier) / "trajet.db"

    trajet_id = str(uuid4())
    conducteur_id = str(uuid4())
    vehicule_id = str(uuid4())

    date_fin = datetime.now(timezone.utc).isoformat()

    # Création du trajet local
    stockage = StockageLocal(chemin_bdd)

    stockage.initialiser_trajet(
        trajet_id,
        conducteur_id,
        vehicule_id
    )

    assert stockage.recuperer_trajet()["statut"] == "en_cours"

    print("Initialisation du trajet : VALIDÉE")

    # Fermeture pendant l'acquisition
    stockage.fermer()
    stockage = StockageLocal(chemin_bdd)

    assert stockage.recuperer_trajet()["statut"] == "en_cours"
    assert stockage.recuperer_trajet()["date_fin"] is None

    print("Reprise avant fin d'acquisition : VALIDÉE")

    # Ajout d'une empreinte en attente
    stockage.enregistrer((
        str(uuid4()),
        trajet_id,
        0,
        "a" * 64,
        date_fin
    ))

    # Enregistrement de la fin d'acquisition
    stockage.enregistrer_fin_acquisition(date_fin, 3)

    assert (
        stockage.recuperer_trajet()["statut"]
        == "fin_acquisition"
    )

    print("Enregistrement de la fin : VALIDÉ")

    # Fermeture et réouverture
    stockage.fermer()
    stockage = StockageLocal(chemin_bdd)

    trajet = stockage.recuperer_trajet()

    assert trajet["trajet_id"] == trajet_id
    assert trajet["date_fin"] == date_fin
    assert trajet["nombre_images"] == 3
    assert trajet["statut"] == "fin_acquisition"
    assert stockage.compter() == 1

    print("Persistance des métadonnées : VALIDÉE")

    # Répétition de l'enregistrement
    stockage.enregistrer_fin_acquisition(date_fin, 3)

    print("Idempotence : VALIDÉE")

    # Tentative de modification des métadonnées
    try:
        stockage.enregistrer_fin_acquisition(date_fin, 4)

    except ValueError:
        print("Modification du nombre d'images : REFUSÉE")

    else:
        raise AssertionError("Modification acceptée à tort.")

    # Simulation d'une confirmation RPC
    stockage.marquer_synchronisation()

    assert (
        stockage.recuperer_trajet()["statut"]
        == "synchronisation"
    )

    print("Passage en synchronisation : VALIDÉ")

    # Tentative de finalisation avec une file non vide
    try:
        stockage.marquer_trajet_termine()

    except ValueError:
        print("Finalisation avec file non vide : REFUSÉE")

    else:
        raise AssertionError("Finalisation acceptée à tort.")

    # Simulation d'une transmission confirmée
    stockage.supprimer_lot(stockage.lire_lot())

    assert stockage.compter() == 0

    # Simulation de la confirmation de finalisation
    stockage.marquer_trajet_termine()

    stockage.fermer()
    stockage = StockageLocal(chemin_bdd)

    assert stockage.recuperer_trajet()["statut"] == "termine"
    assert stockage.recuperer_trajet()["nombre_images"] == 3
    assert stockage.recuperer_trajet()["date_fin"] == date_fin
    assert stockage.verifier_integrite()

    print("Persistance de la finalisation : VALIDÉE")

    stockage.fermer()

    print("\nTEST DES MÉTADONNÉES VALIDÉ")