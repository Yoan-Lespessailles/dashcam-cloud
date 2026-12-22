import os
import signal
import cv2
import time
import hashlib
import sqlite3

from pathlib import Path
from collections import deque
from concurrent.futures import TimeoutError
from uuid import uuid4
from datetime import datetime, timezone
from threading import Thread, Event
from concurrent.futures import ThreadPoolExecutor
from statistics import mean
from math import ceil
from contextlib import contextmanager
import argparse
import csv
from dotenv import load_dotenv
from supabase import create_client
from supabase.client import ClientOptions


# Configuration
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

parser = argparse.ArgumentParser()

parser.add_argument("--essai", type=int, required=True)

parser.add_argument("--threads", type=int, choices=[3, 4, 5], required=True)

parser.add_argument(
    "--coupure", type=int, choices=[5, 30, 60], required=True
)

args = parser.parse_args()

if args.threads != 3:
    parser.error("Ce test utilise uniquement trois threads.")

DEBUT_COUPURE = 10
FIN_COUPURE = DEBUT_COUPURE + args.coupure

args.fps = 30
NB_WORKERS = args.threads - 3
MAX_TACHES = 8

CHEMIN_VIDEO = (
    Path(__file__).parent
    / "videos_test"
    / f"video_test_{args.fps}fps.mp4"
)

VEHICULE_ID = "e2d74c7f-5948-470f-b3c3-1a09cf12933c"

INTERVALLE_ENVOI = 0.5
TAILLE_LOT_MAX = 250

DOSSIER_RESULTATS = (
    Path(__file__).parent
    / "resultats"
    / "arret_brutal_architecture_finale"
)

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

if abs(fps - args.fps) > 0.01:
    video.release()
    connexion.close()
    raise RuntimeError(
        f"Cadence attendue : {args.fps} FPS, "
        f"cadence réelle : {fps} FPS."
    )

print("Vidéo utilisée :", CHEMIN_VIDEO.name)
print("Cadence :", fps, "FPS")
print("Budget par image :", round(1000 / fps, 2), "ms")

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
# Les mesures sont conservées en RAM et écrites après la simulation.
# Chaque liste est alimentée uniquement par le thread correspondant.
profil_images = []
profil_ecritures = []
profil_cloud = []

@contextmanager
def chronometrer(ligne, cle):
    debut = time.monotonic()
    try:
        yield
    finally:
        ligne[cle] = (time.monotonic() - debut) * 1000



class CoupureSimulee(ConnectionError):
    pass


coupure = {
    "echecs_simules": 0,
    "echecs_reels": 0,
    "file_reprise": None,
    "cible_rattrapage": None,
    "premiere_confirmation_s": None,
    "rattrapage_s": None
}


# Thread de transmission
def transmettre():

    # Connexion SQLite propre au thread
    bdd = None

    try:
        bdd = sqlite3.connect(chemin_bdd)
        bdd.execute("PRAGMA synchronous=FULL")
        bdd.row_factory = sqlite3.Row

        while not arret_transmission.is_set():

            mesure_lot = {
                "tentative": len(profil_cloud) + 1,
                "temps_s": time.monotonic() - debut_simulation,
                "taille_lot": 0, "numero_debut": None, "numero_fin": None,
                "statut": "lecture", "lecture_sqlite_ms": None,
                "envoi_ms": None, "relecture_ms": None,
                "verification_ms": None, "suppression_commit_ms": None,
                "attente_intervalle_ms": None
            }
            profil_cloud.append(mesure_lot)
            debut_lot = time.monotonic()
            lot = [
                dict(ligne)
                for ligne in bdd.execute("""
                    SELECT *
                    FROM empreinte_en_attente
                    ORDER BY numero_image
                    LIMIT ?
                """, (TAILLE_LOT_MAX,)).fetchall()
            ]

            mesure_lot["lecture_sqlite_ms"] = (time.monotonic() - debut_lot) * 1000
            mesure_lot["taille_lot"] = len(lot)
            if not lot:
                mesure_lot["statut"] = "vide"

                if lecture_terminee.is_set():
                    break

                with chronometrer(mesure_lot, "attente_intervalle_ms"):
                    arret_transmission.wait(INTERVALLE_ENVOI)
                continue

            mesure_lot["numero_debut"] = lot[0]["numero_image"]
            mesure_lot["numero_fin"] = lot[-1]["numero_image"]
            mesure_lot["statut"] = "en_cours"
            try:

                temps = time.monotonic() - debut_simulation

                if DEBUT_COUPURE <= temps < FIN_COUPURE:
                    raise CoupureSimulee("Réseau indisponible (simulation)")

                if temps >= FIN_COUPURE and coupure["file_reprise"] is None:
                    restant, dernier = bdd.execute(
                        "SELECT COUNT(*), MAX(numero_image) "
                        "FROM empreinte_en_attente"
                    ).fetchone()

                    coupure["file_reprise"] = restant
                    coupure["cible_rattrapage"] = dernier

                    print("RETOUR DU RÉSEAU", flush=True)
                    print("Empreintes en attente :", restant, flush=True)

                # Insertion sans écrasement des doublons
                with chronometrer(mesure_lot, "envoi_ms"):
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

                with chronometrer(mesure_lot, "relecture_ms"):
                    resultat = (
                        supabase.table("empreinte")
                        .select(
                            "id, trajet_id, numero_image, hash, date_capture"
                        )
                        .eq("trajet_id", trajet_id)
                        .in_("numero_image", numeros)
                        .execute()
                    )

                with chronometrer(mesure_lot, "verification_ms"):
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

                if isinstance(erreur, CoupureSimulee):
                    coupure["echecs_simules"] += 1
                    mesure_lot["statut"] = "echec_simule"
                else:
                    coupure["echecs_reels"] += 1
                    mesure_lot["statut"] = "echec"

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
                with chronometrer(mesure_lot, "attente_intervalle_ms"):
                    arret_transmission.wait(INTERVALLE_ENVOI)
                continue

            # Disponibilité confirmée par la relecture (horloge locale UTC).
            confirmation = datetime.now(timezone.utc)
            temps_confirmation = time.monotonic() - debut_simulation

            if coupure["file_reprise"] is not None:

                if coupure["premiere_confirmation_s"] is None:
                    coupure["premiere_confirmation_s"] = (
                        temps_confirmation - FIN_COUPURE
                    )

                if (
                    coupure["rattrapage_s"] is None
                    and coupure["cible_rattrapage"] is not None
                    and lot[-1]["numero_image"] >= coupure["cible_rattrapage"]
                ):
                    coupure["rattrapage_s"] = (
                        temps_confirmation - FIN_COUPURE
                    )
                    print("RETARD RATTRAPÉ", flush=True)

            latences_confirmation.extend(
                (confirmation - datetime.fromisoformat(e["date_capture"])).total_seconds()
                for e in lot
            )

            # Suppression uniquement après vérification
            with chronometrer(mesure_lot, "suppression_commit_ms"):
                bdd.executemany("""
                    DELETE FROM empreinte_en_attente
                    WHERE id = ?
                """, [
                    (empreinte["id"],)
                    for empreinte in lot
                ])

                bdd.commit()
            mesure_lot["statut"] = "confirme"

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

            with chronometrer(mesure_lot, "attente_intervalle_ms"):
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
    fin_insertion = time.monotonic()
    bdd.commit()

    if empreinte[2] == 599:
        print("Images traitées : 600", flush=True)
        print("ARRÊT BRUTAL APRÈS COMMIT SQLITE", flush=True)
        os.kill(os.getpid(), signal.SIGKILL)

    fin = time.monotonic()
    profil_ecritures.append({
        "numero_image": empreinte[2],
        "attente_avant_ecriture_ms": (debut - instant_hash) * 1000,
        "insertion_sqlite_ms": (fin_insertion - debut) * 1000,
        "commit_sqlite_ms": (fin - fin_insertion) * 1000,
        "persistance_ms": (fin - instant_hash) * 1000
    })

    # Même mesure de la file persistante que dans la version à 2 threads.
    restant = bdd.execute("""
        SELECT COUNT(*) FROM empreinte_en_attente
    """).fetchone()[0]
    statistiques["file_maximale"] = max(
        statistiques["file_maximale"], restant
    )
    return instant_hash, debut, fin, restant


# Thread principal : décodage, ordonnancement et remise en ordre.
numero_image = 0
mesures = []
ecriture_precedente = None
erreur_traitement = None
taches = deque()
file_hash_max = 0
sequence = hashlib.sha256()
debut_simulation = time.monotonic()
debut_cpu = time.process_time()
thread_transmission = Thread(target=transmettre)
thread_transmission.start()


def calculer_hash(image, instant_soumission):
    debut = time.monotonic()
    valeur = hashlib.sha256(image).hexdigest()
    fin = time.monotonic()
    return valeur, debut, fin, debut - instant_soumission


def soumettre_ecriture(meta, resultat_hash, writer, bdd):
    global ecriture_precedente
    valeur, debut_hash, instant_hash, attente_hash = resultat_hash
    empreinte = (
        meta["id"], trajet_id, meta["numero_image"],
        valeur, meta["date_capture"]
    )
    debut_attente = time.monotonic()
    if ecriture_precedente is not None:
        mesures.append(ecriture_precedente.result())
    fin_attente = time.monotonic()

    ecriture_precedente = writer.submit(
        enregistrer, bdd, empreinte, instant_hash
    )
    fin_soumission = time.monotonic()
    # SHA-256 de la concaténation ordonnée des SHA-256 binaires.
    sequence.update(bytes.fromhex(valeur))
    cible = meta["temps_cible"]
    profil_images.append({
        "numero_image": meta["numero_image"],
        "temps_cible_s": cible - debut_simulation,
        "debut_decodage_s": meta["debut_decodage"] - debut_simulation,
        "retard_debut_ms": max(0, meta["debut_decodage"] - cible) * 1000,
        "decodage_ms": (meta["fin_decodage"] - meta["debut_decodage"]) * 1000,
        "attente_hash_ms": attente_hash * 1000,
        "hachage_ms": (instant_hash - debut_hash) * 1000,
        "attente_ecriture_precedente_ms": (fin_attente - debut_attente) * 1000,
        "capture_s": meta["fin_decodage"] - debut_simulation,
        "fin_hash_s": instant_hash - debut_simulation,
        "soumission_sqlite_s": fin_soumission - debut_simulation,
        "capture_vers_soumission_ms": (fin_soumission - meta["fin_decodage"]) * 1000,
        "retard_fin_budget_ms": max(0, fin_soumission - (cible + 1/fps)) * 1000
    })


def recuperer_premiere(writer, bdd, timeout=None):
    """Ne retirer une tâche qu'après récupération de son résultat."""
    meta, futur = taches[0]
    resultat = futur.result(timeout=timeout)
    taches.popleft()
    soumettre_ecriture(meta, resultat, writer, bdd)


try:
    with ThreadPoolExecutor(max_workers=1) as writer:
        bdd_ecriture = writer.submit(ouvrir_ecriture).result()
        # L'architecture 3 threads ne crée aucun worker supplémentaire.
        pool = ThreadPoolExecutor(max_workers=NB_WORKERS) if NB_WORKERS else None
        try:
            while True:
                temps_cible = debut_simulation + numero_image / fps

                if pool:
                    # Pendant le temps libre avant la prochaine capture,
                    # vider les résultats prêts, dans l'ordre des images.
                    while taches:
                        restant = temps_cible - time.monotonic()
                        if restant <= 0 and not taches[0][1].done():
                            break
                        try:
                            recuperer_premiere(writer, bdd_ecriture,
                                               timeout=max(0, restant))
                        except TimeoutError:
                            break

                    # Contre-pression : pas d'accumulation illimitée en RAM.
                    if len(taches) >= MAX_TACHES:
                        recuperer_premiere(writer, bdd_ecriture)

                attente = temps_cible - time.monotonic()
                if attente > 0:
                    time.sleep(attente)

                debut_decodage = time.monotonic()
                lecture_ok, image = video.read()
                fin_decodage = time.monotonic()
                if not lecture_ok:
                    break

                meta = {
                    "id": str(uuid4()),
                    "numero_image": numero_image,
                    "date_capture": datetime.now(timezone.utc).isoformat(),
                    "temps_cible": temps_cible,
                    "debut_decodage": debut_decodage,
                    "fin_decodage": fin_decodage
                }

                if pool:
                    futur = pool.submit(calculer_hash, image, time.monotonic())
                    taches.append((meta, futur))
                    file_hash_max = max(file_hash_max, len(taches))
                else:
                    resultat = calculer_hash(image, time.monotonic())
                    soumettre_ecriture(meta, resultat, writer, bdd_ecriture)

                numero_image += 1
                if numero_image % 50 == 0:
                    print(f"Images lues : {numero_image} | "
                          f"Tâches de hachage non récupérées : {len(taches)}",
                          flush=True)

            # Fin de la lecture mesurée avant la vidange du pipeline.
            fin_lecture = time.monotonic()

            while taches:
                recuperer_premiere(writer, bdd_ecriture)

        finally:
            if pool:
                pool.shutdown(wait=True)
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
    duree_persistance = time.monotonic() - debut_simulation
    duree_lecture = (locals().get("fin_lecture", time.monotonic())
                     - debut_simulation)

    lecture_terminee.set()
    thread_transmission.join(timeout=90)
    if thread_transmission.is_alive():
        print("Délai maximal de récupération atteint.")
        arret_transmission.set()
        thread_transmission.join()

temps_cpu = time.process_time() - debut_cpu

# Mesures locales et fenêtre de vulnérabilité capture -> commit.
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

# Les commits SQLite sont effectués dans l'ordre des images.
captures = {l["numero_image"]: l["capture_s"] for l in profil_images}
evenements_capture = []
delais_capture_commit = []
for i, mesure in enumerate(mesures):
    if i not in captures:
        continue
    capture = captures[i]
    commit = mesure[2] - debut_simulation
    delais_capture_commit.append((commit - capture) * 1000)
    evenements_capture.extend([(capture, 1), (commit, -1)])
en_attente = maximum_avant_commit = 0
for instant, variation in sorted(evenements_capture):
    en_attente += variation
    maximum_avant_commit = max(maximum_avant_commit, en_attente)

for ligne, delai in zip(profil_images, delais_capture_commit):
    ligne["capture_vers_commit_ms"] = delai

def p95(valeurs):
    return sorted(valeurs)[ceil(.95 * len(valeurs)) - 1] if valeurs else None

def arrondi(valeur):
    return round(valeur, 3) if valeur is not None else None


# Bilan
duree_totale = time.monotonic() - debut_simulation

nombre_restant = connexion.execute("""
    SELECT COUNT(*)
    FROM empreinte_en_attente
""").fetchone()[0]

connexion.close()

print(f"\n--- Bilan de la simulation à {args.threads} threads ---")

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
print("Hashes calculés non persistés maximum :", maximum_ram)
print("Images capturées non persistées maximum :", maximum_avant_commit)
print("Signature de la séquence :", sequence.hexdigest())
print("File de hachage maximale :", file_hash_max)
print("Capture vers commit P95 (ms) :", arrondi(p95(delais_capture_commit)))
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
    and len(profil_images) == numero_image
    and coupure["echecs_simules"] > 0
    and coupure["echecs_reels"] == 0
    and coupure["rattrapage_s"] is not None
)

if simulation_validee:

    print("SIMULATION VALIDÉE")

else:

    print("SIMULATION INCOMPLÈTE")

print("Base locale conservée :", chemin_bdd)

# Enregistrement dans un CSV distinct, sans écraser les tests antérieurs.
resultats = {
    "date_test": datetime.now(timezone.utc).isoformat(),
    "essai": args.essai,
    "trajet_id": trajet_id,
    "threads": args.threads,
    "workers_hash": NB_WORKERS,
    "file_hash_max": file_hash_max,
    "signature_sequence": sequence.hexdigest(),
    "duree_persistance_s": arrondi(duree_persistance),
    "cpu_processus_s": arrondi(temps_cpu),
    "cpu_moyen_pct": arrondi(temps_cpu / duree_totale * 100),
    "images_avant_commit_max": maximum_avant_commit,
    "capture_commit_moy_ms": arrondi(mean(delais_capture_commit)) if delais_capture_commit else None,
    "capture_commit_p95_ms": arrondi(p95(delais_capture_commit)),
    "capture_commit_max_ms": arrondi(max(delais_capture_commit)) if delais_capture_commit else None,
    "retard_decodage_p95_ms": arrondi(p95([l["retard_debut_ms"] for l in profil_images])),
    "retard_decodage_max_ms": arrondi(max((l["retard_debut_ms"] for l in profil_images), default=None)),
    "images_soumises_hors_budget": sum(l["retard_fin_budget_ms"] > 0 for l in profil_images),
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
    "hashes_non_persistes_max": maximum_ram,
    "confirmation_cloud_moyenne_ms": round(mean(latences_confirmation)*1000, 4) if latences_confirmation else None,
    "confirmation_cloud_maximale_ms": round(max(latences_confirmation)*1000, 4) if latences_confirmation else None,
    "simulation_validee": simulation_validee,
    "erreur_traitement": erreur_traitement,
    "erreurs_transmission": str(erreurs_worker)
}
images_coupure = sum(
    DEBUT_COUPURE <= image["capture_s"] < FIN_COUPURE
    for image in profil_images
)

resultats.update({
    "debut_coupure_s": DEBUT_COUPURE,
    "duree_coupure_s": args.coupure,
    "images_pendant_coupure": images_coupure,
    "fps_pendant_coupure": round(images_coupure / args.coupure, 2),
    "echecs_simules": coupure["echecs_simules"],
    "echecs_reels": coupure["echecs_reels"],
    "file_reprise": coupure["file_reprise"],
    "premiere_confirmation_s": arrondi(
        coupure["premiere_confirmation_s"]
    ),
    "rattrapage_s": arrondi(coupure["rattrapage_s"])
})

print("\\n--- Bilan de la résilience ---")

for cle, valeur in resultats.items():
    print(f"{cle} : {valeur}")

fichier_csv = DOSSIER_RESULTATS / "comparaison_resilience.csv" 
entete = not fichier_csv.exists() or fichier_csv.stat().st_size == 0
with open(fichier_csv, "a", newline="", encoding="utf-8") as fichier:
    writer = csv.DictWriter(fichier, fieldnames=resultats.keys(), delimiter=";")
    if entete:
        writer.writeheader()
    writer.writerow(resultats)
print("Résultats enregistrés dans :", fichier_csv)

# Export après les chronométrages, en distinguant les durées par image et par lot.
# Le percentile 95 utilise le rang supérieur (nearest rank).
def exporter_detail(nom, lignes):
    if not lignes:
        return
    fichier = DOSSIER_RESULTATS / (
        f"{nom}_{args.threads}threads_essai_{args.essai}_{trajet_id[:8]}.csv"
    )
    with fichier.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=lignes[0].keys(), delimiter=";")
        writer.writeheader()
        for ligne in lignes:
            writer.writerow({k: round(v, 6) if isinstance(v, float) else v
                             for k, v in ligne.items()})
    print("Détail :", fichier)

exporter_detail("images", profil_images)
exporter_detail("sqlite", profil_ecritures)
exporter_detail("cloud", profil_cloud)

operations = [
    ("video", profil_images, "decodage_ms"),
    ("video", profil_images, "hachage_ms"),
    ("video", profil_images, "attente_ecriture_precedente_ms"),
    ("video", profil_images, "attente_hash_ms"),
    ("video", profil_images, "capture_vers_soumission_ms"),
    ("video", profil_images, "capture_vers_commit_ms"),
    ("video", profil_images, "retard_debut_ms"),
    ("video", profil_images, "retard_fin_budget_ms"),
    ("sqlite", profil_ecritures, "attente_avant_ecriture_ms"),
    ("sqlite", profil_ecritures, "insertion_sqlite_ms"),
    ("sqlite", profil_ecritures, "commit_sqlite_ms"),
    ("sqlite", profil_ecritures, "persistance_ms"),
]
# Les durées cloud réussies ne sont pas mélangées aux échecs ou sondages vides.
lots_confirmes = [l for l in profil_cloud if l["statut"] == "confirme"]
for cle in ("lecture_sqlite_ms", "envoi_ms", "relecture_ms",
            "verification_ms", "suppression_commit_ms", "attente_intervalle_ms"):
    operations.append(("cloud_lot_confirme", lots_confirmes, cle))

synthese = []
print("\n--- Profilage (durées en ms) ---")
for thread, lignes, cle in operations:
    valeurs = sorted(l[cle] for l in lignes if l.get(cle) is not None)
    if not valeurs:
        continue
    calcul = {
        "essai": args.essai, "trajet_id": trajet_id, "threads": args.threads,
        "thread": thread, "operation": cle, "nombre": len(valeurs),
        "moyenne_ms": mean(valeurs),
        "p95_ms": valeurs[ceil(0.95 * len(valeurs)) - 1],
        "maximum_ms": max(valeurs),
        "total_ms": sum(valeurs)
    }
    synthese.append(calcul)
    print(f"{thread} | {cle} : moy. {calcul['moyenne_ms']:.3f} | "
          f"P95 {calcul['p95_ms']:.3f} | max {calcul['maximum_ms']:.3f}")
exporter_detail("synthese", synthese)
print("Budget par image (ms) :", round(1000/fps, 3))
print("Images soumises hors budget :", sum(
    l["retard_fin_budget_ms"] > 0 for l in profil_images))
print("Attention : les temps des threads se chevauchent ; "
      "leurs totaux ne doivent pas être additionnés.")

if not simulation_validee:
    raise SystemExit(1)

