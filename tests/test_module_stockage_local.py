import hashlib

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from datetime import datetime, timezone

from dashcam.stockage_local import StockageLocal


with TemporaryDirectory() as dossier:

    chemin_bdd = Path(dossier) / "test.db"

    stockage = StockageLocal(chemin_bdd)

    trajet_id = str(uuid4())

    # Test 1 : enregistrement dans le désordre
    for numero in [2, 0, 1]:

        empreinte = (
            str(uuid4()),
            trajet_id,
            numero,
            hashlib.sha256(str(numero).encode()).hexdigest(),
            datetime.now(timezone.utc).isoformat()
        )

        stockage.enregistrer(empreinte)

    assert stockage.compter() == 3

    print("TEST D'ÉCRITURE VALIDÉ")


    # Test 2 : persistance
    stockage.fermer()

    stockage = StockageLocal(chemin_bdd)

    assert stockage.compter() == 3

    print("TEST DE PERSISTANCE VALIDÉ")


    # Test 3 : ordre de lecture
    lot = stockage.lire_lot()

    numeros = [
        empreinte["numero_image"]
        for empreinte in lot
    ]

    assert numeros == [0, 1, 2]

    print("TEST D'ORDONNANCEMENT VALIDÉ")


    # Test 4 : limitation de la taille du lot
    lot = stockage.lire_lot(taille_max=2)

    assert len(lot) == 2

    print("TEST DE TAILLE DU LOT VALIDÉ")


    # Test 5 : suppression sélective
    # Simulation d'un lot préalablement confirmé
    stockage.supprimer_lot(lot)

    assert stockage.compter() == 1
    assert stockage.lire_lot()[0]["numero_image"] == 2

    print("TEST DE SUPPRESSION VALIDÉ")


    # Test 6 : intégrité SQLite
    assert stockage.verifier_integrite()

    print("TEST D'INTÉGRITÉ VALIDÉ")

    stockage.fermer()


print("\nMODULE STOCKAGE LOCAL VALIDÉ")