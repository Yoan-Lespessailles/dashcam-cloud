from pathlib import Path

from dashcam.acquisition import AcquisitionVideo


chemin_video = (
    Path(__file__).parent
    / "videos_test"
    / "video_test_30fps.mp4"
)

acquisition = AcquisitionVideo(chemin_video)

print("FPS :", acquisition.fps)
print("Nombre d'images attendu :", acquisition.nombre_images)

nombre_images_lues = 0

try:

    while True:

        image = acquisition.lire_image()

        if image is None:
            break

        nombre_images_lues += 1

finally:

    acquisition.fermer()


print("Nombre d'images lues :", nombre_images_lues)

assert abs(acquisition.fps - 30) < 0.01
assert acquisition.nombre_images == 2339
assert nombre_images_lues == 2339

print("TEST D'ACQUISITION VALIDÉ")