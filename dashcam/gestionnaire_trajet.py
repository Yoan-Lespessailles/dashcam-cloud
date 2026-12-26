from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock

from dashcam.encodeur import Encodeur
from dashcam.acquisition import AcquisitionVideo
from dashcam.suivi_trajet import SuiviTrajet


class GestionnaireTrajet:

    def __init__(
        self,
        supabase,
        conducteur_id,
        vehicule_id
    ):

        self.supabase = supabase
        self.conducteur_id = conducteur_id
        self.vehicule_id = vehicule_id

        self.suivi = SuiviTrajet()
        self.arret_acquisition = Event()

        self.execution = None
        self.verrou = Lock()


    def demarrer(
        self,
        source,
        nom_fichier,
        contenu,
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


    def _executer(
        self,
        source,
        nom_fichier,
        contenu,
        cadence
    ):

        try:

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
                    arret_acquisition=self.arret_acquisition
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


    def demander_arret(self):

        with self.verrou:

            if self.execution is None or self.execution.done():
                return False

            etat = self.suivi.lire()

            if (
                etat["statut"] != "en_cours"
                or not (
                    0 < etat["empreintes_traitees"]
                    < etat["images_attendues"]
                )
                or self.arret_acquisition.is_set()
            ):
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
