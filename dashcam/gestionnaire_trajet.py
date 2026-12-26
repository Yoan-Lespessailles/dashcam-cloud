from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock

from dashcam.encodeur import Encodeur
from dashcam.acquisition import AcquisitionVideo
from dashcam.suivi_trajet import SuiviTrajet
from dashcam.reprise import lister_trajets_recuperables


# Une seule session Streamlit peut utiliser la webcam locale à la fois.
_verrou_camera = Lock()
DUREE_MAX_CAMERA_INTERFACE = 60


class GestionnaireTrajet:

    def __init__(
        self,
        supabase,
        conducteur_id,
        vehicule_id,
        mode_test_reseau=False
    ):

        self.supabase = supabase
        self.conducteur_id = conducteur_id
        self.vehicule_id = vehicule_id

        self.suivi = SuiviTrajet()
        self.arret_acquisition = Event()
        self.mode_test_reseau = mode_test_reseau
        self.coupure_simulee = Event() if mode_test_reseau else None

        self.execution = None
        self.mode_reprise = False
        self.verrou = Lock()


    def demarrer(
        self,
        source,
        nom_fichier=None,
        contenu=None,
        cadence=30
    ):

        with self.verrou:

            if self.execution is not None:

                raise RuntimeError(
                    "Ce gestionnaire a déjà lancé un trajet."
                )

            executor = ThreadPoolExecutor(
                max_workers=1
            )

            try:

                self.execution = executor.submit(
                    self._executer,
                    source,
                    nom_fichier,
                    contenu,
                    cadence
                )

            finally:

                # Le traitement déjà soumis continue,
                # mais aucune nouvelle tâche ne sera acceptée.
                executor.shutdown(wait=False)


    def reprendre(self, trajet_id, delai=30):
        """Reprendre en arrière-plan un trajet éligible du conducteur."""
        with self.verrou:
            if self.execution is not None:
                raise RuntimeError("Ce gestionnaire est déjà utilisé.")
            eligibles = lister_trajets_recuperables(
                self.conducteur_id, self.vehicule_id
            )
            if trajet_id not in {t["trajet_id"] for t in eligibles}:
                raise ValueError("Trajet non récupérable pour ce conducteur et ce véhicule.")
            self.mode_reprise = True
            executor = ThreadPoolExecutor(max_workers=1)
            try:
                self.execution = executor.submit(self._executer_reprise, trajet_id, delai)
            finally:
                executor.shutdown(wait=False)


    def _executer_reprise(self, trajet_id, delai):
        try:
            encodeur = Encodeur(
                self.supabase, self.conducteur_id, self.vehicule_id,
                suivi=self.suivi, coupure_simulee=self.coupure_simulee
            )
            return encodeur.reprendre_trajet(trajet_id, delai)
        except Exception as erreur:
            self.suivi.mettre_a_jour(statut="erreur", erreur=str(erreur))
            raise


    def _executer(
        self,
        source,
        nom_fichier,
        contenu,
        cadence
    ):

        try:

            if source == "camera":
                if nom_fichier is not None or contenu is not None:
                    raise ValueError("La caméra ne nécessite aucun fichier.")
                if not _verrou_camera.acquire(blocking=False):
                    raise RuntimeError("La caméra est déjà utilisée par un autre trajet.")
                try:
                    encodeur = Encodeur(
                        self.supabase, self.conducteur_id, self.vehicule_id,
                        suivi=self.suivi, arret_acquisition=self.arret_acquisition,
                        coupure_simulee=self.coupure_simulee
                    )
                    # Limite de sécurité du prototype web, même si l'onglet est fermé.
                    return encodeur.executer_camera(
                        camera_id=0, duree=DUREE_MAX_CAMERA_INTERFACE
                    )
                finally:
                    _verrou_camera.release()

            if source not in ("video", "txt"):

                raise ValueError(
                    "Source d'acquisition invalide."
                )

            if not contenu:

                raise ValueError(
                    "Le fichier sélectionné est vide."
                )

            extension = Path(nom_fichier).suffix.lower()

            extensions_autorisees = (
                [".mp4", ".avi", ".mkv", ".mov"]
                if source == "video"
                else [".txt"]
            )

            if extension not in extensions_autorisees:

                raise ValueError(
                    "Extension non autorisée."
                )

            # Conservation du fichier pendant tout le trajet
            with TemporaryDirectory(
                prefix="dashcam_"
            ) as dossier:

                chemin_fichier = (
                    Path(dossier)
                    / f"source{extension}"
                )

                chemin_fichier.write_bytes(contenu)

                # Vérification préalable de la vidéo
                if source == "video":

                    acquisition = AcquisitionVideo(
                        chemin_fichier
                    )

                    try:

                        if acquisition.lire_image() is None:

                            raise ValueError(
                                "La vidéo ne contient "
                                "aucune image décodable."
                            )

                    finally:

                        acquisition.fermer()

                encodeur = Encodeur(
                    self.supabase,
                    self.conducteur_id,
                    self.vehicule_id,
                    suivi=self.suivi,
                    arret_acquisition=self.arret_acquisition,
                    coupure_simulee=self.coupure_simulee
                )

                if source == "video":

                    resultat = encodeur.executer(
                        chemin_fichier
                    )

                else:

                    resultat = encodeur.executer_txt(
                        chemin_fichier,
                        cadence
                    )

                return resultat

        except Exception as erreur:

            self.suivi.mettre_a_jour(
                statut="erreur",
                erreur=str(erreur)
            )

            raise


    def simuler_coupure(self, active):

        with self.verrou:
            if self.coupure_simulee is None:
                return False
            if self.execution is None or self.execution.done():
                return False
            if self.suivi.lire()["trajet_id"] is None:
                return False
            if active:
                self.coupure_simulee.set()
            else:
                self.coupure_simulee.clear()
            return True

    def coupure_simulee_active(self):

        return (
            self.coupure_simulee is not None
            and self.coupure_simulee.is_set()
        )

    def _arret_autorise(self):
        if self.execution is None or self.execution.done():
            return False
        etat = self.suivi.lire()
        return (
            not self.mode_reprise
            and etat["statut"] == "en_cours"
            and etat["empreintes_traitees"] > 0
            and (etat["source"] == "camera"
                 or (etat["images_attendues"] is not None
                     and etat["empreintes_traitees"] < etat["images_attendues"]))
            and not self.arret_acquisition.is_set()
        )

    def arret_autorise(self):
        with self.verrou:
            return self._arret_autorise()

    def demander_arret(self):
        with self.verrou:
            if not self._arret_autorise():
                return False
            self.arret_acquisition.set()
            return True


    def arret_demande(self):

        return self.arret_acquisition.is_set()


    def lire_etat(self):

        return self.suivi.lire()


    def est_en_cours(self):

        with self.verrou:

            return (
                self.execution is not None
                and not self.execution.done()
            )


    def est_termine(self):

        with self.verrou:

            return (
                self.execution is not None
                and self.execution.done()
            )


    def recuperer_resultat(self):

        with self.verrou:

            execution = self.execution

        if execution is None:

            raise RuntimeError(
                "Aucun trajet lancé."
            )

        if not execution.done():

            raise RuntimeError(
                "Le traitement est encore en cours."
            )

        return execution.result()


