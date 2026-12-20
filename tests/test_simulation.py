import os
import cv2
import time
import hashlib
import argparse
import csv

from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from dotenv import load_dotenv
from supabase import create_client


# Configuration
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

CHEMIN_VIDEO = Path(__file__).parent / "videos_test" / "video_test.mp4"

VEHICULE_ID = "e2d74c7f-5948-470f-b3c3-1a09cf12933c"

parser = argparse.ArgumentParser()

parser.add_argument(
    "--intervalle",
    type=float,
    default=0.2,
    help="Intervalle d'envoi en secondes"
)

args = parser.parse_args()

INTERVALLE_ENVOI = args.intervalle

if not 0 < INTERVALLE_ENVOI < float("inf"):
    parser.error("L'intervalle doit être positif et fini.")


# Connexion à Supabase
supabase = create_client(
    os.environ["SUPABASE_URL"],
    os.environ["SUPABASE_KEY"]
)

auth = supabase.auth.sign_in_with_password({
    "email": os.environ["SUPABASE_EMAIL_C1"],
    "password": os.environ["SUPABASE_PASSWORD_C1"]
})

conducteur_id = auth.user.id

print("Compte connecté :", auth.user.email)


# Fonction d'envoi d'un lot d'empreintes
def envoyer_empreintes(lot):

    debut = time.monotonic()

    supabase.table("empreinte").insert(lot).execute()

    latence = time.monotonic() - debut

    print(
        f"Lot transmis : {len(lot)} empreintes "
        f"en {latence * 1000:.2f} ms"
    )

    return len(lot), latence

# Ouverture de la vidéo
video = cv2.VideoCapture(str(CHEMIN_VIDEO))

if not video.isOpened():
    video.release()
    raise RuntimeError("Impossible d'ouvrir la vidéo.")

fps = video.get(cv2.CAP_PROP_FPS)

if fps <= 0:
    video.release()
    raise RuntimeError("Impossible de déterminer les FPS.")

nombre_images_attendu = int(video.get(cv2.CAP_PROP_FRAME_COUNT))

print("FPS :", fps)
print("Nombre d'images attendu :", nombre_images_attendu)


# Création du trajet
trajet_id = str(uuid4())

trajet = {
    "id": trajet_id,
    "conducteur_id": conducteur_id,
    "vehicule_id": VEHICULE_ID,
    "date_debut": datetime.now(timezone.utc).isoformat()
}

supabase.table("trajet").insert(trajet).execute()

print("Trajet créé :", trajet_id)


# Initialisation de la simulation
numero_image = 0
lot_empreintes = []
transmissions = []

debut_simulation = time.monotonic()
dernier_envoi = debut_simulation


try:
    # Thread dédié à la transmission
    with ThreadPoolExecutor(max_workers=1) as transmitter:

        while True:

            # Respect de la cadence de la vidéo
            temps_cible = debut_simulation + numero_image / fps
            attente = temps_cible - time.monotonic()

            if attente > 0:
                time.sleep(attente)

            # Lecture d'une frame
            lecture_ok, image = video.read()

            if not lecture_ok:
                break

            date_capture = datetime.now(timezone.utc).isoformat()

            # Calcul de l'empreinte SHA-256
            hash_image = hashlib.sha256(image.tobytes()).hexdigest()

            empreinte = {
                "id": str(uuid4()),
                "trajet_id": trajet_id,
                "numero_image": numero_image,
                "hash": hash_image,
                "date_capture": date_capture
            }

            # Ajout de l'empreinte au lot
            lot_empreintes.append(empreinte)

            numero_image += 1

            # Transmission toutes les 200 ms environ
            if time.monotonic() - dernier_envoi >= INTERVALLE_ENVOI:

                transmissions.append(
                    transmitter.submit(
                        envoyer_empreintes,
                        lot_empreintes
                    )
                )

                lot_empreintes = []
                dernier_envoi = time.monotonic()

        # Envoi des dernières empreintes
        if lot_empreintes:
            transmissions.append(
                transmitter.submit(
                    envoyer_empreintes,
                    lot_empreintes
                )
            )

        duree_lecture = time.monotonic() - debut_simulation

finally:
    video.release()

duree_totale = time.monotonic() - debut_simulation

# Vérification des transmissions
nombre_envoye = 0
nombre_echecs = 0
latences = []

for transmission in transmissions:
    try:
        nombre, latence = transmission.result()

        nombre_envoye += nombre
        latences.append(latence)

    except Exception as erreur:
        nombre_echecs += 1
        print("Erreur de transmission :", erreur)

if latences:
    latence_moyenne = sum(latences) / len(latences)
    latence_maximale = max(latences)

    print("Latence moyenne :", round(latence_moyenne * 1000, 2), "ms")
    print("Latence maximale :", round(latence_maximale * 1000, 2), "ms")

# Résultats
print("\n--- Bilan de la simulation ---")

print("Trajet :", trajet_id)
print("FPS :", fps)
print("Images décodées :", numero_image)
print("Empreintes confirmées :", nombre_envoye)
print("Nombre de lots :", len(transmissions))
print("Lots en erreur :", nombre_echecs)
print("Durée de lecture :", round(duree_lecture, 2), "secondes")
print("Durée totale :", round(time.monotonic() - debut_simulation, 2), "secondes")

if (
    numero_image == nombre_images_attendu
    and numero_image == nombre_envoye
    and numero_image > 0
    and nombre_echecs == 0
):
    print("SIMULATION VALIDÉE")
else:
    print("SIMULATION INCOMPLÈTE")

resultat = (
    supabase.table("empreinte")
    .select("id", count="exact")
    .eq("trajet_id", trajet_id)
    .limit(1)
    .execute()
)

print("Empreintes présentes en base :", resultat.count)

# Enregistrement des résultats
chemin_resultats = Path(__file__).parent / "resultats"
chemin_resultats.mkdir(parents=True, exist_ok=True)

fichier_csv = chemin_resultats / "comparaison_simulation.csv"

donnees = {
    "date_test": datetime.now(timezone.utc).isoformat(),
    "trajet_id": trajet_id,
    "fps": fps,
    "intervalle_ms": INTERVALLE_ENVOI * 1000,
    "images_decodees": numero_image,
    "empreintes_confirmees": nombre_envoye,
    "empreintes_en_base": resultat.count,
    "nombre_lots": len(transmissions),
    "latence_moyenne_ms": round(sum(latences) / len(latences) * 1000, 2) if latences else None,
    "latence_maximale_ms": round(max(latences) * 1000, 2) if latences else None,
    "duree_lecture_s": round(duree_lecture, 2),
    "duree_totale_s": round(duree_totale, 2),
    "nombre_erreurs": nombre_echecs
}

ecrire_entete = not fichier_csv.exists() or fichier_csv.stat().st_size == 0

with open(fichier_csv, "a", newline="", encoding="utf-8") as fichier:

    writer = csv.DictWriter(
        fichier,
        fieldnames=donnees.keys(),
        delimiter=";"
    )

    if ecrire_entete:
        writer.writeheader()

    writer.writerow(donnees)

print("Résultats enregistrés dans :", fichier_csv)