import hashlib

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from dashcam.encodeur import Encodeur
from dashcam.hachage import calculer_empreinte


encodeur = Encodeur(
    supabase=None,
    conducteur_id="conducteur_test",
    vehicule_id="vehicule_test"
)


with TemporaryDirectory() as dossier:

    chemin = Path(dossier) / "empreintes.txt"

    empreintes = [
        hashlib.sha256(
            f"Image {numero}".encode()
        ).hexdigest()
        for numero in range(100)
    ]

    chemin.write_text(
        "\n".join(empreintes),
        encoding="utf-8"
    )

    # T2.1 - Intégration de la source TXT
    with patch.object(
        encodeur,
        "_traiter_source"
    ) as moteur:

        encodeur.executer_txt(
            chemin,
            cadence=30
        )

        moteur.assert_called_once()

        parametres = moteur.call_args.kwargs

        assert parametres["source"] == "txt"
        assert parametres["cadence"] == 30
        assert parametres["nombre_attendu"] == 100

        print("T2.1 - Intégration TXT : VALIDÉ")

        # T2.2 - Conservation des empreintes
        lire = parametres["lire_element"]
        traiter = parametres["calculer_hash"]

        resultat = [
            traiter(lire())
            for _ in range(100)
        ]

        assert resultat == empreintes

        print("T2.2 - Conservation des empreintes : VALIDÉ")

        # T2.3 - Fin de lecture
        assert lire() is None

        print("T2.3 - Fin de lecture : VALIDÉ")

    # T2.4 - Refus avant traitement
    chemin.write_text(
        "empreinte_invalide",
        encoding="utf-8"
    )

    with patch.object(
        encodeur,
        "_traiter_source"
    ) as moteur:

        try:

            encodeur.executer_txt(chemin)

        except ValueError:

            moteur.assert_not_called()

            print("T2.4 - Refus avant traitement : VALIDÉ")

        else:

            raise AssertionError(
                "Le fichier invalide a été accepté."
            )

    # T2.5 - Cadences invalides
    with patch.object(
        encodeur,
        "_traiter_source"
    ) as moteur:

        for cadence in [
            0,
            -1,
            float("inf"),
            float("nan")
        ]:

            try:

                encodeur.executer_txt(
                    chemin,
                    cadence=cadence
                )

            except ValueError as erreur:

                assert "cadence" in str(erreur)

            else:

                raise AssertionError(
                    "Cadence invalide acceptée."
                )

        moteur.assert_not_called()

        print("T2.5 - Cadences invalides : VALIDÉ")


# T2.6 - Compatibilité de la source vidéo
with patch(
    "dashcam.encodeur.AcquisitionVideo"
) as acquisition:

    video = acquisition.return_value

    video.fps = 30
    video.nombre_images = 2339

    with patch.object(
        encodeur,
        "_traiter_source"
    ) as moteur:

        encodeur.executer("video_test.mp4")

        moteur.assert_called_once()

        parametres = moteur.call_args.kwargs

        assert parametres["source"] == "video"

        assert parametres["cadence"] == 30

        assert parametres["nombre_attendu"] == 2339

        assert (
            parametres["calculer_hash"]
            == calculer_empreinte
        )

        video.fermer.assert_called_once()

        print("T2.6 - Compatibilité vidéo : VALIDÉ")


print("\nTEST D'INTÉGRATION TXT VALIDÉ")
print("Tests validés : 6 / 6")