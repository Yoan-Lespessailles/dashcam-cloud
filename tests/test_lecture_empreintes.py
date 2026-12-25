import hashlib

from pathlib import Path
from tempfile import TemporaryDirectory

from dashcam.lecture_empreintes import lire_empreintes


def verifier_refus(chemin, contenu, nom_test):

    chemin.write_text(
        contenu,
        encoding="utf-8"
    )

    try:

        lire_empreintes(chemin)

    except ValueError as erreur:

        print(nom_test, ": VALIDÉ")
        print("Motif :", erreur)

    else:

        raise AssertionError(
            f"{nom_test} : ÉCHEC"
        )


with TemporaryDirectory() as dossier:

    chemin = Path(dossier) / "empreintes.txt"

    empreintes = [
        hashlib.sha256(
            f"Image {numero}".encode()
        ).hexdigest()
        for numero in range(10)
    ]

    # T1.1 - Fichier valide
    chemin.write_text(
        "\n".join(empreintes) + "\n",
        encoding="utf-8"
    )

    resultat = lire_empreintes(chemin)

    assert resultat == empreintes

    print("Empreintes attendues :", len(empreintes))
    print("Empreintes lues :", len(resultat))
    print("T1.1 - Lecture et ordre : VALIDÉ")

    # T1.2 - Empreintes en majuscules
    chemin.write_text(
        empreintes[0].upper() + "\n",
        encoding="utf-8"
    )

    assert lire_empreintes(chemin) == [
        empreintes[0]
    ]

    print("T1.2 - Normalisation : VALIDÉ")

    # T1.3 - Empreintes identiques
    chemin.write_text(
        "\n".join([empreintes[0]] * 3),
        encoding="utf-8"
    )

    assert lire_empreintes(chemin) == [
        empreintes[0]
    ] * 3

    print("T1.3 - Empreintes identiques : VALIDÉ")

    # T1.4 - Longueur incorrecte
    verifier_refus(
        chemin,
        empreintes[0][:-1],
        "T1.4 - Longueur incorrecte"
    )

    # T1.5 - Caractères invalides
    verifier_refus(
        chemin,
        "z" * 64,
        "T1.5 - Caractères invalides"
    )

    # T1.6 - Ligne vide
    verifier_refus(
        chemin,
        empreintes[0] + "\n\n" + empreintes[1],
        "T1.6 - Ligne vide"
    )

    # T1.7 - Fichier vide
    verifier_refus(
        chemin,
        "",
        "T1.7 - Fichier vide"
    )


print("\nTEST DE LECTURE TXT VALIDÉ")
print("Tests validés : 7 / 7")