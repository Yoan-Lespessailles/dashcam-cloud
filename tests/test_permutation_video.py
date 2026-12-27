import os
import cv2
import argparse

from collections import Counter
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

parser.add_argument(
    "--alignement",
    action="store_true"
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

            # Permutation des images deux par deux
            if (
                DEBUT_PERMUTATION
                <= numero_image
                < FIN_PERMUTATION
            ):

                if image_en_attente is None:

                    image_en_attente = image.copy()

                else:

                    writer.write(image)

                    writer.write(image_en_attente)

                    images_ecrites += 2

                    image_en_attente = None

            else:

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


# Construction indépendante de la séquence attendue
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

assert Counter(hashs_attendus) == Counter(hashs_reference)

assert divergences_attendues, (
    "La permutation ne modifie pas la séquence."
)


# Création et analyse de la vidéo temporaire
with TemporaryDirectory(dir=DOSSIER_VIDEO) as dossier:

    chemin_video = (
        Path(dossier) / "video_permutee.mkv"
    )

    print("\n--- Configuration du test ---")

    print("Images déplacées :", args.permutations)

    print("Nombre d'échanges :", args.permutations // 2)

    print("Premier indice :", DEBUT_PERMUTATION)

    print("Dernier indice :", FIN_PERMUTATION - 1)

    print(
        "Divergences attendues :",
        len(divergences_attendues)
    )

    creer_video_permutee(chemin_video)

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


        # Vérification du diagnostic intégré
    if args.alignement:

        print("\n--- Diagnostic intégré du décodeur ---")

        # Vérification indépendante de la transformation
        assert hashs_video == hashs_attendus

        assert (
            Counter(hashs_video)
            == Counter(hashs_reference)
        )

        alignement = resultats["alignement"]

        nombre_correspondances = 0

        reference_alignee = 0
        video_alignee = 0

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

            # Vérification de la continuité
            assert i1 == reference_alignee
            assert j1 == video_alignee

            reference_alignee = i2
            video_alignee = j2

            if nom == "equal":

                assert (
                    hashs_reference[i1:i2]
                    == hashs_video[j1:j2]
                )

                nombre_correspondances += i2 - i1

        # Vérification de la couverture
        assert reference_alignee == len(hashs_reference)

        assert video_alignee == len(hashs_video)

        # Vérification du diagnostic
        assert alignement["conforme"] is False

        assert alignement["contenu_identique"] is True

        assert (
            alignement["reordonnancement_possible"]
            is True
        )

        assert alignement["empreintes_absentes"] == 0

        assert alignement["empreintes_ajoutees"] == 0

        # Vérification des correspondances
        assert (
            alignement["correspondances_ordonnees"]
            == nombre_correspondances
        )

        assert (
            alignement["correspondances_recuperees"]
            == nombre_correspondances
            - resultats["images_conformes"]
        )

        # Non-régression sur le scénario de 10 images
        if args.permutations == 10:

            assert nombre_correspondances == 2334

            assert (
                alignement["correspondances_recuperees"]
                == 5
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
            "Empreintes absentes :",
            alignement["empreintes_absentes"]
        )

        print(
            "Empreintes ajoutées :",
            alignement["empreintes_ajoutees"]
        )

        print(
            "Contenu identique :",
            alignement["contenu_identique"]
        )

        print(
            "Réordonnancement possible :",
            alignement["reordonnancement_possible"]
        )

        print(
            "Conformité après alignement :",
            alignement["conforme"]
        )

        print(
            "Positions divergentes :",
            resultats["positions_divergentes"]
        )

        print(
            "Durée du diagnostic (ms) :",
            alignement["duree_alignement_ms"]
        )

        print(
            "\nTEST D'INTEGRATION ALIGNEMENT "
            "PERMUTATION VALIDE"
        )


print("Vidéo temporaire supprimée.")