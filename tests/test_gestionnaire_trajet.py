import os
import time
import hashlib

from dashcam.configuration import charger_configuration_supabase
from dashcam.authentification import connecter_utilisateur
from dashcam.stockage_cloud import StockageCloud
from dashcam.gestionnaire_trajet import GestionnaireTrajet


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


def creer_gestionnaire():

    return GestionnaireTrajet(
        supabase,
        utilisateur.id,
        vehicule["id"]
    )


def attendre_fin(gestionnaire, timeout=90):

    echeance = time.monotonic() + timeout

    while not gestionnaire.est_termine():

        if time.monotonic() >= echeance:

            raise TimeoutError(
                "Le traitement ne se termine pas."
            )

        etat = gestionnaire.lire_etat()

        print(
            f"Statut : {etat['statut']} | "
            f"Traitées : {etat['empreintes_traitees']} | "
            f"Confirmées : {etat['empreintes_confirmees']}"
        )

        time.sleep(0.5)


# Création des empreintes de test
empreintes = [
    hashlib.sha256(
        f"Image {numero}".encode()
    ).hexdigest()
    for numero in range(NOMBRE_EMPREINTES)
]

contenu = (
    "\n".join(empreintes) + "\n"
).encode("utf-8")


# I4.3.1 - Lancement non bloquant
gestionnaire = creer_gestionnaire()

debut = time.monotonic()

gestionnaire.demarrer(
    "txt",
    "empreintes.txt",
    contenu,
    CADENCE
)

duree_lancement = time.monotonic() - debut

print(
    "Durée du lancement (ms) :",
    round(duree_lancement * 1000, 3)
)

assert gestionnaire.est_en_cours()

print("I4.3.1 - Lancement non bloquant : VALIDÉ")


# I4.3.2 - Refus du double lancement
try:

    gestionnaire.demarrer(
        "txt",
        "empreintes.txt",
        contenu,
        CADENCE
    )

except RuntimeError as erreur:

    print("Motif :", erreur)

else:

    raise AssertionError(
        "Le double lancement aurait dû être refusé."
    )

print("I4.3.2 - Double lancement : VALIDÉ")


# I4.3.3 - Exécution complète
attendre_fin(gestionnaire)

resultat = gestionnaire.recuperer_resultat()

etat = gestionnaire.lire_etat()

assert resultat["images_traitees"] == NOMBRE_EMPREINTES

assert resultat["empreintes_confirmees"] == NOMBRE_EMPREINTES

assert resultat["empreintes_restantes"] == 0

assert resultat["statut_local"] == "termine"

assert etat["statut"] == "termine"

assert not gestionnaire.est_en_cours()

assert gestionnaire.est_termine()

print("Trajet :", resultat["trajet_id"])
print("Empreintes traitées :", resultat["images_traitees"])
print("Empreintes confirmées :", resultat["empreintes_confirmees"])
print("Empreintes restantes :", resultat["empreintes_restantes"])

print("I4.3.3 - Exécution complète : VALIDÉ")


# I4.3.4 - Vidéo invalide
gestionnaire_invalide = creer_gestionnaire()

gestionnaire_invalide.demarrer(
    "video",
    "video_invalide.mp4",
    b"Ceci n'est pas une video."
)

attendre_fin(gestionnaire_invalide)

etat_invalide = gestionnaire_invalide.lire_etat()

assert etat_invalide["statut"] == "erreur"

assert etat_invalide["erreur"] is not None

assert etat_invalide["trajet_id"] is None

assert etat_invalide["empreintes_traitees"] == 0

print("Erreur détectée :", etat_invalide["erreur"])

print("I4.3.4 - Vidéo invalide : VALIDÉ")


# I4.3.5 - Propagation de l'exception
try:

    gestionnaire_invalide.recuperer_resultat()

except RuntimeError as erreur:

    assert str(erreur) == "Impossible d'ouvrir la vidéo."

    print("Exception récupérée :", erreur)

else:

    raise AssertionError(
        "Une exception aurait dû être propagée."
    )

print("I4.3.5 - Propagation de l'exception : VALIDÉ")


print("\nTEST DU GESTIONNAIRE VALIDÉ")
print("Tests validés : 5 / 5")