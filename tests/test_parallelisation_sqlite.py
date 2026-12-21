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
from concurrent.futures import ThreadPoolExecutor


# Configuration
DOSSIER_TESTS = Path(__file__).resolve().parent

CHEMIN_VIDEO = DOSSIER_TESTS / "videos_test" / "video_test.mp4"

DOSSIER_LOCAL = DOSSIER_TESTS / "stockage_local"
DOSSIER_LOCAL.mkdir(parents=True, exist_ok=True)

DOSSIER_RESULTATS = (
    DOSSIER_TESTS / "resultats" / "parallelisation_sqlite"
)

DOSSIER_RESULTATS.mkdir(parents=True, exist_ok=True)

FICHIER_CSV = DOSSIER_RESULTATS / "comparaison_parallelisation.csv"


parser = argparse.ArgumentParser()

parser.add_argument(
    "--essai",
    type=int,
    required=True
)

args = parser.parse_args()


# Initialisation de SQLite
def ouvrir_bdd(chemin_bdd):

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

    return connexion


# Écriture persistante d'une empreinte
def enregistrer_empreinte(
    connexion,
    empreinte,
    instant_hash
):

    debut = time.perf_counter()

    connexion.execute("""
        INSERT INTO empreinte_en_attente
        (id, trajet_id, numero_image, hash, date_capture)
        VALUES (?, ?, ?, ?, ?)
    """, empreinte)

    connexion.commit()

    fin = time.perf_counter()

    return {
        "temps_ecriture": fin - debut,
        "delai_persistance": fin - instant_hash,
        "instant_hash": instant_hash,
        "instant_commit": fin
    }


# Lecture des empreintes persistées
def lire_empreintes(connexion):

    return connexion.execute("""
        SELECT numero_image, hash
        FROM empreinte_en_attente
        ORDER BY numero_image
    """).fetchall()


# Calcul du nombre maximal d'empreintes non persistées
def calculer_file_maximale(mesures):

    evenements = []

    for mesure in mesures:

        evenements.append(
            (mesure["instant_hash"], 1)
        )

        evenements.append(
            (mesure["instant_commit"], -1)
        )

    evenements.sort()

    nombre_en_attente = 0
    maximum = 0

    for instant, variation in evenements:

        nombre_en_attente += variation

        maximum = max(
            maximum,
            nombre_en_attente
        )

    return maximum


# Mesure des performances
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

    numero_image = 0

    temps_decodage = []
    temps_hachage = []
    mesures_stockage = []

    with tempfile.TemporaryDirectory(
        dir=DOSSIER_LOCAL
    ) as dossier:

        chemin_bdd = Path(dossier) / "empreintes.db"

        executor = None
        connexion = None
        ecriture_precedente = None

        try:

            # En mode parallèle, la connexion SQLite
            # appartient au thread d'écriture.
            if methode == "parallele":

                executor = ThreadPoolExecutor(
                    max_workers=1
                )

                connexion = executor.submit(
                    ouvrir_bdd,
                    chemin_bdd
                ).result()

            else:

                connexion = ouvrir_bdd(chemin_bdd)


            debut_total = time.perf_counter()

            while True:

                # Décodage vidéo
                debut = time.perf_counter()

                lecture_ok, image = video.read()

                fin = time.perf_counter()

                if not lecture_ok:
                    break

                temps_decodage.append(fin - debut)

                date_capture = datetime.now(
                    timezone.utc
                ).isoformat()


                # Calcul SHA-256
                debut = time.perf_counter()

                hash_image = hashlib.sha256(
                    image
                ).hexdigest()

                instant_hash = time.perf_counter()

                temps_hachage.append(
                    instant_hash - debut
                )


                # Métadonnées
                empreinte = (
                    str(uuid4()),
                    trajet_id,
                    numero_image,
                    hash_image,
                    date_capture
                )


                # Mode séquentiel
                if methode == "sequentiel":

                    mesure = enregistrer_empreinte(
                        connexion,
                        empreinte,
                        instant_hash
                    )

                    mesures_stockage.append(mesure)


                # Mode parallèle
                else:

                    # On attend la confirmation de
                    # l'écriture précédente avant
                    # de soumettre la suivante.
                    if ecriture_precedente is not None:

                        mesures_stockage.append(
                            ecriture_precedente.result()
                        )

                    ecriture_precedente = executor.submit(
                        enregistrer_empreinte,
                        connexion,
                        empreinte,
                        instant_hash
                    )


                numero_image += 1


            # Attendre la dernière écriture
            if ecriture_precedente is not None:

                mesures_stockage.append(
                    ecriture_precedente.result()
                )


            duree_totale = (
                time.perf_counter() - debut_total
            )


            # Relecture hors chronométrage
            if methode == "parallele":

                empreintes = executor.submit(
                    lire_empreintes,
                    connexion
                ).result()

            else:

                empreintes = lire_empreintes(
                    connexion
                )


            # Vérification du nombre d'empreintes
            if (
                numero_image != nombre_images_attendu
                or len(empreintes) != numero_image
                or len(mesures_stockage) != numero_image
                or numero_image == 0
            ):

                raise RuntimeError(
                    "Traitement incomplet."
                )


            temps_ecriture = [
                mesure["temps_ecriture"]
                for mesure in mesures_stockage
            ]

            delais_persistance = [
                mesure["delai_persistance"]
                for mesure in mesures_stockage
            ]


            resultats = {
                "date_test": datetime.now(
                    timezone.utc
                ).isoformat(),

                "essai": args.essai,
                "methode": methode,
                "fps_video": fps_video,
                "nombre_images": numero_image,

                "temps_total_s": round(
                    duree_totale, 3
                ),

                "temps_decodage_s": round(
                    sum(temps_decodage), 3
                ),

                "temps_hachage_s": round(
                    sum(temps_hachage), 3
                ),

                "temps_ecriture_s": round(
                    sum(temps_ecriture), 3
                ),

                "ecriture_moyenne_ms": round(
                    mean(temps_ecriture) * 1000, 4
                ),

                "ecriture_maximale_ms": round(
                    max(temps_ecriture) * 1000, 4
                ),

                "persistance_moyenne_ms": round(
                    mean(delais_persistance) * 1000, 4
                ),

                "persistance_maximale_ms": round(
                    max(delais_persistance) * 1000, 4
                ),

                "empreintes_non_persistees_max":
                    calculer_file_maximale(
                        mesures_stockage
                    ),

                "traitement_moyen_ms": round(
                    duree_totale / numero_image * 1000,
                    3
                ),

                "fps_effectifs": round(
                    numero_image / duree_totale, 2
                )
            }

            return resultats, empreintes

        finally:

            video.release()

            try:

                if connexion is not None:

                    if executor is not None:

                        executor.submit(
                            connexion.close
                        ).result()

                    else:

                        connexion.close()

            finally:

                if executor is not None:

                    executor.shutdown(wait=True)


# Alternance de l'ordre des méthodes
if args.essai % 2 == 0:

    methodes = ["parallele", "sequentiel"]

else:

    methodes = ["sequentiel", "parallele"]


resultats = {}
empreintes = {}

for methode in methodes:

    print(f"\n--- Méthode : {methode.upper()} ---")

    resultats[methode], empreintes[methode] = (
        mesurer_performances(methode)
    )

    for cle, valeur in resultats[methode].items():

        print(f"{cle} : {valeur}")


# Vérification de la conformité
conformite = (
    empreintes["sequentiel"]
    == empreintes["parallele"]
)

print("\n--- Vérification de conformité ---")

print("Empreintes identiques :", conformite)


# Comparaison des performances
temps_sequentiel = (
    resultats["sequentiel"]["temps_total_s"]
)

temps_parallele = (
    resultats["parallele"]["temps_total_s"]
)

gain = temps_sequentiel - temps_parallele

gain_pourcentage = (
    gain / temps_sequentiel * 100
)

acceleration = temps_sequentiel / temps_parallele

print("\n--- Comparaison ---")

print("Gain temporel :", round(gain, 3), "s")

print("Réduction du temps :", round(gain_pourcentage, 2), "%")

print("Facteur d'accélération :", round(acceleration, 3))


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
        fieldnames=list(
            resultats["sequentiel"].keys()
        ),
        delimiter=";"
    )

    if ecrire_entete:
        writer.writeheader()

    writer.writerows(resultats.values())

print("\nRésultats enregistrés dans :", FICHIER_CSV)

if not conformite:
    raise RuntimeError("Empreintes différentes.")