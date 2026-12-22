import cv2


class AcquisitionVideo:

    def __init__(self, chemin_video):

        self.video = cv2.VideoCapture(str(chemin_video))

        if not self.video.isOpened():
            self.video.release()
            raise RuntimeError("Impossible d'ouvrir la vidéo.")

        self.fps = self.video.get(cv2.CAP_PROP_FPS)

        self.nombre_images = int(
            self.video.get(cv2.CAP_PROP_FRAME_COUNT)
        )

        if self.fps <= 0:
            self.video.release()
            raise RuntimeError("FPS invalides.")


    def lire_image(self):

        lecture_ok, image = self.video.read()

        if not lecture_ok:
            return None

        return image


    def fermer(self):

        self.video.release()