import os
import cv2
import argparse

from pathlib import Path
from tempfile import TemporaryDirectory

from dashcam.configuration import charger_configuration_supabase
from dashcam.authentification import connecter_utilisateur
from dashcam.decodeur import Decodeur
from dashcam.acquisition import AcquisitionVideo


# Configuration
TRAJET_ID = "d807228e-eb38-4bd4-9bc4-d6ecb14053ce"

DOSSIER_VIDEO = Path(__file__).parent / "videos_test"

VIDEO_ORIGINALE = (
    DOSSIER_VIDEO / "video_test_30fps.mp4"
)

NOMBRE_IMAGES_ATTENDUES = 2339

DEBUT_PERMUTATION = 1000


# Paramètres du test
parser = argparse.ArgumentParser()

parser.add_argument(
    "--permutations",
    type=int,
    choices=[2, 10, 100],
    required=True,
    help="Nombre d'images à permuter deux par deux"
)

args = parser.parse_args()

FIN_PERMUTATION = (
    DEBUT_PERMUTATION + args.permutations
)


# Création de la vidéo permutée
def creer_video_permutee(chemin_sortie):

    acquisition = AcquisitionVideo(VIDEO_ORIGINALE)

    writer = None

    numero_image = 0
    images_ecrites = 0

    image_en_attente = None

    try:

        while True:

            image = acquisition.lire_image()

            if image is None:
                break

            if writer is None:

                hauteur, largeur = image.shape[:2]

                writer = cv2.VideoWriter(
                    str(chemin_sortie),
                    cv2.VideoWriter_fourcc(*"FFV1"),
                    acquisition.fps,
                    (largeur, hauteur)
                )

                if not writer.isOpened():

                    raise RuntimeError(
                        "Impossible d'utiliser FFV1."
                    )

            # Images situées dans la zone de permutation
            if DEBUT_PERMUTATION <= numero_image < FIN_PERMUTATION:

                if image_en_attente is None:

                    # Conservation de la première image
                    image_en_attente = image.copy()

                else:

                    # Écriture dans l'ordre inverse
                    writer.write(image)
                    writer.write(image_en_attente)

                    images_ecrites += 2

                    image_en_attente = None

            else:

                # Conservation de l'ordre original
                writer.write(image)

                images_ecrites += 1

            numero_image += 1

        assert image_en_attente is None

    finally:

        acquisition.fermer()

        if writer is not None:

            writer.release()

    assert numero_image == NOMBRE_IMAGES_ATTENDUES

    assert images_ecrites == NOMBRE_IMAGES_ATTENDUES

    print("Images originales :", numero_image)
    print("Images écrites :", images_ecrites)


# Authentification
charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_A"],
    os.environ["SUPABASE_PASSWORD_A"]
)

print("Compte connecté :", utilisateur.email)

decodeur = Decodeur(supabase)


# Récupération des empreintes de référence
trajet, empreintes = decodeur.recuperer_reference(
    TRAJET_ID
)

assert len(empreintes) == NOMBRE_IMAGES_ATTENDUES

hashs_reference = [
    empreinte["hash"]
    for empreinte in empreintes
]


# Construction de la séquence attendue
hashs_attendus = hashs_reference.copy()

for numero in range(
    DEBUT_PERMUTATION,
    FIN_PERMUTATION,
    2
):

    hashs_attendus[numero], hashs_attendus[numero + 1] = (
        hashs_attendus[numero + 1],
        hashs_attendus[numero]
    )


# Calcul des divergences attendues
divergences_attendues = [
    numero
    for numero in range(NOMBRE_IMAGES_ATTENDUES)
    if hashs_attendus[numero] != hashs_reference[numero]
]

# Vérification que les empreintes attendues sont conservées
assert sorted(hashs_attendus) == sorted(hashs_reference)

# Le scénario doit effectivement produire une différence
assert divergences_attendues, (
    "La permutation ne modifie pas la séquence "
    "d'empreintes."
)


# Création de la vidéo temporaire
with TemporaryDirectory(dir=DOSSIER_VIDEO) as dossier:

    chemin_video = (
        Path(dossier) / "video_permutee.mkv"
    )

    print("\n--- Configuration du test ---")

    print("Images déplacées :", args.permutations)

    print(
        "Nombre de permutations :",
        args.permutations // 2
    )

    print("Premier indice :", DEBUT_PERMUTATION)

    print("Dernier indice :", FIN_PERMUTATION - 1)

    print(
        "Divergences attendues :",
        len(divergences_attendues)
    )

    creer_video_permutee(chemin_video)

    # Analyse par le décodeur
    resultats = decodeur.verifier_video(
        TRAJET_ID,
        chemin_video
    )

    print("\n--- Bilan du décodeur ---")

    for cle, valeur in resultats.items():

        print(f"{cle} : {valeur}")

    # Vérification du verdict
    assert resultats["verdict"] == "NON CONFORME", resultats

    assert (
        resultats["images_analysees"]
        == NOMBRE_IMAGES_ATTENDUES
    )

    assert resultats["nombre_manquantes"] == 0

    assert resultats["nombre_supplementaires"] == 0

    assert (
        resultats["nombre_divergences"]
        == len(divergences_attendues)
    )

    assert (
        resultats["positions_divergentes"]
        == divergences_attendues
    )

    assert (
        resultats["images_conformes"]
        == NOMBRE_IMAGES_ATTENDUES
        - len(divergences_attendues)
    )

    print("\nDétection de la permutation : VALIDÉE")

    print("Localisation des divergences : VALIDÉE")

    print("TEST DE PERMUTATION VIDEO VALIDE")


print("Vidéo temporaire supprimée.")