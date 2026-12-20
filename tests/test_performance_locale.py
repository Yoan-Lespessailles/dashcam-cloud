import cv2
import time
import hashlib
import csv

from pathlib import Path
from datetime import datetime, timezone

CHEMIN_VIDEO = Path(__file__).parent / "videos_test" / "video_test.mp4"

CHEMIN_RESULTATS = Path(__file__).parent / "resultats" / "performance_locale"
CHEMIN_RESULTATS.mkdir(parents=True, exist_ok=True)

FICHIER_CSV = CHEMIN_RESULTATS / "comparaison_locale.csv"


def mesurer_performance(avec_hachage):

    video = cv2.VideoCapture(str(CHEMIN_VIDEO))

    if not video.isOpened():
        video.release()
        raise RuntimeError("Impossible d'ouvrir la vidéo.")

    fps_video = video.get(cv2.CAP_PROP_FPS)

    nombre_images = 0
    temps_decodage = 0
    temps_hachage = 0

    debut_test = time.perf_counter()

    try:
        while True:

            # Mesure du décodage
            debut = time.perf_counter()

            lecture_ok, image = video.read()

            temps_decodage += time.perf_counter() - debut

            if not lecture_ok:
                break

            # Mesure du calcul SHA-256
            if avec_hachage:

                debut = time.perf_counter()

                hashlib.sha256(image.tobytes()).hexdigest()

                temps_hachage += time.perf_counter() - debut

            nombre_images += 1

    finally:
        video.release()

    duree_totale = time.perf_counter() - debut_test

    if nombre_images == 0:
        raise RuntimeError("Aucune image décodée.")

    return {
        "date_test": datetime.now(timezone.utc).isoformat(),
        "hachage": avec_hachage,
        "fps_video": fps_video,
        "nombre_images": nombre_images,
        "temps_decodage_s": round(temps_decodage, 3),
        "temps_hachage_s": round(temps_hachage, 3),
        "duree_totale_s": round(duree_totale, 3),
        "fps_traitement": round(nombre_images / duree_totale, 2)
    }


# Exécution des deux tests
resultats = [
    mesurer_performance(False),
    mesurer_performance(True)
]


# Affichage des résultats
for resultat in resultats:

    print("\n--- Résultat ---")

    for cle, valeur in resultat.items():
        print(f"{cle} : {valeur}")


# Export CSV
ecrire_entete = not FICHIER_CSV.exists() or FICHIER_CSV.stat().st_size == 0

with open(FICHIER_CSV, "a", newline="", encoding="utf-8") as fichier:

    writer = csv.DictWriter(
        fichier,
        fieldnames=resultats[0].keys(),
        delimiter=";"
    )

    if ecrire_entete:
        writer.writeheader()

    writer.writerows(resultats)

print("\nRésultats enregistrés dans :", FICHIER_CSV)