import os
import time
import hashlib

from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor

from dashcam.configuration import charger_configuration_supabase
from dashcam.authentification import connecter_utilisateur
from dashcam.stockage_cloud import StockageCloud
from dashcam.encodeur import Encodeur
from dashcam.suivi_trajet import SuiviTrajet


NOMBRE_EMPREINTES = 90
CADENCE = 15


charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_C1"],
    os.environ["SUPABASE_PASSWORD_C1"]
)

cloud = StockageCloud(supabase)

vehicules = cloud.recuperer_vehicules()

assert vehicules, "Aucun véhicule disponible."

vehicule = vehicules[0]

suivi = SuiviTrajet()

encodeur = Encodeur(
    supabase,
    utilisateur.id,
    vehicule["id"],
    suivi=suivi
)

historique = []


with TemporaryDirectory() as dossier:

    chemin = Path(dossier) / "empreintes.txt"

    empreintes = [
        hashlib.sha256(
            f"Image {numero}".encode()
        ).hexdigest()
        for numero in range(NOMBRE_EMPREINTES)
    ]

    chemin.write_text(
        "\n".join(empreintes) + "\n",
        encoding="utf-8"
    )

    with ThreadPoolExecutor(max_workers=1) as executor:

        execution = executor.submit(
            encodeur.executer_txt,
            chemin,
            CADENCE
        )

        while not execution.done():

            etat = suivi.lire()

            historique.append(etat)

            print(
                f"Statut : {etat['statut']} | "
                f"Traitées : {etat['empreintes_traitees']} | "
                f"Confirmées : {etat['empreintes_confirmees']} | "
                f"Non confirmées : "
                f"{etat['empreintes_non_confirmees']}"
            )

            time.sleep(0.5)

        resultat = execution.result()


etat_final = suivi.lire()

historique.append(etat_final)


# Vérification de la progression
assert any(
    0 < etat["empreintes_traitees"] < NOMBRE_EMPREINTES
    for etat in historique
)

print("\nProgression intermédiaire : VALIDÉE")


# Vérification de la cohérence des compteurs
for etat in historique:

    assert (
        0
        <= etat["empreintes_confirmees"]
        <= etat["empreintes_traitees"]
        <= NOMBRE_EMPREINTES
    )

for precedent, suivant in zip(
    historique,
    historique[1:]
):

    assert (
        suivant["empreintes_traitees"]
        >= precedent["empreintes_traitees"]
    )

    assert (
        suivant["empreintes_confirmees"]
        >= precedent["empreintes_confirmees"]
    )

print("Cohérence des compteurs : VALIDÉE")


# Vérification de l'état final
assert etat_final["trajet_id"] == resultat["trajet_id"]

assert etat_final["source"] == "txt"

assert etat_final["cadence"] == CADENCE

assert etat_final["images_attendues"] == NOMBRE_EMPREINTES

assert etat_final["empreintes_traitees"] == NOMBRE_EMPREINTES

assert etat_final["empreintes_confirmees"] == NOMBRE_EMPREINTES

assert etat_final["empreintes_non_confirmees"] == 0

assert etat_final["statut"] == "termine"

assert etat_final["nombre_lots"] == resultat["nombre_lots"]

assert resultat["empreintes_restantes"] == 0


print("\n--- État final ---")

for cle, valeur in etat_final.items():

    print(f"{cle} : {valeur}")

print("\nTEST D'INTÉGRATION DU SUIVI VALIDÉ")