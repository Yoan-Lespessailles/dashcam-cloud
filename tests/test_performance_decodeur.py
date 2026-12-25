import os
import csv

from pathlib import Path
from statistics import mean, stdev
from datetime import datetime, timezone

from dashcam.configuration import charger_configuration_supabase
from dashcam.authentification import connecter_utilisateur
from dashcam.decodeur import Decodeur


# Configuration
TRAJET_ID = "d807228e-eb38-4bd4-9bc4-d6ecb14053ce"

VIDEO = (
    Path(__file__).parent
    / "videos_test"
    / "video_test_30fps.mp4"
)

NOMBRE_IMAGES_ATTENDUES = 2339

NOMBRE_ESSAIS = 3

DOSSIER_RESULTATS = (
    Path(__file__).parent
    / "resultats"
    / "decodeur"
    / "performance"
)

DOSSIER_RESULTATS.mkdir(
    parents=True,
    exist_ok=True
)


# Authentification
charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_A"],
    os.environ["SUPABASE_PASSWORD_A"]
)

print("Compte connecté :", utilisateur.email)

decodeur = Decodeur(supabase)


# Répétition des vérifications
mesures = []

for essai in range(1, NOMBRE_ESSAIS + 1):

    print(f"\n--- Essai {essai}/{NOMBRE_ESSAIS} ---")

    resultats = decodeur.verifier_video(
        TRAJET_ID,
        VIDEO,
        inclure_empreintes=False,
        avec_alignement=True
    )

    # Vérification des résultats fonctionnels
    assert resultats["verdict"] == "CONFORME", resultats

    assert (
        resultats["images_analysees"]
        == NOMBRE_IMAGES_ATTENDUES
    )

    assert (
        resultats["images_conformes"]
        == NOMBRE_IMAGES_ATTENDUES
    )

    assert resultats["nombre_divergences"] == 0

    assert resultats["nombre_manquantes"] == 0

    assert resultats["nombre_supplementaires"] == 0

    alignement = resultats["alignement"]

    assert alignement["conforme"] is True

    assert (
        alignement["correspondances_ordonnees"]
        == NOMBRE_IMAGES_ATTENDUES
    )

    # Enregistrement des mesures
    mesure = {
        "essai": essai,
        "date_test": datetime.now(timezone.utc).isoformat(),
        "trajet_id": TRAJET_ID,
        "images_analysees": resultats["images_analysees"],
        "verdict": resultats["verdict"],
        "duree_recuperation_s": resultats["duree_recuperation_s"],
        "duree_analyse_s": resultats["duree_analyse_s"],
        "duree_alignement_ms": alignement["duree_alignement_ms"],
        "duree_totale_s": resultats["duree_totale_s"],
        "fps_effectifs": resultats["fps_effectifs"]
    }

    mesures.append(mesure)

    for cle, valeur in mesure.items():

        print(f"{cle} : {valeur}")

    print("ESSAI VALIDÉ")


# Analyse statistique
print("\n--- Bilan statistique ---")

indicateurs = [
    "duree_recuperation_s",
    "duree_analyse_s",
    "duree_alignement_ms",
    "duree_totale_s",
    "fps_effectifs"
]

statistiques = []

for indicateur in indicateurs:

    valeurs = [
        mesure[indicateur]
        for mesure in mesures
    ]

    moyenne = mean(valeurs)

    ecart_type = stdev(valeurs)

    coefficient_variation = (
        ecart_type / moyenne * 100
        if moyenne > 0 else None
    )

    statistique = {
        "indicateur": indicateur,
        "minimum": round(min(valeurs), 3),
        "maximum": round(max(valeurs), 3),
        "moyenne": round(moyenne, 3),
        "ecart_type": round(ecart_type, 3),
        "coefficient_variation_pct": (
            round(coefficient_variation, 2)
            if coefficient_variation is not None
            else None
        )
    }

    statistiques.append(statistique)

    print(f"\n{indicateur}")

    for cle, valeur in statistique.items():

        if cle != "indicateur":

            print(f"{cle} : {valeur}")


# Enregistrement dans des fichiers CSV
def enregistrer_csv(chemin, donnees):

    with open(
        chemin,
        "x",
        newline="",
        encoding="utf-8"
    ) as fichier:

        writer = csv.DictWriter(
            fichier,
            fieldnames=donnees[0].keys(),
            delimiter=";"
        )

        writer.writeheader()

        writer.writerows(donnees)


horodatage = datetime.now(timezone.utc).strftime(
    "%Y%m%d_%H%M%S_%f"
)

FICHIER_MESURES = (
    DOSSIER_RESULTATS
    / f"mesures_{horodatage}.csv"
)

FICHIER_STATISTIQUES = (
    DOSSIER_RESULTATS
    / f"statistiques_{horodatage}.csv"
)

enregistrer_csv(
    FICHIER_MESURES,
    mesures
)

enregistrer_csv(
    FICHIER_STATISTIQUES,
    statistiques
)


# Conclusion
print("\n--- Bilan de l'expérimentation ---")

print("Essais validés :", len(mesures))

print("Verdicts identiques : OUI")

print("Mesures enregistrées :", FICHIER_MESURES)

print("Statistiques enregistrées :", FICHIER_STATISTIQUES)

print("TEST DE REPETABILITE DU DECODEUR VALIDE")