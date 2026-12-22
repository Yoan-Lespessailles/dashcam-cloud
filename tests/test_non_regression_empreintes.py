import os

from dashcam.configuration import charger_configuration_supabase
from dashcam.authentification import connecter_utilisateur
from dashcam.stockage_cloud import StockageCloud


TRAJET_ANCIEN = "e9435bad-3d7e-4c3d-9a61-0f5c6c4f1a9d"
TRAJET_NOUVEAU = "087aab38-9cb6-4cb5-ae07-8b9656d1caa3"

NOMBRE_ATTENDU = 2339


# Authentification
charger_configuration_supabase()

supabase, utilisateur = connecter_utilisateur(
    os.environ["SUPABASE_EMAIL_C1"],
    os.environ["SUPABASE_PASSWORD_C1"]
)

cloud = StockageCloud(supabase)


# Récupération des empreintes
anciennes = cloud.recuperer_empreintes(TRAJET_ANCIEN)
nouvelles = cloud.recuperer_empreintes(TRAJET_NOUVEAU)

print("Ancien trajet :", TRAJET_ANCIEN)
print("Nouveau trajet :", TRAJET_NOUVEAU)

print("Anciennes empreintes :", len(anciennes))
print("Nouvelles empreintes :", len(nouvelles))


# Vérification du nombre
assert len(anciennes) == NOMBRE_ATTENDU
assert len(nouvelles) == NOMBRE_ATTENDU


# Vérification de la continuité
numeros_attendus = list(range(NOMBRE_ATTENDU))

assert [
    e["numero_image"] for e in anciennes
] == numeros_attendus

assert [
    e["numero_image"] for e in nouvelles
] == numeros_attendus

print("Continuité des deux séquences : VALIDÉE")


# Comparaison des empreintes
differences = []

for ancienne, nouvelle in zip(anciennes, nouvelles):

    if ancienne["hash"] != nouvelle["hash"]:

        differences.append(
            ancienne["numero_image"]
        )


nombre_identiques = NOMBRE_ATTENDU - len(differences)

conformite = nombre_identiques / NOMBRE_ATTENDU * 100


# Bilan
print("\n--- Bilan du test différentiel ---")

print("Empreintes comparées :", NOMBRE_ATTENDU)
print("Empreintes identiques :", nombre_identiques)
print("Empreintes différentes :", len(differences))
print(f"Taux de conformité : {conformite:.2f} %")

if differences:

    print("Premières différences :", differences[:10])

assert not differences

print("\nTEST DE NON-RÉGRESSION VALIDÉ")