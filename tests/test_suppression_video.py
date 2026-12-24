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


# Paramètres du test
parser = argparse.ArgumentParser()

parser.add_argument(
    "--suppressions",
    type=int,
    choices=[1, 10, 100],
    required=True
)

parser.add_argument(
    "--position",
    choices=["milieu", "fin"],
    required=True
)

args = parser.parse_args()


if args.position == "milieu":

    debut_suppression = 1000

else:

    debut_suppression = (
        NOMBRE_IMAGES_ATTENDUES
        - args.suppressions
    )


positions_supprimees = list(
    range(
        debut_suppression,
        debut_suppression + args.suppressions
    )
)

nombre_images_restantes = (
    NOMBRE_IMAGES_ATTENDUES
    - args.suppressions
)


# Création de la vidéo modifiée
def creer_video_tronquee(chemin_sortie):

    acquisition = AcquisitionVideo(VIDEO_ORIGINALE)

    writer = None

    numero_image = 0
    images_ecrites = 0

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

            # Ignorer les images ciblées
            if numero_image not in positions_supprimees:

                writer.write(image)

                images_ecrites += 1

            numero_image += 1

    finally:

        acquisition.fermer()

        if writer is not None:

            writer.release()

    assert numero_image == NOMBRE_IMAGES_ATTENDUES

    assert images_ecrites == nombre_images_restantes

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


# Construction du résultat attendu à partir
# de la séquence de référence
trajet, empreintes = decodeur.recuperer_reference(
    TRAJET_ID
)

assert len(empreintes) == NOMBRE_IMAGES_ATTENDUES

hashs_reference = [
    empreinte["hash"]
    for empreinte in empreintes
]

hashs_restants = [
    empreinte
    for numero, empreinte in enumerate(hashs_reference)
    if numero not in positions_supprimees
]


# Divergences attendues après décalage
divergences_attendues = [
    numero
    for numero, empreinte in enumerate(hashs_restants)
    if empreinte != hashs_reference[numero]
]


# Création et analyse de la vidéo temporaire
with TemporaryDirectory(dir=DOSSIER_VIDEO) as dossier:

    chemin_video = (
        Path(dossier) / "video_suppression.mkv"
    )

    print("\n--- Configuration du test ---")

    print("Suppressions :", args.suppressions)

    print("Position :", args.position)

    print("Indices supprimés :", positions_supprimees)

    print(
        "Divergences attendues après décalage :",
        len(divergences_attendues)
    )

    creer_video_tronquee(chemin_video)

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
        == nombre_images_restantes
    )

    assert (
        resultats["nombre_manquantes"]
        == args.suppressions
    )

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
        == nombre_images_restantes
        - len(divergences_attendues)
    )

    print("\nDétection de la suppression : VALIDÉE")

    print("Comportement après décalage : VALIDÉ")

    print("TEST DE SUPPRESSION VIDEO VALIDE")


print("Vidéo temporaire supprimée.")