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

parser.add_argument(
    "--fps",
    type=int,
    choices=[15, 25, 30, 50],
    required=True,
    help="Cadence de la vidéo de référence"
)

args = parser.parse_args()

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
    / "comparaison_cadences"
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
                debut_attente = time.monotonic()
                attente = temps_cible - debut_attente
                if attente > 0:
                    time.sleep(attente)

                debut_decodage = time.monotonic()
                lecture_ok, image = video.read()
                fin_decodage = time.monotonic()
                if not lecture_ok:
                    break

                date_capture = datetime.now(timezone.utc).isoformat()
                debut_hash = time.monotonic()
                hash_image = hashlib.sha256(image).hexdigest()
                instant_hash = time.monotonic()

                empreinte = (
                    str(uuid4()), trajet_id, numero_image,
                    hash_image, date_capture
                )

                # Une écriture soumise au maximum, plus le hash courant.
                debut_attente_ecriture = time.monotonic()
                if ecriture_precedente is not None:
                    mesures.append(ecriture_precedente.result())
                fin_attente_ecriture = time.monotonic()

                ecriture_precedente = writer.submit(
                    enregistrer, bdd_ecriture, empreinte, instant_hash
                )
                fin_soumission = time.monotonic()
                profil_images.append({
                    "numero_image": numero_image,
                    "temps_cible_s": numero_image / fps,
                    "debut_decodage_s": debut_decodage - debut_simulation,
                    "attente_cadence_ms": (debut_decodage - debut_attente) * 1000,
                    "retard_debut_ms": max(0, debut_decodage - temps_cible) * 1000,
                    "decodage_ms": (fin_decodage - debut_decodage) * 1000,
                    "hachage_ms": (instant_hash - debut_hash) * 1000,
                    "attente_ecriture_precedente_ms": (fin_attente_ecriture - debut_attente_ecriture) * 1000,
                    "soumission_ms": (fin_soumission - fin_attente_ecriture) * 1000,
                    "traitement_hors_cadence_ms": (fin_soumission - debut_decodage) * 1000,
                    "retard_fin_budget_ms": max(0, fin_soumission - (temps_cible + 1/fps)) * 1000
                })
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
fichier_csv = DOSSIER_RESULTATS / "comparaison_cadences.csv"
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
        f"{nom}_{args.fps}fps_essai_{args.essai}_{trajet_id[:8]}.csv"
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
    ("video", profil_images, "soumission_ms"),
    ("video", profil_images, "attente_cadence_ms"),
    ("video", profil_images, "traitement_hors_cadence_ms"),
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
        "essai": args.essai, "trajet_id": trajet_id,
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
