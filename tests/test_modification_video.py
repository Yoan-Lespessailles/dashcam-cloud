
import os
import cv2
import argparse
import time

from pathlib import Path
from tempfile import TemporaryDirectory

from dashcam.configuration import charger_configuration_supabase
from dashcam.authentification import connecter_utilisateur
from dashcam.decodeur import Decodeur
from dashcam.acquisition import AcquisitionVideo
from dashcam.hachage import calculer_empreinte
from dashcam.alignement import analyser_alignement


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
        inclure_empreintes=args.alignement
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


    # Analyse facultative par alignement
    if args.alignement:

        print("\n--- Analyse après alignement ---")

        assert hashs_video is not None

        print(
            "Nombre d'empreintes récupérées :",
            len(hashs_video)
        )

        print(
            "Nombre d'empreintes attendues :",
            len(hashs_attendus)
        )

        assert len(hashs_video) == len(hashs_attendus)

        # Vérification de la transformation attendue
        differences = [
            numero
            for numero, (obtenu, attendu) in enumerate(
                zip(hashs_video, hashs_attendus)
            )
            if obtenu != attendu
        ]

        print(
            "Différences avec la séquence attendue :",
            len(differences)
        )

        assert not differences

        print("Séquence d'empreintes : VALIDÉE")

        # Mesure du temps d'alignement
        debut = time.perf_counter()

        alignement = analyser_alignement(
            hashs_reference,
            hashs_video
        )

        duree_alignement = time.perf_counter() - debut

        nombre_correspondances = 0

        positions_reference_remplacees = []
        positions_video_remplacees = []

        print("\n--- Opérations d'alignement ---")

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

            if nom == "equal":

                nombre_correspondances += i2 - i1

            elif nom == "replace":

                positions_reference_remplacees.extend(
                    range(i1, i2)
                )

                positions_video_remplacees.extend(
                    range(j1, j2)
                )

            else:

                raise AssertionError(
                    f"Opération inattendue : {nom}"
                )

        verdict_alignement = (
            "CONFORME"
            if alignement["conforme"]
            else "NON CONFORME"
        )

        print("\n--- Bilan de l'alignement ---")

        print(
            "Images correspondantes :",
            nombre_correspondances
        )

        print(
            "Images remplacées :",
            len(positions_reference_remplacees)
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
            "Durée de l'alignement (ms) :",
            round(duree_alignement * 1000, 3)
        )

        print(
            "Verdict après alignement :",
            verdict_alignement
        )

        print(
            "Réordonnancement possible :",
            alignement["reordonnancement_possible"]
        )

        print(
            "Images conformes avant alignement :",
            resultats["images_conformes"]
        )

        print(
            "Images correspondantes après alignement :",
            nombre_correspondances
        )

        print(
            "Correspondances récupérées :",
            nombre_correspondances
            - resultats["images_conformes"]
        )

        # Vérification du verdict
        assert verdict_alignement == verdict_attendu

        # Vérification du nombre de correspondances
        assert (
            nombre_correspondances
            == NOMBRE_IMAGES_ATTENDUES
            - args.modifications
        )

        # Vérification des positions remplacées
        assert (
            positions_reference_remplacees
            == positions_attendues
        )

        assert (
            positions_video_remplacees
            == positions_attendues
        )

        assert not alignement["reordonnancement_possible"]

        print("\nTEST D'ALIGNEMENT MODIFICATION VALIDÉ")


print("Vidéo temporaire supprimée.")