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
from math import ceil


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
def envoyer_empreintes(lot, captures, mise_en_file):

    debut = time.monotonic()

    # Temps passé dans la file d'attente
    attente_file = debut - mise_en_file

    # Transmission vers Supabase
    supabase.table("empreinte").insert(lot).execute()

    confirmation = time.monotonic()

    # Durée de la requête
    latence = confirmation - debut

    # Latence de bout en bout pour chaque empreinte
    latences_bout_en_bout = [
        confirmation - capture
        for capture in captures
    ]

    print(
        f"Lot transmis : {len(lot)} empreintes | "
        f"Requête : {latence * 1000:.2f} ms | "
        f"Attente : {attente_file * 1000:.2f} ms | "
        f"Bout en bout max : "
        f"{max(latences_bout_en_bout) * 1000:.2f} ms"
    )

    return (
        len(lot),
        latence,
        attente_file,
        latences_bout_en_bout,
        confirmation
    )


# Fonctions statistiques
def moyenne_ms(valeurs):

    if valeurs:
        return round(sum(valeurs) / len(valeurs) * 1000, 2)

    return None


def maximum_ms(valeurs):

    if valeurs:
        return round(max(valeurs) * 1000, 2)

    return None


def percentile_95_ms(valeurs):

    if not valeurs:
        return None

    valeurs_triees = sorted(valeurs)

    indice = ceil(len(valeurs_triees) * 0.95) - 1

    return round(valeurs_triees[indice] * 1000, 2)


# Ouverture de la vidéo
video = cv2.VideoCapture(str(CHEMIN_VIDEO))

if not video.isOpened():
    video.release()
    raise RuntimeError("Impossible d'ouvrir la vidéo.")

fps = video.get(cv2.CAP_PROP_FPS)

if not 0 < fps < float("inf"):
    video.release()
    raise RuntimeError("Impossible de déterminer les FPS.")

nombre_images_attendu = int(video.get(cv2.CAP_PROP_FRAME_COUNT))

print("FPS :", fps)
print("Nombre d'images attendu :", nombre_images_attendu)
print("Intervalle d'envoi :", INTERVALLE_ENVOI * 1000, "ms")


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

# Instants de capture de toutes les images
instants_capture = []

# Instants de capture des images du lot courant
instants_lot = []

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

            # Instant de capture simulée
            instant_capture = time.monotonic()

            instants_capture.append(instant_capture)
            instants_lot.append(instant_capture)

            date_capture = datetime.now(timezone.utc).isoformat()

            # Calcul direct de l'empreinte SHA-256
            hash_image = hashlib.sha256(image).hexdigest()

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

            # Transmission selon l'intervalle choisi
            if time.monotonic() - dernier_envoi >= INTERVALLE_ENVOI:

                transmissions.append(
                    transmitter.submit(
                        envoyer_empreintes,
                        lot_empreintes,
                        instants_lot,
                        time.monotonic()
                    )
                )

                # Création d'un nouveau lot
                lot_empreintes = []
                instants_lot = []

                dernier_envoi = time.monotonic()

        # Envoi des dernières empreintes
        if lot_empreintes:

            transmissions.append(
                transmitter.submit(
                    envoyer_empreintes,
                    lot_empreintes,
                    instants_lot,
                    time.monotonic()
                )
            )

        duree_lecture = time.monotonic() - debut_simulation

finally:

    video.release()


# Tous les threads ont terminé
duree_totale = time.monotonic() - debut_simulation


# Vérification des transmissions
nombre_envoye = 0
nombre_echecs = 0

latences = []
attentes_file = []
latences_bout_en_bout = []

# Chaque capture augmente le nombre d'images non confirmées
evenements = [
    (instant, 1)
    for instant in instants_capture
]


for transmission in transmissions:

    try:

        (
            nombre,
            latence,
            attente_file,
            latences_images,
            confirmation
        ) = transmission.result()

        nombre_envoye += nombre

        latences.append(latence)

        attentes_file.append(attente_file)

        latences_bout_en_bout.extend(latences_images)

        # Chaque confirmation retire les images du lot
        evenements.append((confirmation, -nombre))

    except Exception as erreur:

        nombre_echecs += 1

        print("Erreur de transmission :", erreur)


# Calcul du nombre maximal d'images non confirmées
en_attente = 0
attente_maximale = 0

for instant, variation in sorted(evenements):

    en_attente += variation

    attente_maximale = max(
        attente_maximale,
        en_attente
    )


# Calcul des indicateurs de performance
fps_effectifs = (
    round(numero_image / duree_lecture, 2)
    if duree_lecture > 0
    else None
)

latence_moyenne = moyenne_ms(latences)
latence_maximale = maximum_ms(latences)

attente_file_moyenne = moyenne_ms(attentes_file)
attente_file_maximale = maximum_ms(attentes_file)

bout_en_bout_moyenne = moyenne_ms(latences_bout_en_bout)
bout_en_bout_maximale = maximum_ms(latences_bout_en_bout)
bout_en_bout_p95 = percentile_95_ms(latences_bout_en_bout)


# Mesures des latences
print("\n--- Latences des requêtes ---")

print("Latence moyenne :", latence_moyenne, "ms")
print("Latence maximale :", latence_maximale, "ms")


# Nouveaux indicateurs
print("\n--- Mesures complémentaires ---")

print(
    "Attente moyenne en file :",
    attente_file_moyenne,
    "ms"
)

print(
    "Attente maximale en file :",
    attente_file_maximale,
    "ms"
)

print(
    "Latence moyenne de bout en bout :",
    bout_en_bout_moyenne,
    "ms"
)

print(
    "Latence maximale de bout en bout :",
    bout_en_bout_maximale,
    "ms"
)

print(
    "95e percentile de bout en bout :",
    bout_en_bout_p95,
    "ms"
)

print(
    "Nombre maximal d'images non confirmées :",
    attente_maximale
)


# Vérification du nombre d'empreintes dans Supabase
resultat = (
    supabase.table("empreinte")
    .select("id", count="exact")
    .eq("trajet_id", trajet_id)
    .limit(1)
    .execute()
)

empreintes_en_base = resultat.count


# Bilan de la simulation
print("\n--- Bilan de la simulation ---")

print("Trajet :", trajet_id)
print("FPS de la vidéo :", fps)
print("FPS effectifs :", fps_effectifs)
print("Intervalle d'envoi :", INTERVALLE_ENVOI * 1000, "ms")
print("Images décodées :", numero_image)
print("Empreintes confirmées :", nombre_envoye)
print("Empreintes présentes en base :", empreintes_en_base)
print("Nombre de lots :", len(transmissions))
print("Lots en erreur :", nombre_echecs)
print("Durée de lecture :", round(duree_lecture, 2), "secondes")
print("Durée totale :", round(duree_totale, 2), "secondes")


# Validation de la simulation
if (
    numero_image == nombre_images_attendu
    and numero_image == nombre_envoye
    and numero_image == empreintes_en_base
    and numero_image > 0
    and nombre_echecs == 0
):
    print("SIMULATION VALIDÉE")

else:
    print("SIMULATION INCOMPLÈTE")


# Enregistrement des résultats
chemin_resultats = Path(__file__).parent / "resultats"

chemin_resultats.mkdir(parents=True, exist_ok=True)

fichier_csv = chemin_resultats / "comparaison_intervalles.csv"


donnees = {
    "date_test": datetime.now(timezone.utc).isoformat(),
    "trajet_id": trajet_id,
    "fps": fps,
    "fps_effectifs": fps_effectifs,
    "intervalle_ms": INTERVALLE_ENVOI * 1000,
    "images_decodees": numero_image,
    "empreintes_confirmees": nombre_envoye,
    "empreintes_en_base": empreintes_en_base,
    "nombre_lots": len(transmissions),
    "latence_moyenne_ms": latence_moyenne,
    "latence_maximale_ms": latence_maximale,
    "attente_file_moyenne_ms": attente_file_moyenne,
    "attente_file_maximale_ms": attente_file_maximale,
    "bout_en_bout_moyenne_ms": bout_en_bout_moyenne,
    "bout_en_bout_maximale_ms": bout_en_bout_maximale,
    "bout_en_bout_p95_ms": bout_en_bout_p95,
    "images_non_confirmees_max": attente_maximale,
    "duree_lecture_s": round(duree_lecture, 2),
    "duree_totale_s": round(duree_totale, 2),
    "nombre_erreurs": nombre_echecs
}


ecrire_entete = (
    not fichier_csv.exists()
    or fichier_csv.stat().st_size == 0
)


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