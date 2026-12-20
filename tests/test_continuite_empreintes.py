import os
import cv2
import hashlib
import re

from pathlib import Path
from collections import Counter
from dotenv import load_dotenv
from supabase import create_client


# Configuration
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

CHEMIN_VIDEO = Path(__file__).parent / "videos_test" / "video_test.mp4"

DOSSIER_RESULTATS = (
    Path(__file__).parent / "resultats" / "resilience"
)

TAILLE_PAGE = 500


# Connexion à Supabase
supabase = create_client(
    os.environ["SUPABASE_URL"],
    os.environ["SUPABASE_KEY"]
)

auth = supabase.auth.sign_in_with_password({
    "email": os.environ["SUPABASE_EMAIL_C1"],
    "password": os.environ["SUPABASE_PASSWORD_C1"]
})

print("Compte connecté :", auth.user.email)


# Calcul des empreintes de référence
print("\n--- Calcul des empreintes de référence ---")

video = cv2.VideoCapture(str(CHEMIN_VIDEO))

if not video.isOpened():
    raise RuntimeError("Impossible d'ouvrir la vidéo.")

empreintes_reference = {}
numero_image = 0

try:
    while True:
        lecture_ok, image = video.read()

        if not lecture_ok:
            break

        empreintes_reference[numero_image] = (
            hashlib.sha256(image).hexdigest()
        )

        numero_image += 1

finally:
    video.release()

if not empreintes_reference:
    raise RuntimeError("Aucune image décodée.")

nombre_attendu = len(empreintes_reference)

print("Empreintes de référence :", nombre_attendu)


# Récupération des empreintes d'un trajet
def recuperer_empreintes(trajet_id):

    empreintes = []
    debut = 0

    while True:

        resultat = (
            supabase.table("empreinte")
            .select("numero_image, hash")
            .eq("trajet_id", trajet_id)
            .order("numero_image")
            .order("id")
            .range(debut, debut + TAILLE_PAGE - 1)
            .execute()
        )

        lignes = resultat.data

        if not lignes:
            break

        empreintes.extend(lignes)

        debut += len(lignes)

    return empreintes


# Vérification d'un trajet
def verifier_trajet(trajet_id):

    empreintes = recuperer_empreintes(trajet_id)

    numeros = [
        ligne["numero_image"]
        for ligne in empreintes
    ]

    occurrences = Counter(numeros)

    numeros_attendus = set(empreintes_reference)
    numeros_recus = set(numeros)

    manquants = sorted(
        numeros_attendus - numeros_recus
    )

    inattendus = sorted(
        numeros_recus - numeros_attendus
    )

    doublons = sorted([
        numero
        for numero, nombre in occurrences.items()
        if nombre > 1
    ])

    differences = []

    for ligne in empreintes:

        numero = ligne["numero_image"]

        if numero in empreintes_reference:

            if ligne["hash"] != empreintes_reference[numero]:
                differences.append(numero)

    ordre_consultation = numeros == sorted(numeros)

    print("Trajet :", trajet_id)
    print("Empreintes attendues :", nombre_attendu)
    print("Empreintes récupérées :", len(empreintes))

    print(
        "Premier numéro :",
        numeros[0] if numeros else None
    )

    print(
        "Dernier numéro :",
        numeros[-1] if numeros else None
    )

    print("Numéros manquants :", len(manquants))
    print("Numéros inattendus :", len(inattendus))
    print("Numéros en double :", len(doublons))
    print("Hashs non conformes :", len(differences))
    print("Ordre de consultation correct :", ordre_consultation)

    valide = (
        len(empreintes) == nombre_attendu
        and not manquants
        and not inattendus
        and not doublons
        and not differences
        and ordre_consultation
    )

    if valide:
        print("TEST DE CONTINUITÉ VALIDÉ")
    else:
        print("TEST DE CONTINUITÉ NON VALIDÉ")

        print("Manquants :", manquants[:20])
        print("Inattendus :", inattendus[:20])
        print("Doublons :", doublons[:20])
        print("Hashs différents :", differences[:20])

    return valide


# Vérification des neuf essais de coupure
nombre_tests = 0
nombre_valides = 0

for duree in [5, 30, 60]:

    for essai in range(1, 4):

        fichier = (
            DOSSIER_RESULTATS
            / f"coupure_{duree}s_essai_{essai}.txt"
        )

        nombre_tests += 1

        print(
            f"\n--- Coupure {duree} s - Essai {essai} ---"
        )

        try:
            contenu = fichier.read_text(encoding="utf-8")

            correspondance = re.search(
                r"^Trajet\s*:\s*([0-9a-fA-F-]{36})\s*$",
                contenu,
                re.MULTILINE
            )

            if not correspondance:
                raise ValueError("Identifiant du trajet introuvable.")

            trajet_id = correspondance.group(1)

            if verifier_trajet(trajet_id):
                nombre_valides += 1

        except Exception as erreur:
            print("ERREUR :", erreur)


# Bilan général
print("\n--- Bilan général ---")

print("Tests effectués :", nombre_tests)
print("Tests validés :", nombre_valides)
print("Tests non validés :", nombre_tests - nombre_valides)

if nombre_tests == nombre_valides:
    print("VALIDATION GLOBALE RÉUSSIE")
else:
    print("VALIDATION GLOBALE INCOMPLÈTE")
    raise SystemExit(1)