"""Tests isolés de l'orchestration de la vérification."""
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

from dashcam.verification_assureur import identite_video, verifier_video_assureur


class TestVerificationAssureur(unittest.TestCase):
    def setUp(self):
        self.trajet = {
            "id": "trajet-test",
            "statut": "termine",
            "date_expiration": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "nombre_images": 3,
        }
        self.client = object()
        self.factory = Mock()
        self.decodeur = self.factory.return_value

    def verifier(self, nom="video.mkv", contenu=b"video"):
        return verifier_video_assureur(
            self.client, self.trajet, nom, contenu, decodeur_factory=self.factory
        )

    def resultat(self, verdict):
        return {
            "trajet_id": self.trajet["id"], "verdict": verdict,
            "images_attendues": 3, "images_analysees": 3,
            "images_conformes": 3 if verdict == "CONFORME" else 2,
            "nombre_divergences": 0 if verdict == "CONFORME" else 1,
            "nombre_manquantes": 0, "nombre_supplementaires": 0,
            "alignement": {"operations": []},
        }

    def test_01_conforme_et_parametres(self):
        def simuler(trajet_id, chemin, **options):
            self.chemin = chemin
            self.assertEqual(chemin.read_bytes(), b"video")
            self.assertEqual(trajet_id, self.trajet["id"])
            self.assertEqual(options, {"inclure_empreintes": False, "avec_alignement": True})
            return self.resultat("CONFORME")
        self.decodeur.verifier_video.side_effect = simuler
        self.assertEqual(self.verifier(), self.resultat("CONFORME"))
        self.factory.assert_called_once_with(self.client)
        self.assertFalse(self.chemin.exists())

    def test_02_non_conforme_preserve(self):
        self.decodeur.verifier_video.return_value = self.resultat("NON CONFORME")
        self.assertEqual(self.verifier(), self.resultat("NON CONFORME"))

    def test_03_reference_incomplete(self):
        self.decodeur.verifier_video.return_value = {
            "trajet_id": self.trajet["id"], "verdict": "VERIFICATION IMPOSSIBLE",
            "motif": "Référence incomplète.",
        }
        self.assertEqual(self.verifier()["motif"], "Référence incomplète.")

    def test_04_erreur_cloud_masquee(self):
        self.decodeur.verifier_video.return_value = {
            "trajet_id": self.trajet["id"], "verdict": "VERIFICATION IMPOSSIBLE",
            "motif": "Erreur SQL technique",
        }
        r = self.verifier()
        self.assertEqual(r["verdict"], "VERIFICATION IMPOSSIBLE")
        self.assertNotIn("SQL", r["motif"])

    def test_05_exception_et_nettoyage(self):
        def simuler(trajet_id, chemin, **options):
            self.chemin = chemin
            raise RuntimeError("Erreur interne")
        self.decodeur.verifier_video.side_effect = simuler
        self.assertEqual(self.verifier()["verdict"], "VERIFICATION IMPOSSIBLE")
        self.assertFalse(self.chemin.exists())

    def test_06_trajet_non_finalise(self):
        self.trajet["statut"] = "en_cours"
        self.assertEqual(self.verifier()["verdict"], "VERIFICATION IMPOSSIBLE")
        self.factory.assert_not_called()

    def test_07_trajet_expire(self):
        self.trajet["date_expiration"] = "2000-01-01T00:00:00+00:00"
        self.assertEqual(self.verifier()["verdict"], "VERIFICATION IMPOSSIBLE")
        self.factory.assert_not_called()

    def test_08_fichier_invalide(self):
        for nom, contenu in (("bad.txt", b"video"), ("bad.mp4", b"")):
            with self.subTest(nom=nom):
                self.assertEqual(self.verifier(nom, contenu)["verdict"], "VERIFICATION IMPOSSIBLE")
        self.factory.assert_not_called()

    def test_09_resultat_invalide(self):
        for resultat in (None, {}, {"verdict": "CONFORME", "trajet_id": "autre"},
                         {"verdict": "INCONNU", "trajet_id": self.trajet["id"]}):
            self.decodeur.verifier_video.return_value = resultat
            self.assertEqual(self.verifier()["verdict"], "VERIFICATION IMPOSSIBLE")

    def test_10_identite_fichier(self):
        a = identite_video("t", "a.mp4", b"abc")
        self.assertEqual(a, identite_video("t", "a.mp4", b"abc"))
        for args in (("u", "a.mp4", b"abc"), ("t", "b.mp4", b"abc"),
                     ("t", "a.mp4", b"abd")):
            self.assertNotEqual(a, identite_video(*args))


if __name__ == "__main__":
    unittest.main(verbosity=2)
