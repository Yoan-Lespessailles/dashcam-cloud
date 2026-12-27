"""Tests locaux de la découverte, de la sécurité et de la reprise du gestionnaire."""
import hashlib
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch
from uuid import uuid4

from dashcam import encodeur, reprise
from dashcam.gestionnaire_trajet import GestionnaireTrajet
from dashcam.stockage_local import StockageLocal
from dashcam.stockage_cloud import StockageCloud


class CloudFictif:
    def __init__(self):
        self.statut = "en_cours"
        self.lignes = {}
        self.echec = False
        self.bloquer = False
        self.entree = Event()
        self.liberation = Event()

    def terminer_acquisition(self, trajet_id, date_fin, nombre_images):
        if self.bloquer:
            self.entree.set()
            assert self.liberation.wait(5)
        if self.echec:
            raise ConnectionError("Panne de test")
        self.statut = "synchronisation"

    def envoyer_lot(self, lot):
        for e in lot:
            self.lignes.setdefault(e["numero_image"], dict(e))

    def relire_lot(self, trajet_id, numeros):
        return [self.lignes[n] for n in numeros]

    verifier_lot = StockageCloud.verifier_lot

    def finaliser_trajet(self, trajet_id):
        assert len(self.lignes) == 5
        self.statut = "termine"


class TestReprise(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dossier = Path(self.tmp.name)
        for mod in (encodeur, reprise):
            p = patch.object(mod, "DOSSIER_STOCKAGE_LOCAL", self.dossier)
            p.start()
            self.addCleanup(p.stop)
        self.c1, self.c2, self.v1, self.v2 = [str(uuid4()) for _ in range(4)]
        self.cloud = CloudFictif()
        p = patch.object(encodeur, "StockageCloud", return_value=self.cloud)
        p.start()
        self.addCleanup(p.stop)

    def creer(self, conducteur=None, vehicule=None, statut="fin_acquisition", reste=3):
        identifiant = str(uuid4())
        db = StockageLocal(self.dossier / f"{identifiant}.db")
        date = datetime.now(timezone.utc).isoformat()
        db.initialiser_trajet(identifiant, conducteur or self.c1, vehicule or self.v1)
        for i in range(5-reste, 5):
            db.enregistrer((str(uuid4()), identifiant, i,
                            hashlib.sha256(str(i).encode()).hexdigest(), date))
        if statut != "en_cours":
            db.enregistrer_fin_acquisition(date, 5)
        if statut in ("synchronisation", "termine"):
            db.marquer_synchronisation()
        if statut == "termine":
            db.marquer_trajet_termine()
        db.fermer()
        return identifiant

    def preparer_cloud(self, trajet_id, n):
        date = datetime.now(timezone.utc).isoformat()
        for i in range(n):
            self.cloud.lignes[i] = dict(id=str(uuid4()), trajet_id=trajet_id,
                                       numero_image=i, hash=hashlib.sha256(str(i).encode()).hexdigest(),
                                       date_capture=date)

    def ids(self, conducteur=None, vehicule=None):
        return {t["trajet_id"] for t in reprise.lister_trajets_recuperables(
            conducteur or self.c1, vehicule or self.v1)}

    def attendre(self, g):
        import time
        limite = time.monotonic() + 8
        while not g.est_termine() and time.monotonic() < limite:
            time.sleep(.02)
        self.assertTrue(g.est_termine())
        return g.recuperer_resultat()

    def test_01_inventaire(self):
        attendu = self.creer()
        vide = self.creer(statut="synchronisation", reste=0)
        self.creer(statut="en_cours")
        self.creer(statut="termine", reste=0)
        self.creer(conducteur=self.c2)
        self.creer(vehicule=self.v2)
        (self.dossier / f"{uuid4()}.db").write_text("fichier invalide")
        (self.dossier / "autre.db").write_text("ancien fichier")
        self.assertEqual(self.ids(), {attendu, vide})
        with reprise.reserver_trajet(attendu):
            self.assertEqual(self.ids(), {vide})

    def test_02_refus(self):
        tiers = self.creer(conducteur=self.c2)
        incomplet = self.creer(statut="en_cours")
        for t in (tiers, incomplet, "../fichier", str(uuid4())):
            with self.assertRaises((ValueError, RuntimeError)):
                GestionnaireTrajet(None, self.c1, self.v1).reprendre(t)
        with self.assertRaises(ValueError):
            encodeur.Encodeur(None, self.c1, self.v1).reprendre_trajet("../fichier")

    def test_03_reprise(self):
        t = self.creer()
        self.preparer_cloud(t, 2)
        g = GestionnaireTrajet(None, self.c1, self.v1)
        g.reprendre(t)
        r = self.attendre(g)
        self.assertEqual(r["empreintes_confirmees_avant"], 2)
        self.assertEqual(r["empreintes_confirmees"], 3)
        self.assertEqual(r["empreintes_confirmees_totales"], 5)
        self.assertEqual(r["empreintes_restantes"], 0)
        self.assertEqual(r["statut_final"], "termine")
        self.assertEqual(g.lire_etat()["empreintes_non_confirmees"], 0)
        self.assertNotIn(t, self.ids())

    def test_04_echec_puis_reprise(self):
        t = self.creer()
        self.preparer_cloud(t, 2)
        self.cloud.echec = True
        g = GestionnaireTrajet(None, self.c1, self.v1)
        g.reprendre(t, delai=.15)
        r = self.attendre(g)
        self.assertEqual(r["empreintes_restantes"], 3)
        self.assertEqual(r["empreintes_confirmees_totales"], 2)
        self.assertIn(t, self.ids())
        self.cloud.echec = False
        g = GestionnaireTrajet(None, self.c1, self.v1)
        g.reprendre(t)
        self.assertEqual(self.attendre(g)["statut_final"], "termine")

    def test_05_rpc_seul(self):
        t = self.creer(statut="synchronisation", reste=0)
        self.preparer_cloud(t, 5)
        g = GestionnaireTrajet(None, self.c1, self.v1)
        g.reprendre(t)
        r = self.attendre(g)
        self.assertEqual(r["empreintes_confirmees"], 0)
        self.assertEqual(r["empreintes_confirmees_totales"], 5)
        self.assertEqual(r["statut_final"], "termine")

    def test_06_concurrence(self):
        t = self.creer()
        self.preparer_cloud(t, 2)
        self.cloud.bloquer = True
        g = GestionnaireTrajet(None, self.c1, self.v1)
        g.reprendre(t)
        try:
            self.assertTrue(self.cloud.entree.wait(3))
            self.assertNotIn(t, self.ids())
            with self.assertRaises(ValueError):
                GestionnaireTrajet(None, self.c1, self.v1).reprendre(t)
            with self.assertRaises(RuntimeError):
                encodeur.Encodeur(None, self.c1, self.v1).reprendre_trajet(t)
        finally:
            self.cloud.liberation.set()
        self.assertEqual(self.attendre(g)["statut_final"], "termine")


if __name__ == "__main__":
    unittest.main(verbosity=2)
