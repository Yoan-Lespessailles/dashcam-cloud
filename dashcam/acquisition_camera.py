"""Source de caméra locale et enregistrement FFV1 vérifié avant clôture."""
import math
import os
import time
from pathlib import Path

import cv2

from dashcam.hachage import calculer_empreinte


class AcquisitionCamera:
    def __init__(self, camera_id=0):
        if not isinstance(camera_id, int) or camera_id < 0:
            raise ValueError("Identifiant de caméra invalide.")
        self.camera = cv2.VideoCapture(camera_id, cv2.CAP_V4L2)
        self.writer = None
        self.chemin = None
        self.provisoire = None
        self.reference = []
        self.temps_lecture = 0.0
        self.temps_ecriture = 0.0
        self.temps_verification = 0.0
        self.fermee = False
        try:
            if not self.camera.isOpened():
                raise RuntimeError("Impossible d'ouvrir la caméra locale.")
            self.fps = self.camera.get(cv2.CAP_PROP_FPS)
            if not math.isfinite(self.fps) or self.fps <= 0:
                raise RuntimeError("Cadence nominale de caméra invalide.")
            # Image de préparation hors trajet, comme dans C2.
            ok, image = self.camera.read()
            if not ok or image is None:
                raise RuntimeError("Impossible de préparer la caméra.")
            if image.ndim != 3 or image.shape[2] != 3 or image.dtype.name != "uint8":
                raise RuntimeError("Format caméra attendu : BGR uint8.")
            self.forme = image.shape
        except BaseException:
            self.fermer()
            raise

    def ouvrir_enregistrement(self, dossier, trajet_id):
        # Un répertoire privé par trajet, jamais dans les fichiers suivis par Git.
        dossier = Path(dossier) / "videos_camera" / trajet_id
        dossier.mkdir(parents=True, mode=0o700, exist_ok=False)
        self.chemin = dossier / "video.mkv"
        self.provisoire = dossier / "video.part.mkv"
        hauteur, largeur = self.forme[:2]
        self.writer = cv2.VideoWriter(
            str(self.provisoire), cv2.CAP_FFMPEG,
            cv2.VideoWriter_fourcc(*"FFV1"), self.fps, (largeur, hauteur)
        )
        if not self.writer.isOpened():
            raise RuntimeError("Impossible d'ouvrir l'enregistrement FFV1/MKV.")

    def lire_image(self):
        debut = time.perf_counter()
        ok, image = self.camera.read()
        self.temps_lecture += time.perf_counter() - debut
        if not ok or image is None:
            # Une caméra n'a pas de fin de fichier normale.
            raise RuntimeError("Lecture caméra interrompue : trajet non finalisable.")
        if image.shape != self.forme or image.dtype.name != "uint8":
            raise RuntimeError("Format caméra modifié pendant le trajet.")
        return image

    def enregistrer_image(self, image, empreinte):
        debut = time.perf_counter()
        self.writer.write(image)
        self.temps_ecriture += time.perf_counter() - debut
        # Cette liste contient exactement les hashes transmis à SQLite.
        self.reference.append(empreinte)

    def finaliser(self, nombre_images):
        """Publier le fichier final seulement après relecture exacte et fsync."""
        self.fermer()
        debut = time.perf_counter()
        if nombre_images <= 0 or len(self.reference) != nombre_images:
            raise RuntimeError("Nombre d'images enregistrées incohérent.")
        if not self.provisoire.is_file() or self.provisoire.stat().st_size == 0:
            raise RuntimeError("Enregistrement vidéo absent ou vide.")

        video = cv2.VideoCapture(str(self.provisoire))
        nombre = 0
        try:
            if not video.isOpened():
                raise RuntimeError("Impossible de relire la vidéo locale.")
            while True:
                ok, image = video.read()
                if not ok:
                    break
                if (
                    image is None or nombre >= nombre_images
                    or image.shape != self.forme or image.dtype.name != "uint8"
                    or calculer_empreinte(image) != self.reference[nombre]
                ):
                    raise RuntimeError(f"Vidéo locale non conforme à l'indice {nombre}.")
                nombre += 1
        finally:
            video.release()
        if nombre != nombre_images:
            raise RuntimeError("Vidéo locale incomplète.")

        # Le fichier est fermé et vérifié. Renommage atomique sur le même disque.
        with self.provisoire.open("rb") as fichier:
            os.fsync(fichier.fileno())
        self.provisoire.rename(self.chemin)
        # Persister aussi les entrées de répertoire nouvellement créées.
        for dossier in (self.chemin.parent, self.chemin.parent.parent,
                        self.chemin.parent.parent.parent):
            fd = os.open(dossier, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        self.temps_verification = time.perf_counter() - debut
        self.reference.clear()
        return {
            "chemin_video_locale": str(self.chemin),
            "video_locale_verifiee": True,
            "images_video_verifiees": nombre,
            "taille_video_octets": self.chemin.stat().st_size,
            "duree_verification_video_s": round(self.temps_verification, 3),
            "temps_lecture_camera_s": round(self.temps_lecture, 3),
            "temps_ecriture_video_s": round(self.temps_ecriture, 3),
        }

    def fermer(self):
        if self.fermee:
            return
        self.fermee = True
        try:
            if self.writer is not None:
                self.writer.release()
        finally:
            self.camera.release()
