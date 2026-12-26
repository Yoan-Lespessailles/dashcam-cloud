"""Tests isolés C3 : caméra et cloud simulés, vraie file SQLite et vrais threads."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch
from uuid import uuid4

from dashcam import encodeur as module
from dashcam import acquisition_camera as module_camera
from dashcam.hachage import calculer_empreinte
from dashcam.stockage_local import StockageLocal
from dashcam.suivi_trajet import SuiviTrajet


class CloudFictif:
    def __init__(self):
        self.trajet_id = str(uuid4())
        self.empreintes = {}
        self.appels_rpc = []
        self.video_verifiee = False

    def creer_trajet(self, conducteur, vehicule):
        return self.trajet_id

    def envoyer_lot(self, lot):
        for ligne in lot:
            self.empreintes[ligne["numero_image"]] = ligne.copy()

    def relire_lot(self, trajet_id, numeros):
        return [self.empreintes[n] for n in numeros]

    def verifier_lot(self, lot, distantes):
        assert lot == distantes

    def terminer_acquisition(self, trajet_id, date_fin, nombre_images):
        assert self.video_verifiee, "RPC lancé avant vérification vidéo"
        self.appels_rpc.append("fin")
        self.nombre = nombre_images

    def finaliser_trajet(self, trajet_id):
        assert self.video_verifiee
        assert len(self.empreintes) == self.nombre
        self.appels_rpc.append("termine")


class CameraFictive:
    fps = 30

    def __init__(self, arret, cloud, incident):
        self.arret = arret
        self.cloud = cloud
        self.incident = incident
        self.images = []
        self.fermee = False

    def ouvrir_enregistrement(self, dossier, trajet_id):
        pass

    def lire_image(self):
        if self.incident == "lecture" and len(self.images) == 2:
            raise RuntimeError("Lecture caméra interrompue")
        if len(self.images) == 2:
            self.arret.set()
        return f"image-{len(self.images)}".encode()

    def enregistrer_image(self, image, empreinte):
        assert calculer_empreinte(image) == empreinte
        self.images.append(empreinte)

    def finaliser(self, nombre):
        assert nombre == len(self.images) == 3
        if self.incident == "verification":
            raise RuntimeError("Vidéo locale non conforme")
        self.cloud.video_verifiee = True
        return {"video_locale_verifiee": True, "images_video_verifiees": nombre}

    def fermer(self):
        self.fermee = True


def tester_camera(incident=None):
    with TemporaryDirectory() as dossier:
        arret = Event()
        cloud = CloudFictif()
        camera = CameraFictive(arret, cloud, incident)
        suivi = SuiviTrajet()
        with patch.object(module, "DOSSIER_STOCKAGE_LOCAL", Path(dossier)), \
             patch.object(module, "AcquisitionCamera", return_value=camera), \
             redirect_stdout(StringIO()):
            encodeur = module.Encodeur(None, "conducteur", "vehicule",
                                        suivi=suivi, arret_acquisition=arret)
            encodeur.cloud = cloud
            if incident is None:
                resultat = encodeur.executer_camera()
                assert resultat["source"] == "camera"
                assert resultat["images_traitees"] == 3
                assert resultat["empreintes_confirmees"] == 3
                assert resultat["statut_local"] == "termine"
                assert resultat["video_locale_verifiee"]
                assert cloud.appels_rpc == ["fin", "termine"]
                assert [cloud.empreintes[i]["hash"] for i in range(3)] == camera.images
                assert suivi.lire()["images_attendues"] == 3
            else:
                try:
                    encodeur.executer_camera()
                except RuntimeError as erreur:
                    attendu = (
                        "Lecture caméra interrompue" if incident == "lecture"
                        else "Vidéo locale non conforme"
                    )
                    assert attendu in str(erreur)
                else:
                    raise AssertionError("Une acquisition invalide ne doit pas être acceptée.")
                assert cloud.appels_rpc == []
            assert camera.fermee
        stockage = StockageLocal(Path(dossier) / f"{cloud.trajet_id}.db")
        try:
            trajet = stockage.recuperer_trajet()
            assert trajet["statut"] == ("termine" if incident is None else "en_cours")
            if incident is None:
                assert stockage.compter() == 0
        finally:
            stockage.fermer()


def tester_txt():
    with TemporaryDirectory() as dossier:
        racine = Path(dossier)
        chemin = racine / "empreintes.txt"
        reference = [calculer_empreinte(b"a"), calculer_empreinte(b"b")]
        chemin.write_text("\n".join(reference) + "\n", encoding="utf-8")
        cloud = CloudFictif()
        # Pour TXT, aucune vidéo à vérifier.
        cloud.video_verifiee = True
        with patch.object(module, "DOSSIER_STOCKAGE_LOCAL", racine), redirect_stdout(StringIO()):
            encodeur = module.Encodeur(None, "conducteur", "vehicule")
            encodeur.cloud = cloud
            resultat = encodeur.executer_txt(chemin, cadence=30)
        assert resultat["statut_local"] == "termine"
        assert resultat["images_traitees"] == 2
        assert [cloud.empreintes[i]["hash"] for i in range(2)] == reference
        assert "video_locale_verifiee" not in resultat



def tester_prepublication(divergence=False):
    """Exercer la vraie classe de capture avec un backend OpenCV simulé."""
    images = [np.full((2, 3, 3), i, dtype=np.uint8) for i in range(3)]

    class Capture:
        def __init__(self, frames):
            self.frames = iter(frames)
            self.fermee = False

        def isOpened(self):
            return True

        def get(self, propriete):
            return 30.0

        def read(self):
            frame = next(self.frames, None)
            return frame is not None, frame

        def release(self):
            self.fermee = True

    class Writer:
        def __init__(self, chemin, *args):
            Path(chemin).write_bytes(b"conteneur-test")
            self.images = []
            self.ferme = False

        def isOpened(self):
            return True

        def write(self, image):
            self.images.append(image.copy())

        def release(self):
            self.ferme = True

    with TemporaryDirectory() as dossier:
        camera = Capture(images)
        writers = []
        lectures = []

        def creer_writer(*args):
            writers.append(Writer(*args))
            return writers[-1]

        def ouvrir_capture(source, *args):
            if isinstance(source, int):
                return camera
            assert writers[0].ferme, "Relecture avant fermeture du writer"
            frames = list(writers[0].images)
            if divergence:
                frames[0] = np.zeros_like(frames[0])
            lectures.append(Capture(frames))
            return lectures[-1]

        cv = SimpleNamespace(
            VideoCapture=ouvrir_capture, VideoWriter=creer_writer,
            VideoWriter_fourcc=lambda *args: 0,
            CAP_V4L2=1, CAP_FFMPEG=2, CAP_PROP_FPS=3
        )
        with patch.object(module_camera, "cv2", cv):
            acquisition = module_camera.AcquisitionCamera()
            try:
                acquisition.ouvrir_enregistrement(dossier, str(uuid4()))
                for _ in range(2):
                    image = acquisition.lire_image()
                    acquisition.enregistrer_image(image, calculer_empreinte(image))
                if divergence:
                    try:
                        acquisition.finaliser(2)
                    except RuntimeError as erreur:
                        assert "non conforme" in str(erreur)
                    else:
                        raise AssertionError("Une image modifiée ne doit pas être publiée.")
                    assert acquisition.provisoire.is_file()
                    assert not acquisition.chemin.exists()
                else:
                    resultat = acquisition.finaliser(2)
                    assert resultat["images_video_verifiees"] == 2
                    assert acquisition.chemin.is_file()
                    assert not acquisition.provisoire.exists()
                assert camera.fermee and writers[0].ferme and lectures[0].fermee
            finally:
                acquisition.fermer()


def tester_video():
    class Video:
        fps = 30
        nombre_images = 2

        def __init__(self):
            self.images = iter([b"a", b"b"])

        def lire_image(self):
            return next(self.images, None)

    with TemporaryDirectory() as dossier:
        cloud = CloudFictif()
        cloud.video_verifiee = True
        with patch.object(module, "DOSSIER_STOCKAGE_LOCAL", Path(dossier)), redirect_stdout(StringIO()):
            encodeur = module.Encodeur(None, "conducteur", "vehicule")
            encodeur.cloud = cloud
            resultat = encodeur.traiter_video(Video())
        assert resultat["statut_local"] == "termine"
        assert resultat["images_traitees"] == 2
        assert resultat["arret_volontaire"] is False
        assert [cloud.empreintes[i]["hash"] for i in range(2)] == [
            calculer_empreinte(b"a"), calculer_empreinte(b"b")
        ]
        assert "video_locale_verifiee" not in resultat


def main():
    tests = [
        ("C3.1 - Arrêt coopératif et ordre des empreintes", lambda: tester_camera()),
        ("C3.2 - Échec de lecture : clôture interdite", lambda: tester_camera("lecture")),
        ("C3.3 - Échec de vérification : clôture interdite", lambda: tester_camera("verification")),
        ("C3.4 - Non-régression TXT", tester_txt),
        ("C3.5 - Non-régression vidéo préenregistrée", tester_video),
        ("C3.6 - Publication locale après contrôle exact", tester_prepublication),
        ("C3.7 - Vidéo divergente : publication interdite", lambda: tester_prepublication(True)),
    ]
    for nom, test in tests:
        test()
        print(f"{nom} : VALIDÉ")
    print("TESTS LOCAUX C3 VALIDÉS : 7 / 7")


if __name__ == "__main__":
    main()
