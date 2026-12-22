import hashlib

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from datetime import datetime, timezone

from dashcam.stockage_local import StockageLocal
from dashcam.stockage_cloud import StockageCloud
from dashcam.transmission import Transmission, ErreurTransmission


class CloudSimule:

    def __init__(self):

        self.empreintes = {}
        self.mode = "normal"


    def envoyer_lot(self, lot):

        if self.mode == "hors_ligne":
            raise ConnectionError("Réseau indisponible")

        for empreinte in lot:

            cle = (
                empreinte["trajet_id"],
                empreinte["numero_image"]
            )

            self.empreintes.setdefault(
                cle,
                empreinte.copy()
            )

        if self.mode == "reponse_perdue":
            raise ConnectionError("Réponse du serveur perdue")


    def relire_lot(self, trajet_id, numeros):

        return [
            self.empreintes[(trajet_id, numero)].copy()
            for numero in numeros
            if (trajet_id, numero) in self.empreintes
        ]


    def verifier_lot(self, lot, distantes):

        # Réutilisation du véritable mécanisme de vérification
        return StockageCloud(None).verifier_lot(
            lot,
            distantes
        )


with TemporaryDirectory() as dossier:

    chemin_bdd = Path(dossier) / "test.db"

    stockage = StockageLocal(chemin_bdd)

    cloud = CloudSimule()

    transmission = Transmission(chemin_bdd, cloud)

    trajet_id = str(uuid4())

    for numero in range(3):

        stockage.enregistrer((
            str(uuid4()),
            trajet_id,
            numero,
            hashlib.sha256(
                str(numero).encode()
            ).hexdigest(),
            datetime.now(timezone.utc).isoformat()
        ))


    # Test 1 : réseau indisponible
    cloud.mode = "hors_ligne"

    try:

        transmission.transmettre_lot(stockage)

    except ErreurTransmission:

        print("Échec réseau détecté")

    else:

        raise AssertionError("Une erreur était attendue.")

    assert stockage.compter() == 3
    assert len(cloud.empreintes) == 0

    print("TEST CONSERVATION LOCALE VALIDÉ")


    # Test 2 : données reçues mais réponse perdue
    cloud.mode = "reponse_perdue"

    try:

        transmission.transmettre_lot(stockage)

    except ErreurTransmission:

        print("Perte de réponse détectée")

    else:

        raise AssertionError("Une erreur était attendue.")

    assert stockage.compter() == 3
    assert len(cloud.empreintes) == 3

    print("TEST PERTE DE RÉPONSE VALIDÉ")


    # Test 3 : retour du réseau
    cloud.mode = "normal"

    nombre = transmission.transmettre_lot(stockage)

    assert nombre == 3
    assert stockage.compter() == 0
    assert len(cloud.empreintes) == 3

    print("TEST REPRISE SANS DOUBLON VALIDÉ")


    # Test 4 : vérification des compteurs
    assert transmission.empreintes_confirmees == 3
    assert transmission.nombre_lots == 1
    assert transmission.nombre_echecs == 2

    print("TEST COMPTEURS VALIDÉ")

    stockage.fermer()


print("\nMODULE TRANSMISSION VALIDÉ")