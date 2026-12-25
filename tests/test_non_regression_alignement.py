import os

from pathlib import Path
from unittest.mock import patch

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


# Authentification
charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_A"],
    os.environ["SUPABASE_PASSWORD_A"]
)

print("Compte connecté :", utilisateur.email)

decodeur = Decodeur(supabase)


# Test 1 : alignement activé
print("\n--- Vérification avec alignement ---")

resultat_avec = decodeur.verifier_video(
    TRAJET_ID,
    VIDEO,
    inclure_empreintes=False,
    avec_alignement=True
)

assert resultat_avec["verdict"] == "CONFORME"
assert "alignement" in resultat_avec
assert "empreintes_video" not in resultat_avec

assert resultat_avec["alignement"]["conforme"] is True

print("Verdict :", resultat_avec["verdict"])
print("Diagnostic disponible : OUI")
print("TEST AVEC ALIGNEMENT VALIDÉ")


# Test 2 : alignement désactivé
print("\n--- Vérification sans alignement ---")

with patch(
    "dashcam.decodeur.analyser_alignement",
    side_effect=AssertionError(
        "L'alignement ne doit pas être exécuté."
    )
) as algorithme:

    resultat_sans = decodeur.verifier_video(
        TRAJET_ID,
        VIDEO,
        inclure_empreintes=False,
        avec_alignement=False
    )

    algorithme.assert_not_called()


assert resultat_sans["verdict"] == "CONFORME"

assert "alignement" not in resultat_sans

assert "empreintes_video" not in resultat_sans

print("Verdict :", resultat_sans["verdict"])
print("Diagnostic disponible : NON")
print("Algorithme exécuté : NON")

print("TEST SANS ALIGNEMENT VALIDÉ")


# Test 3 : comparaison des résultats
print("\n--- Comparaison des deux modes ---")

indicateurs = [
    "verdict",
    "images_analysees",
    "images_conformes",
    "nombre_divergences",
    "nombre_manquantes",
    "nombre_supplementaires",
    "positions_divergentes"
]

for indicateur in indicateurs:

    valeur_avec = resultat_avec[indicateur]
    valeur_sans = resultat_sans[indicateur]

    assert valeur_avec == valeur_sans, (
        f"Différence détectée : {indicateur}"
    )

    print(
        f"{indicateur} : "
        f"{valeur_avec} == {valeur_sans}"
    )


assert (
    resultat_sans["images_conformes"]
    == NOMBRE_IMAGES_ATTENDUES
)

print("\nRésultats identiques : OUI")
print("Empreintes brutes retournées : NON")
print("TEST DE NON-RÉGRESSION VALIDÉ")