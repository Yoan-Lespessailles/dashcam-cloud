import os
import cv2
import time
import hashlib
import sqlite3

from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
from threading import Thread, Event
from concurrent.futures import ThreadPoolExecutor
from statistics import mean
import argparse
import csv
from dotenv import load_dotenv
from supabase import create_client
from supabase.client import ClientOptions


# Configuration
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

CHEMIN_VIDEO = Path(__file__).parent / "videos_test" / "video_test.mp4"

VEHICULE_ID = "e2d74c7f-5948-470f-b3c3-1a09cf12933c"

INTERVALLE_ENVOI = 0.5
TAILLE_LOT_MAX = 250

parser = argparse.ArgumentParser()
parser.add_argument('--essai', type=int, required=True)
args = parser.parse_args()

DOSSIER_RESULTATS = Path(__file__).parent / 'resultats' / 'simulation_trois_threads'
DOSSIER_RESULTATS.mkdir(parents=True, exist_ok=True)

trajet_id = str(uuid4())

dossier_local = Path(__file__).parent / "stockage_local"
dossier_local.mkdir(parents=True, exist_ok=True)

chemin_bdd = dossier_local / f"{trajet_id}.db"


# Connexion Supabase
supabase = create_client(
    os.environ["SUPABASE_URL"],
    os.environ["SUPABASE_KEY"],
    options=ClientOptions(
        postgrest_client_timeout=3
    )
)

auth = supabase.auth.sign_in_with_password({
    "email": os.environ["SUPABASE_EMAIL_C1"],
    "password": os.environ["SUPABASE_PASSWORD_C1"]
})

print("Compte connecté :", auth.user.email)


# Initialisation de SQLite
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

print("Base SQLite :", chemin_bdd)


# Ouverture de la vidéo
video = cv2.VideoCapture(str(CHEMIN_VIDEO))

if not video.isOpened():
    connexion.close()
    raise RuntimeError("Impossible d'ouvrir la vidéo.")

fps = video.get(cv2.CAP_PROP_FPS)

nombre_images_attendu = int(
    video.get(cv2.CAP_PROP_FRAME_COUNT)
)

if fps <= 0:
    video.release()
    connexion.close()
    raise RuntimeError("FPS invalides.")


# Création du trajet dans le cloud
supabase.table("trajet").insert({
    "id": trajet_id,
    "conducteur_id": auth.user.id,
    "vehicule_id": VEHICULE_ID,
    "date_debut": datetime.now(timezone.utc).isoformat()
}).execute()

print("Trajet créé :", trajet_id)


# Variables partagées
lecture_terminee = Event()
arret_transmission = Event()

statistiques = {
    "empreintes_confirmees": 0,
    "nombre_lots": 0,
    "nombre_echecs": 0,
    "file_maximale": 0
}

erreurs_worker = []
latences_confirmation = []


# Thread de transmission
def transmettre():

    # Connexion SQLite propre au thread
    bdd = None

    try:
        bdd = sqlite3.connect(chemin_bdd)
        bdd.execute("PRAGMA synchronous=FULL")
        bdd.row_factory = sqlite3.Row

        while not arret_transmission.is_set():

            lot = [
                dict(ligne)
                for ligne in bdd.execute("""
                    SELECT *
                    FROM empreinte_en_attente
                    ORDER BY numero_image
                    LIMIT ?
                """, (TAILLE_LOT_MAX,)).fetchall()
            ]

            if not lot:

                if lecture_terminee.is_set():
                    break

                arret_transmission.wait(INTERVALLE_ENVOI)
                continue

            try:

                # Insertion sans écrasement des doublons
                supabase.table("empreinte").upsert(
                    lot,
                    on_conflict="trajet_id,numero_image",
                    ignore_duplicates=True
                ).execute()

                # Relecture du lot transmis
                numeros = [
                    ligne["numero_image"]
                    for ligne in lot
                ]

                resultat = (
                    supabase.table("empreinte")
                    .select(
                        "id, trajet_id, numero_image, hash, date_capture"
                    )
                    .eq("trajet_id", trajet_id)
                    .in_("numero_image", numeros)
                    .execute()
                )

                distantes = {
                    ligne["numero_image"]: ligne
                    for ligne in resultat.data
                }

                # Vérification des empreintes
                for locale in lot:

                    distante = distantes.get(
                        locale["numero_image"]
                    )

                    if distante is None:
                        raise ValueError(
                            "Empreinte distante manquante"
                        )

                    for champ in [
                        "id",
                        "trajet_id",
                        "numero_image",
                        "hash"
                    ]:

                        if locale[champ] != distante[champ]:
                            raise ValueError(
                                f"Différence détectée : {champ}"
                            )

                    if (
                        datetime.fromisoformat(
                            locale["date_capture"]
                        )
                        != datetime.fromisoformat(
                            distante["date_capture"]
                        )
                    ):
                        raise ValueError(
                            "Date de capture différente"
                        )

            except Exception as erreur:

                statistiques["nombre_echecs"] += 1

                print(
                    f"ÉCHEC DE TRANSMISSION : {erreur}",
                    flush=True
                )

                print(
                    "Empreintes conservées localement.",
                    flush=True
                )

                # Attendre avant de réessayer
                arret_transmission.wait(INTERVALLE_ENVOI)
                continue

            # Disponibilité confirmée par la relecture (horloge locale UTC).
            confirmation = datetime.now(timezone.utc)
            latences_confirmation.extend(
                (confirmation - datetime.fromisoformat(e["date_capture"])).total_seconds()
                for e in lot
            )

            # Suppression uniquement après vérification
            bdd.executemany("""
                DELETE FROM empreinte_en_attente
                WHERE id = ?
            """, [
                (empreinte["id"],)
                for empreinte in lot
            ])

            bdd.commit()

            statistiques["empreintes_confirmees"] += len(lot)
            statistiques["nombre_lots"] += 1

            restant = bdd.execute("""
                SELECT COUNT(*)
                FROM empreinte_en_attente
            """).fetchone()[0]

            print(
                f"Lot confirmé : {len(lot)} empreintes | "
                f"File restante : {restant}",
                flush=True
            )

            arret_transmission.wait(INTERVALLE_ENVOI)

    except Exception as erreur:

        erreurs_worker.append(str(erreur))
        arret_transmission.set()

    finally:

        if bdd is not None:
            bdd.close()


# Thread SQLite : connexion créée et utilisée dans ce thread.
def ouvrir_ecriture():
    bdd = sqlite3.connect(chemin_bdd)
    bdd.execute("PRAGMA synchronous=FULL")
    return bdd


def enregistrer(bdd, empreinte, instant_hash):
    debut = time.monotonic()
    bdd.execute("""
        INSERT INTO empreinte_en_attente
        (id, trajet_id, numero_image, hash, date_capture)
        VALUES (?, ?, ?, ?, ?)
    """, empreinte)
    bdd.commit()
    fin = time.monotonic()

    # Même mesure de la file persistante que dans la version à 2 threads.
    restant = bdd.execute("""
        SELECT COUNT(*) FROM empreinte_en_attente
    """).fetchone()[0]
    statistiques["file_maximale"] = max(
        statistiques["file_maximale"], restant
    )
    return instant_hash, debut, fin, restant


# Thread principal : décodage et hachage.
numero_image = 0
mesures = []
ecriture_precedente = None
erreur_traitement = None
debut_simulation = time.monotonic()
thread_transmission = Thread(target=transmettre)
thread_transmission.start()

try:
    with ThreadPoolExecutor(max_workers=1) as writer:
        bdd_ecriture = writer.submit(ouvrir_ecriture).result()
        try:
            while True:
                temps_cible = debut_simulation + numero_image / fps
                attente = temps_cible - time.monotonic()
                if attente > 0:
                    time.sleep(attente)

                lecture_ok, image = video.read()
                if not lecture_ok:
                    break

                date_capture = datetime.now(timezone.utc).isoformat()
                hash_image = hashlib.sha256(image).hexdigest()
                instant_hash = time.monotonic()

                empreinte = (
                    str(uuid4()), trajet_id, numero_image,
                    hash_image, date_capture
                )

                # Une écriture soumise au maximum, plus le hash courant.
                if ecriture_precedente is not None:
                    mesures.append(ecriture_precedente.result())

                ecriture_precedente = writer.submit(
                    enregistrer, bdd_ecriture, empreinte, instant_hash
                )
                numero_image += 1

                if numero_image % 50 == 0:
                    print(
                        f"Images traitées : {numero_image} | "
                        f"File SQLite (dernier commit) : {mesures[-1][3]}",
                        flush=True
                    )
        finally:
            # Aucun signal de fin avant confirmation de la dernière écriture.
            try:
                if ecriture_precedente is not None:
                    mesure = ecriture_precedente.result()
                    if not mesures or mesures[-1] != mesure:
                        mesures.append(mesure)
            finally:
                writer.submit(bdd_ecriture.close).result()

except Exception as erreur:
    erreur_traitement = str(erreur)
    print("Erreur de traitement ou de persistance :", erreur, flush=True)

finally:
    video.release()
    duree_lecture = time.monotonic() - debut_simulation

    lecture_terminee.set()
    thread_transmission.join(timeout=90)

    if thread_transmission.is_alive():
        print("Délai maximal de récupération atteint.")
        arret_transmission.set()
        thread_transmission.join()


# Mesures locales : fin du hash -> retour du commit.
delais = [fin - h for h, debut, fin, restant in mesures]
ecritures = [fin - debut for h, debut, fin, restant in mesures]
evenements = sorted(
    [(h, 1) for h, _, _, _ in mesures]
    + [(fin, -1) for _, _, fin, _ in mesures]
)
en_attente = maximum_ram = 0
for instant, variation in evenements:
    en_attente += variation
    maximum_ram = max(maximum_ram, en_attente)

# Bilan
duree_totale = time.monotonic() - debut_simulation

nombre_restant = connexion.execute("""
    SELECT COUNT(*)
    FROM empreinte_en_attente
""").fetchone()[0]

connexion.close()

print("\n--- Bilan de la simulation à trois threads ---")

print("Trajet :", trajet_id)
print("Images attendues :", nombre_images_attendu)
print("Images traitées :", numero_image)
print("Empreintes confirmées :", statistiques["empreintes_confirmees"])
print("Empreintes restantes dans SQLite :", nombre_restant)
print("Nombre de lots :", statistiques["nombre_lots"])
print("Échecs de transmission :", statistiques["nombre_echecs"])
print("File maximale observée :", statistiques["file_maximale"])
print("Durée de lecture :", round(duree_lecture, 2), "s")
print("Durée totale :", round(duree_totale, 2), "s")
print("FPS effectifs :", round(numero_image / duree_lecture, 2))
print("Erreurs du thread de transmission :", erreurs_worker)
print("Erreur de traitement :", erreur_traitement)
print("Empreintes persistées :", len(mesures))
print("Hashes non confirmés maximum :", maximum_ram)
print("Persistance moyenne (ms) :", round(mean(delais)*1000, 3) if delais else None)
print("Persistance maximale (ms) :", round(max(delais)*1000, 3) if delais else None)
print("Confirmation cloud moyenne (ms) :", round(mean(latences_confirmation)*1000, 3) if latences_confirmation else None)
print("Confirmation cloud maximale (ms) :", round(max(latences_confirmation)*1000, 3) if latences_confirmation else None)

try:

    resultat = (
        supabase.table("empreinte")
        .select("id", count="exact")
        .eq("trajet_id", trajet_id)
        .limit(1)
        .execute()
    )

    nombre_en_base = resultat.count

except Exception:

    nombre_en_base = None

print("Empreintes présentes dans Supabase :", nombre_en_base)

simulation_validee = (
    numero_image == nombre_images_attendu
    and numero_image == statistiques["empreintes_confirmees"]
    and numero_image == nombre_en_base
    and nombre_restant == 0
    and numero_image > 0
    and not erreurs_worker
    and erreur_traitement is None
    and len(mesures) == numero_image
)

if simulation_validee:

    print("SIMULATION À TROIS THREADS VALIDÉE")

else:

    print("SIMULATION INCOMPLÈTE")

print("Base locale conservée :", chemin_bdd)

# Enregistrement dans un CSV distinct, sans écraser les tests antérieurs.
resultats = {
    "date_test": datetime.now(timezone.utc).isoformat(),
    "essai": args.essai,
    "trajet_id": trajet_id,
    "threads": 3,
    "fps_video": fps,
    "images_attendues": nombre_images_attendu,
    "images_traitees": numero_image,
    "empreintes_persistees": len(mesures),
    "empreintes_confirmees": statistiques["empreintes_confirmees"],
    "empreintes_en_base": nombre_en_base,
    "empreintes_restantes": nombre_restant,
    "nombre_lots": statistiques["nombre_lots"],
    "nombre_echecs": statistiques["nombre_echecs"],
    "file_sqlite_max": statistiques["file_maximale"],
    "duree_lecture_s": round(duree_lecture, 3),
    "duree_totale_s": round(duree_totale, 3),
    "fps_effectifs": round(numero_image / duree_lecture, 2),
    "ecriture_moyenne_ms": round(mean(ecritures)*1000, 4) if ecritures else None,
    "persistance_moyenne_ms": round(mean(delais)*1000, 4) if delais else None,
    "persistance_maximale_ms": round(max(delais)*1000, 4) if delais else None,
    "hashes_non_confirmes_max": maximum_ram,
    "confirmation_cloud_moyenne_ms": round(mean(latences_confirmation)*1000, 4) if latences_confirmation else None,
    "confirmation_cloud_maximale_ms": round(max(latences_confirmation)*1000, 4) if latences_confirmation else None,
    "simulation_validee": simulation_validee,
    "erreur_traitement": erreur_traitement,
    "erreurs_transmission": str(erreurs_worker)
}
fichier_csv = DOSSIER_RESULTATS / "comparaison_trois_threads.csv"
entete = not fichier_csv.exists() or fichier_csv.stat().st_size == 0
with open(fichier_csv, "a", newline="", encoding="utf-8") as fichier:
    writer = csv.DictWriter(fichier, fieldnames=resultats.keys(), delimiter=";")
    if entete:
        writer.writeheader()
    writer.writerow(resultats)
print("Résultats enregistrés dans :", fichier_csv)
if not simulation_validee:
    raise SystemExit(1)
