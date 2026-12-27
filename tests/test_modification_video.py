
import os
import cv2
import argparse

from pathlib import Path
from tempfile import TemporaryDirectory

from dashcam.configuration import charger_configuration_supabase
from dashcam.authentification import connecter_utilisateur
from dashcam.decodeur import Decodeur
from dashcam.acquisition import AcquisitionVideo
from dashcam.hachage import calculer_empreinte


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

parser.add_argument(
    "--alignement",
    action="store_true"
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

    empreintes_modifiees = {}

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

                # Conservation du hash attendu de l'image modifiée
                if args.alignement:

                    empreintes_modifiees[numero_image] = (
                        calculer_empreinte(image)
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

    return empreintes_modifiees


# Authentification
charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_A"],
    os.environ["SUPABASE_PASSWORD_A"]
)

print("Compte connecté :", utilisateur.email)

decodeur = Decodeur(supabase)


# Récupération de la référence
trajet, empreintes = decodeur.recuperer_reference(
    TRAJET_ID
)

assert len(empreintes) == NOMBRE_IMAGES_ATTENDUES

hashs_reference = [
    empreinte["hash"]
    for empreinte in empreintes
]


# Création temporaire de la vidéo modifiée
with TemporaryDirectory(dir=DOSSIER_VIDEO) as dossier:

    chemin_video = (
        Path(dossier) / "video_modifiee.mkv"
    )

    print("\n--- Configuration du test ---")

    print("Nombre de modifications :", args.modifications)
    print("Indices modifiés :", positions_attendues)

    empreintes_modifiees = creer_video_modifiee(
        chemin_video
    )

    print(
        "Taille de la vidéo (Mio) :",
        round(
            chemin_video.stat().st_size / 1024**2,
            2
        )
    )

    # Construction de la séquence attendue
    if args.alignement:

        hashs_attendus = hashs_reference.copy()

        for numero, empreinte in empreintes_modifiees.items():

            assert empreinte != hashs_reference[numero]

            hashs_attendus[numero] = empreinte

    # Vérification par le décodeur
    resultats = decodeur.verifier_video(
        TRAJET_ID,
        chemin_video,
        inclure_empreintes=args.alignement,
        avec_alignement=args.alignement
    )

    hashs_video = resultats.pop(
        "empreintes_video",
        None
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


        # Vérification du diagnostic intégré
    if args.alignement:

        print("\n--- Diagnostic intégré du décodeur ---")

        # Vérification indépendante de la transformation
        assert hashs_video == hashs_attendus

        alignement = resultats["alignement"]

        positions_reference_remplacees = []
        positions_video_remplacees = []

        for operation in alignement["operations"]:

            nom = operation["operation"]

            i1 = operation["debut_reference"]
            i2 = operation["fin_reference"]

            j1 = operation["debut_video"]
            j2 = operation["fin_video"]

            print(
                f"{nom:8} | "
                f"Référence [{i1}:{i2}] | "
                f"Vidéo [{j1}:{j2}]"
            )

            if nom == "replace":

                positions_reference_remplacees.extend(
                    range(i1, i2)
                )

                positions_video_remplacees.extend(
                    range(j1, j2)
                )

            elif nom == "equal":

                assert (
                    hashs_reference[i1:i2]
                    == hashs_video[j1:j2]
                )

            else:

                raise AssertionError(
                    f"Opération inattendue : {nom}"
                )

        # Vérification du verdict
        conforme_attendu = args.modifications == 0

        assert (
            alignement["conforme"]
            == conforme_attendu
        )

        assert (
            alignement["contenu_identique"]
            == conforme_attendu
        )

        assert (
            alignement["reordonnancement_possible"]
            is False
        )

        # Vérification des correspondances
        assert (
            alignement["correspondances_ordonnees"]
            == NOMBRE_IMAGES_ATTENDUES
            - args.modifications
        )

        assert (
            alignement["correspondances_recuperees"]
            == 0
        )

        # Vérification des empreintes remplacées
        assert (
            alignement["empreintes_absentes"]
            == args.modifications
        )

        assert (
            alignement["empreintes_ajoutees"]
            == args.modifications
        )

        # Vérification de la localisation
        assert (
            positions_reference_remplacees
            == positions_attendues
        )

        assert (
            positions_video_remplacees
            == positions_attendues
        )

        print("\n--- Bilan du diagnostic intégré ---")

        print(
            "Correspondances positionnelles :",
            resultats["images_conformes"]
        )

        print(
            "Correspondances ordonnées :",
            alignement["correspondances_ordonnees"]
        )

        print(
            "Correspondances récupérées :",
            alignement["correspondances_recuperees"]
        )

        print(
            "Empreintes originales absentes :",
            alignement["empreintes_absentes"]
        )

        print(
            "Nouvelles empreintes :",
            alignement["empreintes_ajoutees"]
        )

        print(
            "Indices modifiés attendus :",
            positions_attendues
        )

        print(
            "Indices remplacés dans la référence :",
            positions_reference_remplacees
        )

        print(
            "Indices remplacés dans la vidéo :",
            positions_video_remplacees
        )

        print(
            "Durée du diagnostic (ms) :",
            alignement["duree_alignement_ms"]
        )

        print(
            "\nTEST D'INTEGRATION ALIGNEMENT "
            "MODIFICATION VALIDE"
        )


print("Vidéo temporaire supprimée.")