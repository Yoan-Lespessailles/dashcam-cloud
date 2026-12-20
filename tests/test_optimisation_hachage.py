import cv2
import hashlib
import time
import csv

from datetime import datetime
from pathlib import Path

DOSSIER_TESTS = Path(__file__).resolve().parent

VIDEO = DOSSIER_TESTS / "videos_test" / "video_test.mp4"

RESULTATS = (
    DOSSIER_TESTS
    / "resultats"
    / "performance_locale"
    / "comparaison_hachage.csv"
)


def tester(methode):
    video = cv2.VideoCapture(str(VIDEO))

    if not video.isOpened():
        raise RuntimeError("Impossible d'ouvrir la vidéo.")

    empreintes = []
    temps_hachage = 0

    debut = time.perf_counter()

    try:
        while True:
            succes, image = video.read()

            if not succes:
                break

            debut_hachage = time.perf_counter()

            if methode == "tobytes":
                empreinte = hashlib.sha256(
                    image.tobytes()
                ).hexdigest()

            else:
                empreinte = hashlib.sha256(
                    image
                ).hexdigest()

            temps_hachage += (
                time.perf_counter() - debut_hachage
            )

            empreintes.append(empreinte)

        duree = time.perf_counter() - debut

    finally:
        video.release()

    nombre = len(empreintes)

    if nombre == 0:
        raise RuntimeError("Aucune image décodée.")

    resultat = {
        "methode": methode,
        "nombre_images": nombre,
        "temps_total_s": round(duree, 3),
        "temps_hachage_s": round(temps_hachage, 3),
        "hachage_moyen_ms": round(
            temps_hachage / nombre * 1000, 3
        ),
        "fps_effectifs": round(nombre / duree, 2)
    }

    print(f"\nMéthode : {methode}\n")

    for cle, valeur in resultat.items():
        print(f"{cle} : {valeur}")

    return resultat, empreintes


resultat1, empreintes1 = tester("tobytes")
resultat2, empreintes2 = tester("direct")

conforme = empreintes1 == empreintes2

print("\n--- Vérification de conformité ---")
print(f"Empreintes identiques : {conforme}")

date_test = datetime.now().isoformat(timespec="seconds")

RESULTATS.parent.mkdir(parents=True, exist_ok=True)

nouveau_fichier = not RESULTATS.exists()

with RESULTATS.open("a", newline="", encoding="utf-8") as fichier:

    for resultat in [resultat1, resultat2]:
        resultat["date_test"] = date_test
        resultat["conforme"] = conforme

    writer = csv.DictWriter(
        fichier,
        fieldnames=list(resultat1.keys()),
        delimiter=";"
    )

    if nouveau_fichier:
        writer.writeheader()

    writer.writerows([resultat1, resultat2])

print(f"\nRésultats enregistrés dans : {RESULTATS}")