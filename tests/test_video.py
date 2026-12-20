import hashlib
from pathlib import Path

import cv2

# Retrouver la vidéo à partir du dossier du script.
chemin_video = (
    Path(__file__).parent / "videos_test" / "video_test.mp4"
)

if not chemin_video.is_file():
    raise SystemExit(f"Vidéo introuvable : {chemin_video}")

# Ouvrir la vidéo.
video = cv2.VideoCapture(str(chemin_video))

if not video.isOpened():
    video.release()
    raise SystemExit("Impossible d'ouvrir la vidéo.")

nombre_images = 0

try:
    while True:
        # Lire et décoder l'image suivante.
        lecture_ok, image = video.read()

        if not lecture_ok:
            break

        # Convertir les pixels décodés en octets, puis calculer leur hash.
        hash_image = hashlib.sha256(image.tobytes()).hexdigest()

        # Afficher seulement les cinq premières empreintes.
        if nombre_images < 5:
            hauteur, largeur = image.shape[:2]
            print(f"Image {nombre_images} — {largeur} × {hauteur}")
            print("SHA-256 :", hash_image)

        nombre_images += 1

finally:
    # Libérer la vidéo, même si une erreur interrompt le traitement.
    video.release()

if nombre_images == 0:
    raise SystemExit("Aucune image n'a pu être décodée.")

print("\nNombre d'images décodées :", nombre_images)