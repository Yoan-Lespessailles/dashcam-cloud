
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

NOMBRE_IMAGES_ATTENDUES = 2339


# Paramètres du test
parser = argparse.ArgumentParser()

parser.add_argument(
    "--ajouts",
    type=int,
    choices=[1, 10, 100],
    required=True
)

parser.add_argument(
    "--position",
    choices=["milieu", "fin"],
    required=True
)

parser.add_argument(
    "--alignement",
    action="store_true"
)

args = parser.parse_args()


if args.position == "milieu":

    position_insertion = 1000

else:

    position_insertion = NOMBRE_IMAGES_ATTENDUES


nombre_images_finales = (
    NOMBRE_IMAGES_ATTENDUES + args.ajouts
)

positions_ajoutees = list(
    range(
        position_insertion,
        position_insertion + args.ajouts
    )
)


# Création de la vidéo modifiée
def creer_video_augmentee(chemin_sortie):

    acquisition = AcquisitionVideo(VIDEO_ORIGINALE)

    writer = None

    numero_image = 0
    images_ecrites = 0

    image_ajoutee = None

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

                # Création d'une image noire
                image_ajoutee = image.copy()
                image_ajoutee[:] = 0

            # Insertion au milieu de la vidéo
            if numero_image == position_insertion:

                for _ in range(args.ajouts):

                    writer.write(image_ajoutee)
                    images_ecrites += 1

            # Conservation de l'image originale
            writer.write(image)

            images_ecrites += 1
            numero_image += 1

        # Insertion en fin de vidéo
        if (
            args.position == "fin"
            and writer is not None
        ):

            for _ in range(args.ajouts):

                writer.write(image_ajoutee)
                images_ecrites += 1

    finally:

        acquisition.fermer()

        if writer is not None:

            writer.release()

    assert numero_image == NOMBRE_IMAGES_ATTENDUES

    assert images_ecrites == nombre_images_finales

    print("Images originales :", numero_image)
    print("Images écrites :", images_ecrites)

    return calculer_empreinte(image_ajoutee)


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


# Création de la vidéo temporaire
with TemporaryDirectory(dir=DOSSIER_VIDEO) as dossier:

    chemin_video = (
        Path(dossier) / "video_ajout.mkv"
    )

    print("\n--- Configuration du test ---")

    print("Images ajoutées :", args.ajouts)
    print("Position :", args.position)
    print("Indice d'insertion :", position_insertion)
    print("Indices ajoutés :", positions_ajoutees)

    hash_ajoute = creer_video_augmentee(
        chemin_video
    )

    # Construction de la séquence attendue
    hashs_attendus = (
        hashs_reference[:position_insertion]
        + [hash_ajoute] * args.ajouts
        + hashs_reference[position_insertion:]
    )

    # Calcul des divergences positionnelles attendues
    divergences_attendues = [
        numero
        for numero in range(NOMBRE_IMAGES_ATTENDUES)
        if hashs_attendus[numero] != hashs_reference[numero]
    ]

    positions_supplementaires_attendues = list(
        range(
            NOMBRE_IMAGES_ATTENDUES,
            nombre_images_finales
        )
    )

    print(
        "Divergences attendues après décalage :",
        len(divergences_attendues)
    )

    # Analyse par le décodeur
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
    assert resultats["verdict"] == "NON CONFORME", resultats

    assert (
        resultats["images_analysees"]
        == nombre_images_finales
    )

    assert resultats["nombre_manquantes"] == 0

    assert (
        resultats["nombre_supplementaires"]
        == args.ajouts
    )

    assert (
        resultats["positions_supplementaires"]
        == positions_supplementaires_attendues
    )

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

    print("\nDétection de l'ajout : VALIDÉE")
    print("Comportement après décalage : VALIDÉ")

    print("TEST D'AJOUT VIDEO VALIDE")


    # Analyse facultative par alignement
    if args.alignement:

        print("\n--- Analyse après alignement ---")

        assert hashs_video is not None, (
            "Le décodeur n'a pas retourné les empreintes."
        )

        print(
            "Nombre d'empreintes récupérées :",
            len(hashs_video)
        )

        print(
            "Nombre d'empreintes attendues :",
            len(hashs_attendus)
        )

        assert len(hashs_video) == len(hashs_attendus)

        # Vérification indépendante de la transformation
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

        positions_ajoutees_detectees = []
        nombre_correspondances = 0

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

            elif nom == "insert":

                positions_ajoutees_detectees.extend(
                    range(j1, j2)
                )

            else:

                raise AssertionError(
                    f"Opération inattendue : {nom}"
                )

        print("\n--- Bilan de l'alignement ---")

        print(
            "Images correspondantes :",
            nombre_correspondances
        )

        print(
            "Images ajoutées :",
            len(positions_ajoutees_detectees)
        )

        print(
            "Indices ajoutés attendus :",
            positions_ajoutees
        )

        print(
            "Indices ajoutés détectés :",
            positions_ajoutees_detectees
        )

        print(
            "Durée de l'alignement (ms) :",
            round(duree_alignement * 1000, 3)
        )

        print(
            "Verdict après alignement :",
            "CONFORME"
            if alignement["conforme"]
            else "NON CONFORME"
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
        assert alignement["conforme"] is False

        # Vérification du nombre de correspondances
        assert (
            nombre_correspondances
            == NOMBRE_IMAGES_ATTENDUES
        )

        # Vérification du nombre d'ajouts
        assert (
            len(positions_ajoutees_detectees)
            == args.ajouts
        )

        # Vérification de la localisation exacte
        assert (
            positions_ajoutees_detectees
            == positions_ajoutees
        ), "Localisation différente de celle attendue."

        print("\nTEST D'ALIGNEMENT AJOUT VALIDÉ")


print("Vidéo temporaire supprimée.")
