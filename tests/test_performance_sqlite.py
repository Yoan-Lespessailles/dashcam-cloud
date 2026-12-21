import cv2
import time
import hashlib
import sqlite3
import csv
import argparse
import tempfile

from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
from statistics import mean


# Configuration
DOSSIER_TESTS = Path(__file__).resolve().parent

CHEMIN_VIDEO = DOSSIER_TESTS / "videos_test" / "video_test.mp4"

DOSSIER_LOCAL = DOSSIER_TESTS / "stockage_local"
DOSSIER_LOCAL.mkdir(parents=True, exist_ok=True)

DOSSIER_RESULTATS = (
    DOSSIER_TESTS / "resultats" / "performance_sqlite"
)

DOSSIER_RESULTATS.mkdir(parents=True, exist_ok=True)

FICHIER_CSV = DOSSIER_RESULTATS / "comparaison_sqlite.csv"

parser = argparse.ArgumentParser()

parser.add_argument(
    "--essai",
    type=int,
    required=True
)

args = parser.parse_args()


def mesurer_performances(methode):

    video = cv2.VideoCapture(str(CHEMIN_VIDEO))

    if not video.isOpened():
        video.release()
        raise RuntimeError("Impossible d'ouvrir la vidéo.")

    fps_video = video.get(cv2.CAP_PROP_FPS)

    nombre_images_attendu = int(
        video.get(cv2.CAP_PROP_FRAME_COUNT)
    )

    trajet_id = str(uuid4())

    empreintes_ram = []

    temps_decodage = []
    temps_hachage = []
    temps_stockage = []

    numero_image = 0

    # Base temporaire sur le même espace de stockage
    # que la simulation résiliente
    with tempfile.TemporaryDirectory(
        dir=DOSSIER_LOCAL
    ) as dossier:

        connexion = None

        try:

            if methode == "sqlite":

                chemin_bdd = Path(dossier) / "empreintes.db"

                connexion = sqlite3.connect(chemin_bdd)

                connexion.execute("PRAGMA journal_mode=WAL")
                connexion.execute("PRAGMA synchronous=FULL")

                connexion.execute("""
                    CREATE TABLE empreinte_en_attente (
                        id TEXT PRIMARY KEY,
                        trajet_id TEXT NOT NULL,
                        numero_image INTEGER NOT NULL,
                        hash TEXT NOT NULL,
                        date_capture TEXT NOT NULL,
                        UNIQUE (trajet_id, numero_image)
                    )
                """)

                connexion.commit()

            debut_total = time.perf_counter()

            while True:

                # Décodage
                debut = time.perf_counter()

                lecture_ok, image = video.read()

                fin = time.perf_counter()

                if not lecture_ok:
                    break

                temps_decodage.append(fin - debut)

                date_capture = datetime.now(
                    timezone.utc
                ).isoformat()

                # Hachage SHA-256
                debut = time.perf_counter()

                hash_image = hashlib.sha256(image).hexdigest()

                temps_hachage.append(
                    time.perf_counter() - debut
                )

                # Mêmes données dans les deux méthodes
                empreinte = (
                    str(uuid4()),
                    trajet_id,
                    numero_image,
                    hash_image,
                    date_capture
                )

                # Mesure du stockage
                debut = time.perf_counter()

                if methode == "ram":

                    empreintes_ram.append(empreinte)

                else:

                    connexion.execute("""
                        INSERT INTO empreinte_en_attente
                        (
                            id,
                            trajet_id,
                            numero_image,
                            hash,
                            date_capture
                        )
                        VALUES (?, ?, ?, ?, ?)
                    """, empreinte)

                    connexion.commit()

                temps_stockage.append(
                    time.perf_counter() - debut
                )

                numero_image += 1

            duree_totale = time.perf_counter() - debut_total

            # Relecture des empreintes hors chronométrage
            if methode == "sqlite":

                empreintes = connexion.execute("""
                    SELECT numero_image, hash
                    FROM empreinte_en_attente
                    ORDER BY numero_image
                """).fetchall()

            else:

                empreintes = [
                    (ligne[2], ligne[3])
                    for ligne in empreintes_ram
                ]

            if (
                numero_image != nombre_images_attendu
                or len(empreintes) != numero_image
                or numero_image == 0
            ):
                raise RuntimeError("Traitement incomplet.")

            resultats = {
                "date_test": datetime.now(
                    timezone.utc
                ).isoformat(),
                "essai": args.essai,
                "methode": methode,
                "fps_video": fps_video,
                "nombre_images": numero_image,
                "temps_total_s": round(duree_totale, 3),
                "temps_decodage_s": round(
                    sum(temps_decodage), 3
                ),
                "temps_hachage_s": round(
                    sum(temps_hachage), 3
                ),
                "temps_stockage_s": round(
                    sum(temps_stockage), 6
                ),
                "stockage_moyen_ms": round(
                    mean(temps_stockage) * 1000, 4
                ),
                "stockage_maximal_ms": round(
                    max(temps_stockage) * 1000, 4
                ),
                "traitement_moyen_ms": round(
                    duree_totale / numero_image * 1000, 3
                ),
                "fps_effectifs": round(
                    numero_image / duree_totale, 2
                )
            }

            return resultats, empreintes

        finally:

            video.release()

            if connexion is not None:
                connexion.close()


# Alternance de l'ordre des méthodes
if args.essai % 2 == 0:
    methodes = ["sqlite", "ram"]
else:
    methodes = ["ram", "sqlite"]


resultats = {}
empreintes = {}

for methode in methodes:

    print(f"\n--- Méthode : {methode.upper()} ---")

    resultats[methode], empreintes[methode] = (
        mesurer_performances(methode)
    )

    for cle, valeur in resultats[methode].items():
        print(f"{cle} : {valeur}")


# Vérification de conformité
conformite = empreintes["ram"] == empreintes["sqlite"]

print("\n--- Vérification de conformité ---")

print("Empreintes identiques :", conformite)


# Comparaison des performances
temps_ram = resultats["ram"]["temps_total_s"]
temps_sqlite = resultats["sqlite"]["temps_total_s"]

surcout = temps_sqlite - temps_ram

surcout_pourcentage = surcout / temps_ram * 100

print("\n--- Comparaison ---")

print("Surcoût SQLite :", round(surcout, 3), "s")

print("Surcoût relatif :", round(surcout_pourcentage, 2), "%")


# Enregistrement dans le CSV
for resultat in resultats.values():

    resultat["empreintes_identiques"] = conformite

ecrire_entete = (
    not FICHIER_CSV.exists()
    or FICHIER_CSV.stat().st_size == 0
)

with open(
    FICHIER_CSV,
    "a",
    newline="",
    encoding="utf-8"
) as fichier:

    writer = csv.DictWriter(
        fichier,
        fieldnames=list(resultats["ram"].keys()),
        delimiter=";"
    )

    if ecrire_entete:
        writer.writeheader()

    writer.writerows(resultats.values())

print("\nRésultats enregistrés dans :", FICHIER_CSV)

if not conformite:
    raise RuntimeError("Les empreintes sont différentes.")