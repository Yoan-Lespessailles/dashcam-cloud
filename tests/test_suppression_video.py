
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

parser.add_argument(
    "--alignement",
    action="store_true"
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

    # Vérification par le décodeur
    resultats = decodeur.verifier_video(
        TRAJET_ID,
        chemin_video,
        inclure_empreintes=args.alignement,
        avec_alignement=args.alignement
    )

    if not args.alignement:

        assert "alignement" not in resultats

        assert "empreintes_video" not in resultats

        print("Alignement désactivé : VALIDÉ")

    # Récupération des empreintes calculées
    hashs_video = resultats.pop("empreintes_video", None)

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


        # Vérification du diagnostic intégré
    if args.alignement:

        print("\n--- Diagnostic intégré du décodeur ---")

        # Vérification indépendante de la transformation
        assert hashs_video == hashs_restants

        alignement = resultats["alignement"]

        positions_supprimees_detectees = []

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

            if nom == "delete":

                positions_supprimees_detectees.extend(
                    range(i1, i2)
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

        # Vérification du diagnostic
        assert alignement["conforme"] is False

        assert alignement["contenu_identique"] is False

        assert (
            alignement["reordonnancement_possible"]
            is False
        )

        assert (
            alignement["correspondances_ordonnees"]
            == nombre_images_restantes
        )

        assert (
            alignement["correspondances_recuperees"]
            == len(divergences_attendues)
        )

        assert (
            alignement["empreintes_absentes"]
            == args.suppressions
        )

        assert alignement["empreintes_ajoutees"] == 0

        assert (
            positions_supprimees_detectees
            == positions_supprimees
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
            "Indices supprimés attendus :",
            positions_supprimees
        )

        print(
            "Indices supprimés détectés :",
            positions_supprimees_detectees
        )

        print(
            "Durée du diagnostic (ms) :",
            alignement["duree_alignement_ms"]
        )

        print(
            "\nTEST D'INTEGRATION ALIGNEMENT "
            "SUPPRESSION VALIDE"
        )


print("Vidéo temporaire supprimée.")
