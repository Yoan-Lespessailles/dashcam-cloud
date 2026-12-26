import cv2
import time

DUREE_TEST = 10

camera = cv2.VideoCapture(0, cv2.CAP_V4L2)

nombre_images = 0
nombre_echecs = 0

try:

    if not camera.isOpened():

        raise RuntimeError(
            "Impossible d'ouvrir la caméra."
        )

    print("Caméra ouverte : VALIDÉ")

    fps_annonces = camera.get(cv2.CAP_PROP_FPS)

    print("FPS annoncés :", fps_annonces)

    debut = time.monotonic()

    while time.monotonic() - debut < DUREE_TEST:

        lecture_ok, image = camera.read()

        if not lecture_ok or image is None:

            nombre_echecs += 1

            break

        if nombre_images == 0:

            hauteur, largeur = image.shape[:2]

            print("Largeur :", largeur)
            print("Hauteur :", hauteur)
            print("Canaux :", image.shape[2])

        nombre_images += 1

    duree = time.monotonic() - debut

    print("\n--- Bilan de l'acquisition ---")

    print("Durée réelle (s) :", round(duree, 3))

    print("Images acquises :", nombre_images)

    print("Échecs de lecture :", nombre_echecs)

    print(
        "FPS effectifs :",
        round(nombre_images / duree, 2)
    )

    assert nombre_images > 0
    assert nombre_echecs == 0
    assert duree >= DUREE_TEST

    print("\nTEST D'ACQUISITION CAMERA VALIDÉ")

finally:

    camera.release()