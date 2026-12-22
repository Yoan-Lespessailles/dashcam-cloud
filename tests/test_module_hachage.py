import cv2

from pathlib import Path
from dashcam.hachage import calculer_empreinte


chemin_video = (
    Path(__file__).parent
    / "videos_test"
    / "video_test_30fps.mp4"
)

video = cv2.VideoCapture(str(chemin_video))

lecture_ok, image = video.read()

video.release()

if not lecture_ok:
    raise RuntimeError("Impossible de lire la vidéo.")


# Test 1 : hachage de la même image
empreinte_originale = calculer_empreinte(image)
empreinte_identique = calculer_empreinte(image.copy())

assert empreinte_originale == empreinte_identique

print("TEST IMAGE IDENTIQUE : VALIDÉ")


# Test 2 : modification d'un pixel
image_modifiee = image.copy()

image_modifiee[0, 0, 0] ^= 1

empreinte_modifiee = calculer_empreinte(image_modifiee)

assert empreinte_originale != empreinte_modifiee

print("TEST IMAGE MODIFIÉE : VALIDÉ")


# Test 3 : format SHA-256
assert len(empreinte_originale) == 64

print("TEST LONGUEUR SHA-256 : VALIDÉ")


print("\nEmpreinte originale :", empreinte_originale)
print("Empreinte modifiée :", empreinte_modifiee)