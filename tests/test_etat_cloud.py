"""Tests locaux déterministes des transitions I6 (sans réseau)."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from dashcam.stockage_local import StockageLocal
from dashcam.suivi_trajet import SuiviTrajet
from dashcam.transmission import Transmission, ErreurTransmission


class CloudFictif:
    def __init__(self):
        self.empreintes = {}
        self.statut = "en_cours"

    def envoyer_lot(self, lot):
        for e in lot:
            self.empreintes.setdefault(e["numero_image"], e.copy())

    def relire_lot(self, trajet_id, numeros):
        return [self.empreintes[n] for n in numeros]

    def verifier_lot(self, lot, distantes):
        assert lot == distantes

    def terminer_acquisition(self, trajet_id, date, nombre):
        self.statut = "synchronisation"

    def finaliser_trajet(self, trajet_id):
        self.statut = "termine"


def main():
    with TemporaryDirectory() as dossier:
        p = Path(dossier) / "test.db"
        db = StockageLocal(p)
        try:
            db.initialiser_trajet("trajet", "conducteur", "vehicule")
            suivi = SuiviTrajet()
            panne = Event()
            cloud = CloudFictif()
            t = Transmission(p, cloud, suivi=suivi, coupure_simulee=panne)
            assert suivi.lire()["etat_cloud"] == "non_verifie"
            assert t.transmettre_lot(db) == 0
            assert suivi.lire()["etat_cloud"] == "non_verifie"
            print("T1 - Pas de succès fictif en l'absence de lot : VALIDÉ")

            maintenant = datetime.now(timezone.utc).isoformat()
            for i in range(3):
                db.enregistrer((str(i), "trajet", i, str(i) * 64, maintenant))
            suivi.mettre_a_jour(empreintes_traitees=3)
            panne.set()
            for _ in range(2):
                try:
                    t.transmettre_lot(db)
                except ErreurTransmission:
                    pass
                else:
                    raise AssertionError("Panne non détectée")
            assert db.compter() == 3 and not cloud.empreintes
            e = suivi.lire()
            assert e["etat_cloud"] == "indisponible"
            assert e["nombre_echecs"] == 2 and e["nombre_reprises_cloud"] == 0
            print("T2 - Panne, conservation et comptage : VALIDÉ")

            panne.clear()
            assert t.transmettre_lot(db) == 3
            assert db.compter() == 0
            e = suivi.lire()
            assert e["etat_cloud"] == "disponible"
            assert e["nombre_reprises_cloud"] == 1
            assert e["empreintes_confirmees"] == 3
            print("T3 - Reprise et confirmation : VALIDÉ")

            db.enregistrer_fin_acquisition(maintenant, 3)
            panne.set()
            try:
                t.synchroniser_cycle_vie(db)
            except ErreurTransmission:
                pass
            else:
                raise AssertionError("RPC simulée acceptée")
            assert db.recuperer_trajet()["statut"] == "fin_acquisition"
            assert suivi.lire()["etat_cloud"] == "indisponible"
            assert suivi.lire()["nombre_echecs_rpc"] == 1
            panne.clear()
            assert t.synchroniser_cycle_vie(db)
            assert db.recuperer_trajet()["statut"] == "termine"
            assert suivi.lire()["nombre_reprises_cloud"] == 2
            assert suivi.lire()["etat_cloud"] == "disponible"
            print("T4 - Panne RPC, reprise et finalisation : VALIDÉ")
        finally:
            db.fermer()

    print("TESTS ÉTAT CLOUD VALIDÉS : 4 / 4")


if __name__ == "__main__":
    main()
