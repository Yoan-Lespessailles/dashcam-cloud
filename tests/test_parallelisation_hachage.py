
import os
import cv2
import time
import hashlib
import csv

from pathlib import Path
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from statistics import mean
from datetime import datetime, timezone


# Configuration
CHEMIN_VIDEO = (
    Path(__file__).parent
    / "videos_test"
    / "video_test_30fps.mp4"
)

DOSSIER_RESULTATS = (
    Path(__file__).parent
    / "resultats"
    / "parallelisation_hachage"
)

DOSSIER_RESULTATS.mkdir(parents=True, exist_ok=True)

FICHIER_CSV = (
    DOSSIER_RESULTATS / "comparaison_hachage_parallele.csv"
)

MAX_EN_ATTENTE = 8

DATE_TEST = datetime.now(timezone.utc).isoformat()


# Calcul d'une empreinte
def calculer_hash(image, instant_soumission):

    debut = time.monotonic()

    empreinte = hashlib.sha256(image).hexdigest()

    fin = time.monotonic()

    return (
        empreinte,
        fin - debut,
        debut - instant_soumission
    )


# Benchmark d'une configuration
def tester_hachage(nombre_workers):

    video = cv2.VideoCapture(str(CHEMIN_VIDEO))

    if not video.isOpened():
        video.release()
        raise RuntimeError("Impossible d'ouvrir la vidéo.")

    nombre_attendu = int(
        video.get(cv2.CAP_PROP_FRAME_COUNT)
    )

    empreintes = []
    durees_hachage = []
    attentes = []

    taches = deque()

    file_maximale = 0

    temps_decodage = 0

    debut_test = time.monotonic()
    debut_cpu = time.process_time()

    def recuperer_resultat(tache):

        empreinte, duree, attente = tache.result()

        empreintes.append(empreinte)
        durees_hachage.append(duree)
        attentes.append(attente)

    try:

        with ThreadPoolExecutor(
            max_workers=nombre_workers
        ) as executor:

            while True:

                # Limitation du nombre de tâches en attente
                if len(taches) >= MAX_EN_ATTENTE:
                    recuperer_resultat(taches.popleft())

                # Décodage de l'image
                debut_decodage = time.monotonic()

                lecture_ok, image = video.read()

                temps_decodage += (
                    time.monotonic() - debut_decodage
                )

                if not lecture_ok:
                    break

                # Soumission du hachage à un worker
                tache = executor.submit(
                    calculer_hash,
                    image,
                    time.monotonic()
                )

                taches.append(tache)

                file_maximale = max(
                    file_maximale,
                    len(taches)
                )

            # Récupération des dernières empreintes
            while taches:
                recuperer_resultat(taches.popleft())

    finally:

        video.release()

    duree_totale = time.monotonic() - debut_test
    temps_cpu = time.process_time() - debut_cpu

    if len(empreintes) != nombre_attendu:
        raise RuntimeError("Nombre d'empreintes incorrect.")

    resultats = {
        "date_test": DATE_TEST,
        "workers": nombre_workers,
        "images_traitees": len(empreintes),
        "temps_total_s": round(duree_totale, 3),
        "temps_decodage_s": round(temps_decodage, 3),
        "hachage_moyen_ms": round(
            mean(durees_hachage) * 1000, 3
        ),
        "hachage_maximal_ms": round(
            max(durees_hachage) * 1000, 3
        ),
        "attente_moyenne_ms": round(
            mean(attentes) * 1000, 3
        ),
        "attente_maximale_ms": round(
            max(attentes) * 1000, 3
        ),
        "fps_effectifs": round(
            len(empreintes) / duree_totale, 2
        ),
        "temps_cpu_s": round(temps_cpu, 3),
        "cpu_moyen_pct": round(
            temps_cpu / duree_totale * 100, 2
        ),
        "file_maximale": file_maximale
    }

    return empreintes, resultats


# Enregistrement des résultats
def enregistrer_resultats(resultats):

    ecrire_entete = (
        not FICHIER_CSV.exists()
        or FICHIER_CSV.stat().st_size == 0
    )

    with FICHIER_CSV.open(
        "a", newline="", encoding="utf-8"
    ) as fichier:

        writer = csv.DictWriter(
            fichier,
            fieldnames=resultats.keys(),
            delimiter=";"
        )

        if ecrire_entete:
            writer.writeheader()

        writer.writerow(resultats)


# Exécution des essais
print("Processeurs logiques :", os.cpu_count())
print("Vidéo :", CHEMIN_VIDEO.name)

reference = None

ordres = [
    [1, 2, 3, 4],
    [4, 3, 2, 1],
    [2, 4, 1, 3]
]

for essai, ordre in enumerate(ordres, start=1):

    for nombre_workers in ordre:

        print(
            f"\n--- Essai {essai} : "
            f"{nombre_workers} worker(s) ---",
            flush=True
        )

        empreintes, resultats = tester_hachage(
            nombre_workers
        )

        if reference is None:
            reference = empreintes

        conformite = empreintes == reference

        resultats["essai"] = essai
        resultats["conformite"] = conformite

        for cle, valeur in resultats.items():
            print(f"{cle} : {valeur}")

        enregistrer_resultats(resultats)

        if not conformite:
            raise RuntimeError(
                "Les empreintes ne sont pas conformes."
            )

        # Pause entre les essais
        time.sleep(10)

print("\n--- Comparaison terminée ---")
print("Conformité de toutes les empreintes : VALIDÉE")
print("Résultats enregistrés dans :", FICHIER_CSV)