"""C4 : coordination caméra sans matériel ni réseau (encodeur simulé)."""
from threading import Event
from unittest.mock import patch
from dashcam import gestionnaire_trajet as module


def attendre(future):
    return future.result(timeout=5)


def tester_camera():
    arrivee = Event()
    liberation = Event()
    verification = Event()

    class EncodeurFictif:
        def __init__(self, *args, suivi, arret_acquisition, **kwargs):
            self.suivi = suivi
            self.arret = arret_acquisition

        def executer_camera(self, camera_id, duree):
            assert camera_id == 0
            assert duree == module.DUREE_MAX_CAMERA_INTERFACE == 60
            self.suivi.mettre_a_jour(
                statut="en_cours", source="camera", images_attendues=None,
                empreintes_traitees=3, empreintes_confirmees=1
            )
            arrivee.set()
            assert self.arret.wait(5)
            self.suivi.mettre_a_jour(statut="verification_video")
            verification.set()
            assert liberation.wait(5)
            self.suivi.mettre_a_jour(statut="termine", images_attendues=3)
            return {"source": "camera"}

    with patch.object(module, "Encodeur", EncodeurFictif):
        g = module.GestionnaireTrajet(None, "conducteur", "vehicule")
        g.demarrer("camera")
        try:
            assert arrivee.wait(3)
            assert g.lire_etat()["images_attendues"] is None
            assert g.arret_autorise()
            # Une seconde session ne doit pas ouvrir la caméra.
            autre = module.GestionnaireTrajet(None, "autre", "vehicule")
            autre.demarrer("camera")
            try:
                attendre(autre.execution)
            except RuntimeError as erreur:
                assert "déjà utilisée" in str(erreur)
            else:
                raise AssertionError("Caméra ouverte dans deux sessions.")
            assert autre.lire_etat()["statut"] == "erreur"
            assert g.demander_arret()
            assert verification.wait(3)
            assert g.lire_etat()["statut"] == "verification_video"
            assert not g.demander_arret()
        finally:
            g.arret_acquisition.set()
            liberation.set()
            attendre(g.execution)
        assert not g.arret_autorise()
        assert g.recuperer_resultat()["source"] == "camera"
        assert not module._verrou_camera.locked()


def tester_erreur_camera():
    class EncodeurFictif:
        def __init__(self, *args, **kwargs):
            pass

        def executer_camera(self, **kwargs):
            raise RuntimeError("Caméra indisponible.")

    with patch.object(module, "Encodeur", EncodeurFictif):
        g = module.GestionnaireTrajet(None, "conducteur", "vehicule")
        g.demarrer("camera")
        try:
            attendre(g.execution)
        except RuntimeError as erreur:
            assert "Caméra indisponible" in str(erreur)
        else:
            raise AssertionError("L'échec d'ouverture doit être remonté.")
        assert g.lire_etat()["statut"] == "erreur"
        assert not module._verrou_camera.locked()


def tester_arret_sources_finies():
    from concurrent.futures import Future
    for source in ("video", "txt"):
        g = module.GestionnaireTrajet(None, "conducteur", "vehicule")
        g.execution = Future()
        g.suivi.mettre_a_jour(statut="en_cours", source=source,
                             images_attendues=20, empreintes_traitees=0)
        assert not g.arret_autorise()
        g.suivi.mettre_a_jour(empreintes_traitees=10)
        assert g.arret_autorise()
        g.suivi.mettre_a_jour(empreintes_traitees=20)
        assert not g.demander_arret()


def tester_phase_verification():
    from concurrent.futures import Future
    g = module.GestionnaireTrajet(None, "conducteur", "vehicule")
    g.execution = Future()
    g.suivi.mettre_a_jour(statut="verification_video", source="camera",
                         images_attendues=None, empreintes_traitees=10)
    assert not g.arret_autorise()
    assert not g.demander_arret()


if __name__ == "__main__":
    tests = [
        ("C4.1 - Capture sans total, arrêt, exclusivité caméra", tester_camera),
        ("C4.2 - Erreur et libération de la caméra", tester_erreur_camera),
        ("C4.3 - Non-régression arrêt TXT et vidéo", tester_arret_sources_finies),
        ("C4.4 - Arrêt désactivé pendant la vérification", tester_phase_verification),
    ]
    for nom, test in tests:
        test()
        print(f"{nom} : VALIDÉ")
    print("TESTS GESTIONNAIRE CAMERA VALIDÉS : 4 / 4")
