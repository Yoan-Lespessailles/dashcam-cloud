import re

from pathlib import Path


FORMAT_SHA256 = re.compile(r"[0-9a-fA-F]{64}")


def lire_empreintes_flux(fichier):

    empreintes = []

    for numero_ligne, ligne in enumerate(
        fichier,
        start=1
    ):

        empreinte = ligne.rstrip("\n")

        if not FORMAT_SHA256.fullmatch(empreinte):

            raise ValueError(
                f"Empreinte SHA-256 invalide "
                f"à la ligne {numero_ligne}."
            )

        empreintes.append(
            empreinte.lower()
        )

    if not empreintes:

        raise ValueError(
            "Le fichier ne contient aucune empreinte."
        )

    return empreintes


def lire_empreintes(chemin_fichier):

    chemin = Path(chemin_fichier)

    if chemin.suffix.lower() != ".txt":

        raise ValueError(
            "Le fichier doit être au format TXT."
        )

    with chemin.open("r", encoding="utf-8") as fichier:

        return lire_empreintes_flux(fichier)