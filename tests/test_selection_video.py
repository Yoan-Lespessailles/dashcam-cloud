"""Tests du contrôle préalable, indépendants du réseau et des codecs."""
import unittest
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from dashcam.selection_video import inspecter_video, video_temporaire


class AcquisitionSimulee:
    def __init__(self, chemin, *, fps=30, nombre=3, image=True):
        self.chemin = chemin
        assert chemin.is_file()
        self.fps = fps
        self.nombre_images = nombre
        self.image = SimpleNamespace(size=192, shape=(8, 8, 3)) if image else None
        self.fermee = False

    def lire_image(self):
        return self.image

    def fermer(self):
        self.fermee = True


class TestSelectionVideo(unittest.TestCase):
    def analyser(self, **parametres):
        acquisitions = []
        def ouvrir(chemin):
            acq = AcquisitionSimulee(chemin, **parametres)
            acquisitions.append(acq)
            return acq
        try:
            return inspecter_video("video.MP4", b"video-test", acquisition_factory=ouvrir)
        finally:
            for acq in acquisitions:
                self.assertTrue(acq.fermee)
                self.assertFalse(acq.chemin.exists())

    def test_01_metadonnees(self):
        m = self.analyser()
        self.assertEqual(m["fps"], 30)
        self.assertEqual((m["largeur"], m["hauteur"]), (8, 8))
        self.assertEqual(m["images_annoncees"], 3)
        self.assertAlmostEqual(m["duree_estimee_s"], 0.1)

    def test_02_extension_refusee(self):
        with self.assertRaisesRegex(ValueError, "Format vidéo"):
            inspecter_video("video.txt", b"test")

    def test_03_fichier_vide(self):
        with self.assertRaisesRegex(ValueError, "vide"):
            inspecter_video("video.mp4", b"")

    def test_04_taille_maximale(self):
        with patch("dashcam.selection_video.TAILLE_MAX_VIDEO", 3):
            with self.assertRaisesRegex(ValueError, "limite"):
                inspecter_video("video.mp4", b"1234")

    def test_05_video_illisible(self):
        def ouvrir(chemin):
            self.chemin = chemin
            raise RuntimeError("codec")
        with self.assertRaisesRegex(ValueError, "Impossible de lire"):
            inspecter_video("video.mp4", b"faux", acquisition_factory=ouvrir)
        self.assertFalse(self.chemin.exists())

    def test_06_aucune_image(self):
        with self.assertRaisesRegex(ValueError, "Impossible de lire"):
            self.analyser(image=False)

    def test_07_cadences_invalides(self):
        for fps in (0, -1, float("nan"), float("inf")):
            with self.subTest(fps=fps):
                with self.assertRaisesRegex(ValueError, "Impossible de lire"):
                    self.analyser(fps=fps)

    def test_08_nombre_inconnu(self):
        m = self.analyser(nombre=0)
        self.assertIsNone(m["images_annoncees"])
        self.assertIsNone(m["duree_estimee_s"])

    def test_09_nombre_different_autorise(self):
        self.assertEqual(self.analyser(nombre=100)["images_annoncees"], 100)

    def test_10_nettoyage_et_nom_non_utilise(self):
        with self.assertRaisesRegex(RuntimeError, "interruption"):
            with video_temporaire("../../preuve.mkv", b"video") as chemin:
                self.assertEqual(chemin.name, "video.mkv")
                self.assertEqual(chemin.read_bytes(), b"video")
                raise RuntimeError("interruption")
        self.assertFalse(chemin.exists())


@unittest.skipUnless(find_spec("cv2"), "OpenCV absent")
class TestSelectionVideoReelle(unittest.TestCase):
    dossier = Path(__file__).parent / "interface_assureur" / "donnees"

    def test_11_video_reelle(self):
        chemin = self.dossier / "video_a3_3images.mp4"
        m = inspecter_video(chemin.name, chemin.read_bytes())
        self.assertEqual((m["largeur"], m["hauteur"]), (64, 48))
        self.assertEqual(m["images_annoncees"], 3)
        self.assertAlmostEqual(m["fps"], 10)

    def test_12_faux_mp4_reel(self):
        chemin = self.dossier / "video_a3_invalide.mp4"
        with self.assertRaisesRegex(ValueError, "Impossible de lire"):
            inspecter_video(chemin.name, chemin.read_bytes())


if __name__ == "__main__":
    unittest.main(verbosity=2)
