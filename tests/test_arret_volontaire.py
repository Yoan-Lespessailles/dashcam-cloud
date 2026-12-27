"""Validation de l'arrêt coopératif et de la finalisation nominale."""
import hashlib
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from dashcam.authentification import connecter_utilisateur
from dashcam.configuration import charger_configuration_supabase
from dashcam.encodeur import Encodeur
from dashcam.gestionnaire_trajet import GestionnaireTrajet
from dashcam.stockage_cloud import StockageCloud
from dashcam.suivi_trajet import SuiviTrajet
from tests.interface.ressources.verification_arret import verifier_prefixe_trajet
from tests.interface.ressources.verification_cloud import verifier_trajet_cloud
from tests.interface.ressources.verification_locale import verifier_trajet_local


def attendre(condition, delai=20):
    limite = time.monotonic() + delai
    while time.monotonic() < limite:
        if condition():
            return
        time.sleep(0.05)
    raise AssertionError("Délai dépassé.")


def verifier_arret(supabase, conducteur, vehicule, source, chemin):
    gestionnaire = GestionnaireTrajet(supabase, conducteur, vehicule)
    assert not gestionnaire.demander_arret(), "Arrêt avant lancement accepté."
    gestionnaire.demarrer(source, chemin.name, chemin.read_bytes(), 15)

    def acquisition_active():
        if gestionnaire.est_termine():
            raise AssertionError(f"Trajet terminé trop tôt : {gestionnaire.recuperer_resultat()}")
        etat = gestionnaire.lire_etat()
        return (
            etat["statut"] == "en_cours"
            and 15 <= etat["empreintes_traitees"] < etat["images_attendues"]
        )

    attendre(acquisition_active)
    avant = gestionnaire.lire_etat()
    assert gestionnaire.demander_arret()
    assert not gestionnaire.demander_arret(), "Seconde demande acceptée."
    attendre(gestionnaire.est_termine, 60)
    resultat = gestionnaire.recuperer_resultat()
    nombre = resultat["images_traitees"]
    print(f"Source : {source}")
    print("Traitées lors de la demande :", avant["empreintes_traitees"])
    print("Traitées à la fin :", nombre)
    print("Nombre initialement attendu :", resultat["images_attendues"])
    print("Confirmées :", resultat["empreintes_confirmees"])
    print("Restantes :", resultat["empreintes_restantes"])

    assert resultat["arret_volontaire"] is True
    assert avant["empreintes_traitees"] <= nombre < resultat["images_attendues"]
    assert resultat["nombre_images_declare"] == nombre
    assert resultat["empreintes_confirmees"] == nombre
    assert resultat["empreintes_restantes"] == 0
    assert resultat["statut_local"] == "termine"
    assert not gestionnaire.demander_arret()
    verifier_prefixe_trajet(resultat["trajet_id"], source, chemin, nombre)


def main():
    charger_configuration_supabase()
    supabase, utilisateur = connecter_utilisateur(
        os.environ["SUPABASE_EMAIL_C1"],
        os.environ["SUPABASE_PASSWORD_C1"]
    )
    cloud = StockageCloud(supabase)
    vehicules = cloud.recuperer_vehicules()
    assert vehicules
    conducteur = utilisateur.id
    vehicule = vehicules[0]["id"]
    video = Path(__file__).parent / "interface" / "donnees" / "video_suivi.mp4"
    assert video.is_file(), f"Vidéo de test manquante : {video}"

    with TemporaryDirectory() as dossier:
        txt = Path(dossier) / "empreintes.txt"
        reference = [
            hashlib.sha256(f"Image {i}".encode()).hexdigest()
            for i in range(150)
        ]
        txt.write_text("\n".join(reference) + "\n", encoding="utf-8")

        verifier_arret(supabase, conducteur, vehicule, "txt", txt)
        print("I5.1 - Arrêt TXT : VALIDÉ")
        verifier_arret(supabase, conducteur, vehicule, "video", video)
        print("I5.2 - Arrêt vidéo : VALIDÉ")

        # Une fin naturelle ne doit pas être déclarée comme un arrêt.
        court = Path(dossier) / "court.txt"
        court.write_text("\n".join(reference[:10]) + "\n", encoding="utf-8")
        encodeur = Encodeur(supabase, conducteur, vehicule)
        resultat = encodeur.executer_txt(court, 30)
        assert not resultat["arret_volontaire"]
        assert resultat["images_traitees"] == 10
        trajet = verifier_trajet_cloud(resultat["trajet_id"], reference[:10])
        verifier_trajet_local(trajet)
        print("I5.3 - Fin naturelle : VALIDÉ")

        # Fin inattendue : ne pas contourner le contrôle de complétude.
        suivi = SuiviTrajet()
        encodeur = Encodeur(supabase, conducteur, vehicule, suivi=suivi)
        it = iter(reference[:3])
        try:
            encodeur._traiter_source(
                lire_element=lambda: next(it, None),
                calculer_hash=lambda h: h,
                cadence=15,
                nombre_attendu=10,
                source="txt"
            )
        except RuntimeError as erreur:
            assert "Acquisition incomplète" in str(erreur)
        else:
            raise AssertionError("Acquisition tronquée acceptée.")
        trajet_id = suivi.lire()["trajet_id"]
        trajet = cloud.recuperer_trajet(trajet_id)
        assert trajet["statut"] == "en_cours"
        print("Trajet volontairement laissé incomplet pour ce test :", trajet_id)
        print("I5.4 - Interruption anormale refusée : VALIDÉ")

    print("TESTS D'ARRÊT VOLONTAIRE VALIDÉS : 4 / 4")


if __name__ == "__main__":
    main()
