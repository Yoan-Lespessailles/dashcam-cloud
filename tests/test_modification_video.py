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

PREMIERE_IMAGE_MODIFIEE = 1000
NOMBRE_IMAGES_ATTENDUES = 2339


# Paramètres du test
parser = argparse.ArgumentParser()

parser.add_argument(
    "--modifications",
    type=int,
    choices=[0, 1, 10, 100],
    required=True
)

args = parser.parse_args()

positions_attendues = list(
    range(
        PREMIERE_IMAGE_MODIFIEE,
        PREMIERE_IMAGE_MODIFIEE + args.modifications
    )
)


# Création de la vidéo de test
def creer_video_modifiee(chemin_sortie):

    acquisition = AcquisitionVideo(VIDEO_ORIGINALE)

    writer = None

    numero_image = 0

    try:

        while True:

            image = acquisition.lire_image()

            if image is None:
                break

            # Initialisation de l'encodage sans perte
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
                        "Impossible d'utiliser le codec FFV1."
                    )

            # Altération volontaire d'une zone de l'image
            if numero_image in positions_attendues:

                image[50:150, 50:250] = (
                    255 - image[50:150, 50:250]
                )

            writer.write(image)

            numero_image += 1

    finally:

        acquisition.fermer()

        if writer is not None:

            writer.release()

    assert numero_image == NOMBRE_IMAGES_ATTENDUES

    print("Vidéo de test créée.")
    print("Images écrites :", numero_image)


# Authentification
charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_A"],
    os.environ["SUPABASE_PASSWORD_A"]
)

print("Compte connecté :", utilisateur.email)

decodeur = Decodeur(supabase)


# Création temporaire de la vidéo modifiée
with TemporaryDirectory(dir=DOSSIER_VIDEO) as dossier:

    chemin_video = (
        Path(dossier) / "video_modifiee.mkv"
    )

    print("Nombre de modifications :", args.modifications)

    creer_video_modifiee(chemin_video)

    print(
        "Taille de la vidéo (Mio) :",
        round(
            chemin_video.stat().st_size / 1024**2,
            2
        )
    )

    # Vérification par le décodeur
    resultats = decodeur.verifier_video(
        TRAJET_ID,
        chemin_video
    )

    print("\n--- Bilan du décodeur ---")

    for cle, valeur in resultats.items():

        print(f"{cle} : {valeur}")

    # Vérification du verdict
    verdict_attendu = (
        "CONFORME"
        if args.modifications == 0
        else "NON CONFORME"
    )

    assert resultats["verdict"] == verdict_attendu, resultats

    assert (
        resultats["images_analysees"]
        == NOMBRE_IMAGES_ATTENDUES
    )

    assert (
        resultats["images_conformes"]
        == NOMBRE_IMAGES_ATTENDUES - args.modifications
    )

    assert (
        resultats["nombre_divergences"]
        == args.modifications
    )

    # Vérification de la localisation exacte
    assert (
        resultats["positions_divergentes"]
        == positions_attendues
    )

    assert resultats["nombre_manquantes"] == 0

    assert resultats["nombre_supplementaires"] == 0

    print("\nLocalisation des divergences : VALIDÉE")

    print("TEST DE MODIFICATION VIDEO VALIDE")


print("Vidéo temporaire supprimée.")