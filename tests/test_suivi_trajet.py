from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from dashcam.suivi_trajet import SuiviTrajet


# I4.1.1 - Initialisation
def test_initialisation():

    suivi = SuiviTrajet()

    etat = suivi.lire()

    assert etat["trajet_id"] is None
    assert etat["statut"] == "preparation"
    assert etat["images_attendues"] == 0
    assert etat["empreintes_traitees"] == 0
    assert etat["empreintes_confirmees"] == 0
    assert etat["empreintes_non_confirmees"] == 0

    print("I4.1.1 - Initialisation : VALIDÉ")


# I4.1.2 - Mise à jour et lecture
def test_mise_a_jour():

    suivi = SuiviTrajet()

    suivi.mettre_a_jour(
        statut="en_cours",
        images_attendues=150,
        empreintes_traitees=100,
        empreintes_confirmees=75
    )

    etat = suivi.lire()

    assert etat["statut"] == "en_cours"
    assert etat["images_attendues"] == 150
    assert etat["empreintes_traitees"] == 100
    assert etat["empreintes_confirmees"] == 75
    assert etat["empreintes_non_confirmees"] == 25

    print("I4.1.2 - Mise à jour et lecture : VALIDÉ")


# I4.1.3 - Indicateur inconnu
def test_indicateur_inconnu():

    suivi = SuiviTrajet()

    try:

        suivi.mettre_a_jour(
            indicateur_inexistant=100
        )

    except ValueError as erreur:

        print("Motif :", erreur)

    else:

        raise AssertionError(
            "L'indicateur inconnu aurait dû être refusé."
        )

    print("I4.1.3 - Indicateur inconnu : VALIDÉ")


# I4.1.4 - Protection de l'état original
def test_copie_independante():

    suivi = SuiviTrajet()

    suivi.mettre_a_jour(
        empreintes_traitees=100
    )

    etat = suivi.lire()

    # Modification de la copie
    etat["empreintes_traitees"] = 999

    # L'objet original ne doit pas être modifié
    assert suivi.lire()["empreintes_traitees"] == 100

    print("I4.1.4 - Protection de l'état : VALIDÉ")


# I4.1.5 - Accès concurrents
def test_concurrence():

    suivi = SuiviTrajet()

    nombre_iterations = 10000

    barriere = Barrier(3)

    def ecrivain():

        barriere.wait(timeout=10)

        for numero in range(1, nombre_iterations + 1):

            suivi.mettre_a_jour(
                empreintes_traitees=numero * 2,
                empreintes_confirmees=numero
            )

    def lecteur():

        barriere.wait(timeout=10)

        for _ in range(nombre_iterations):

            etat = suivi.lire()

            traitees = etat["empreintes_traitees"]
            confirmees = etat["empreintes_confirmees"]
            restantes = etat["empreintes_non_confirmees"]

            # Les deux compteurs doivent provenir
            # d'une même mise à jour
            assert traitees == confirmees * 2

            assert restantes == traitees - confirmees

    with ThreadPoolExecutor(max_workers=3) as executor:

        transmissions = [
            executor.submit(ecrivain),
            executor.submit(lecteur),
            executor.submit(lecteur)
        ]

        for transmission in transmissions:

            transmission.result()

    etat = suivi.lire()

    assert etat["empreintes_traitees"] == 20000
    assert etat["empreintes_confirmees"] == 10000
    assert etat["empreintes_non_confirmees"] == 10000

    print("Threads utilisés : 3")
    print("Mises à jour :", nombre_iterations)
    print("Lectures concurrentes :", nombre_iterations * 2)
    print("Empreintes traitées :", etat["empreintes_traitees"])
    print("Empreintes confirmées :", etat["empreintes_confirmees"])

    print("I4.1.5 - Accès concurrents : VALIDÉ")


# Exécution des tests
if __name__ == "__main__":

    test_initialisation()
    test_mise_a_jour()
    test_indicateur_inconnu()
    test_copie_independante()
    test_concurrence()

    print("\nTEST DE SUIVI VALIDÉ")
    print("Tests validés : 5 / 5")