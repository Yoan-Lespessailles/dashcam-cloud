import time

from uuid import uuid4
from datetime import datetime, timezone
from threading import Event
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from threading import Timer
from math import isfinite

from dashcam.lecture_empreintes import lire_empreintes
from dashcam.configuration import DOSSIER_STOCKAGE_LOCAL
from dashcam.acquisition import AcquisitionVideo
from dashcam.acquisition_camera import AcquisitionCamera
from dashcam.hachage import calculer_empreinte
from dashcam.stockage_local import StockageLocal
from dashcam.stockage_cloud import StockageCloud
from dashcam.transmission import Transmission
from dashcam.reprise import reserver_trajet


class Encodeur:

    def __init__(
        self,
        supabase,
        conducteur_id,
        vehicule_id,
        suivi=None,
        arret_acquisition=None,
        coupure_simulee=None
    ):

        self.cloud = StockageCloud(supabase)

        self.conducteur_id = conducteur_id
        self.vehicule_id = vehicule_id

        self.suivi = suivi
        self.coupure_simulee = coupure_simulee
        self.arret_acquisition = (
            arret_acquisition
            if arret_acquisition is not None
            else Event()
        )


    def executer(self, chemin_video):

        acquisition = AcquisitionVideo(chemin_video)

        try:

            return self.traiter_video(acquisition)

        finally:

            acquisition.fermer()

    def executer_camera(self, camera_id=0, duree=None):
        """Acquisition physique jusqu'à l'arrêt demandé ou à la durée de test."""
        if duree is not None and (not isfinite(duree) or duree <= 0):
            raise ValueError("Durée caméra invalide.")

        acquisition = AcquisitionCamera(camera_id)
        try:
            return self._traiter_source(
                lire_element=acquisition.lire_image,
                calculer_hash=calculer_empreinte,
                cadence=acquisition.fps,
                nombre_attendu=None,
                source="camera",
                enregistrement=acquisition,
                duree_camera=duree
            )
        finally:
            acquisition.fermer()


    def executer_txt(self, chemin_fichier, cadence=30):

        if not isfinite(cadence) or cadence <= 0:

            raise ValueError(
                "La cadence doit être positive et finie."
            )

        # Validation complète avant la création du trajet
        empreintes = lire_empreintes(chemin_fichier)

        iterateur = iter(empreintes)

        return self._traiter_source(
            lire_element=lambda: next(iterateur, None),
            calculer_hash=lambda empreinte: empreinte,
            cadence=cadence,
            nombre_attendu=len(empreintes),
            source="txt"
        )

    def reprendre_trajet(self, trajet_id, delai=30):

        if not isfinite(delai) or delai <= 0:
            raise ValueError("Délai de reprise invalide.")

        with reserver_trajet(trajet_id):
            return self._reprendre_trajet(trajet_id, delai)


    def _reprendre_trajet(self, trajet_id, delai):

        chemin_bdd = (
            DOSSIER_STOCKAGE_LOCAL / f"{trajet_id}.db"
        )

        if not chemin_bdd.is_file() or chemin_bdd.is_symlink():

            raise FileNotFoundError(
                "Base SQLite du trajet introuvable."
            )

        stockage = StockageLocal(chemin_bdd)

        try:

            trajet = stockage.recuperer_trajet()

            if not stockage.verifier_integrite():
                raise RuntimeError("Base SQLite corrompue.")

            if trajet is None:
                raise RuntimeError("Métadonnées introuvables.")

            if (
                trajet["trajet_id"] != trajet_id
                or trajet["conducteur_id"] != self.conducteur_id
                or trajet["vehicule_id"] != self.vehicule_id
            ):
                raise ValueError(
                    "Le trajet ne correspond pas au conducteur "
                    "ou au véhicule."
                )

            statut_initial = trajet["statut"]

            restantes_initiales = stockage.compter()
            nombre_images = trajet["nombre_images"]

            print("Trajet repris :", trajet_id)
            print("Statut initial :", statut_initial)
            print(
                "Empreintes en attente :",
                restantes_initiales
            )

            if statut_initial == "en_cours":

                raise RuntimeError(
                    "Acquisition interrompue : "
                    "finalisation automatique interdite."
                )

            if statut_initial in ("fin_acquisition", "synchronisation"):
                from dashcam.reprise import lire_trajet_recuperable
                if lire_trajet_recuperable(
                    chemin_bdd, self.conducteur_id, self.vehicule_id
                ) is None:
                    raise RuntimeError("Métadonnées ou file de reprise incohérentes.")

            if (
                statut_initial == "termine"
                and restantes_initiales != 0
            ):
                raise RuntimeError(
                    "Incohérence de la file locale."
                )

        finally:

            stockage.fermer()

        if (
            not isinstance(nombre_images, int)
            or not 0 <= restantes_initiales <= nombre_images
            or nombre_images <= 0
        ):
            raise RuntimeError("Métadonnées de reprise incohérentes.")

        confirmees_avant = nombre_images - restantes_initiales
        self.actualiser_suivi(
            trajet_id=trajet_id,
            statut="synchronisation",
            source="reprise",
            images_attendues=nombre_images,
            empreintes_traitees=nombre_images,
            empreintes_confirmees=confirmees_avant
        )

        # L'acquisition est déjà terminée
        lecture_terminee = Event()
        lecture_terminee.set()

        arret_transmission = Event()

        transmission = Transmission(
            chemin_bdd,
            self.cloud,
            suivi=self.suivi,
            coupure_simulee=self.coupure_simulee,
            empreintes_confirmees_initiales=confirmees_avant
        )

        minuteur = Timer(
            delai,
            arret_transmission.set
        )

        debut = time.monotonic()

        # Reprise de la synchronisation
        minuteur.start()

        try:

            transmission.executer(
                lecture_terminee,
                arret_transmission
            )

        finally:

            minuteur.cancel()

        # Vérification du résultat
        stockage = StockageLocal(chemin_bdd)

        try:

            trajet = stockage.recuperer_trajet()
            restantes = stockage.compter()

        finally:

            stockage.fermer()

        self.actualiser_suivi(
            statut=trajet["statut"],
            empreintes_confirmees=nombre_images - restantes
        )

        return {
            "trajet_id": trajet_id,
            "statut_initial": statut_initial,
            "statut_final": trajet["statut"],
            "empreintes_initiales": restantes_initiales,
            "empreintes_confirmees":
                transmission.empreintes_confirmees,
            "empreintes_restantes": restantes,
            "nombre_lots": transmission.nombre_lots,
            "nombre_echecs": transmission.nombre_echecs,
            "nombre_echecs_rpc":
                transmission.nombre_echecs_rpc,
            "nombre_images": nombre_images,
            "empreintes_confirmees_avant": confirmees_avant,
            "empreintes_confirmees_totales": nombre_images - restantes,
            "etat_cloud": transmission.etat_cloud,
            "nombre_reprises_cloud": transmission.nombre_reprises_cloud,
            "duree_reprise_s": round(
                time.monotonic() - debut, 3
            )
        }

    def traiter_video(self, acquisition):

        return self._traiter_source(
            lire_element=acquisition.lire_image,
            calculer_hash=calculer_empreinte,
            cadence=acquisition.fps,
            nombre_attendu=acquisition.nombre_images,
            source="video"
        )
    
    def _traiter_source(
        self,
        lire_element,
        calculer_hash,
        cadence,
        nombre_attendu,
        source,
        enregistrement=None,
        duree_camera=None
    ):

        # Création du trajet dans Supabase
        trajet_id = self.cloud.creer_trajet(
            self.conducteur_id,
            self.vehicule_id
        )

        with reserver_trajet(trajet_id):
            return self._traiter_trajet(
                trajet_id, lire_element, calculer_hash, cadence,
                nombre_attendu, source, enregistrement, duree_camera
            )


    def _traiter_trajet(
        self, trajet_id, lire_element, calculer_hash,
        cadence, nombre_attendu, source, enregistrement=None, duree_camera=None
    ):

        print("Trajet créé :", trajet_id, flush=True)

        self.actualiser_suivi(
            trajet_id=trajet_id,
            statut="en_cours",
            source=source,
            cadence=cadence,
            images_attendues=nombre_attendu,
            empreintes_traitees=0,
            empreintes_confirmees=0,
            nombre_lots=0,
            nombre_echecs=0,
            nombre_echecs_rpc=0,
            erreur=None
        )

        # Une base SQLite par trajet
        chemin_bdd = (
            DOSSIER_STOCKAGE_LOCAL / f"{trajet_id}.db"
        )

        # Événements de coordination
        lecture_terminee = Event()
        arret_transmission = Event()

        transmission = Transmission(
            chemin_bdd,
            self.cloud,
            suivi=self.suivi,
            coupure_simulee=self.coupure_simulee
        )

        numero_image = 0
        ecriture_precedente = None
        arret_volontaire = False
        limite_duree_camera = False
        bilan_video = {}
        temps_hash = 0.0

        # Deux threads supplémentaires :
        # écriture SQLite et transmission cloud
        with ThreadPoolExecutor(max_workers=1) as writer, \
             ThreadPoolExecutor(max_workers=1) as sender:

            # Connexion SQLite créée dans le thread d'écriture
            stockage = writer.submit(
                StockageLocal,
                chemin_bdd
            ).result()

            try:

                writer.submit(
                    stockage.initialiser_trajet,
                    trajet_id,
                    self.conducteur_id,
                    self.vehicule_id
                ).result()

                if enregistrement is not None:
                    enregistrement.ouvrir_enregistrement(
                        DOSSIER_STOCKAGE_LOCAL, trajet_id
                    )

                debut_simulation = time.monotonic()

                # Démarrage du thread de transmission
                future_transmission = sender.submit(
                    transmission.executer,
                    lecture_terminee,
                    arret_transmission
                )

                # Thread principal : acquisition et hachage
                while True:

                    # Vérification du thread de transmission
                    if future_transmission.done():

                        future_transmission.result()

                        raise RuntimeError(
                            "Arrêt inattendu de la transmission."
                        )

                    if source == "camera":
                        # Aucun sleep : la caméra fournit sa propre cadence.
                        # La durée éventuelle démarre après la préparation.
                        if numero_image > 0 and (
                            self.arret_acquisition.is_set()
                            or (
                                duree_camera is not None
                                and time.monotonic() - debut_simulation >= duree_camera
                            )
                        ):
                            arret_volontaire = True
                            limite_duree_camera = not self.arret_acquisition.is_set()
                            print(
                                "Durée cible caméra atteinte." if limite_duree_camera
                                else "Arrêt volontaire de la caméra.",
                                flush=True
                            )
                            break
                    else:
                        # Les sources finies gardent leur cadence simulée.
                        temps_cible = debut_simulation + numero_image / cadence
                        attente = temps_cible - time.monotonic()
                        if attente > 0:
                            if 0 < numero_image < nombre_attendu:
                                self.arret_acquisition.wait(attente)
                            else:
                                time.sleep(attente)
                        if (
                            0 < numero_image < nombre_attendu
                            and self.arret_acquisition.is_set()
                        ):
                            arret_volontaire = True
                            print("Arrêt volontaire de l'acquisition.", flush=True)
                            break

                    # Lecture d'une image ou d'une empreinte
                    element = lire_element()

                    if element is None:
                        if source == "camera":
                            raise RuntimeError("Fin de flux caméra inattendue.")
                        break

                    date_capture = datetime.now(
                        timezone.utc
                    ).isoformat()

                    # Calcul SHA-256 ou récupération directe
                    if enregistrement is not None:
                        debut_hash = time.perf_counter()
                        hash_image = calculer_hash(element)
                        temps_hash += time.perf_counter() - debut_hash
                        enregistrement.enregistrer_image(element, hash_image)
                    else:
                        hash_image = calculer_hash(element)

                    empreinte = (
                        str(uuid4()),
                        trajet_id,
                        numero_image,
                        hash_image,
                        date_capture
                    )

                    # Attendre le commit précédent
                    if ecriture_precedente is not None:

                        ecriture_precedente.result()

                    numero_image += 1

                    self.actualiser_suivi(
                        empreintes_traitees=numero_image
                    )

                    # Confier l'écriture au deuxième thread
                    ecriture_precedente = writer.submit(
                        stockage.enregistrer,
                        empreinte
                    )

                    if numero_image % 100 == 0:

                        print(
                            "Empreintes traitées :", numero_image,
                            flush=True
                        )

                # Attendre la dernière écriture SQLite
                if ecriture_precedente is not None:

                    ecriture_precedente.result()

                duree_lecture = (
                    time.monotonic() - debut_simulation
                )

                # La production ET la persistance sont terminées
                # Vérification de la complétude de l'acquisition
                if (
                    numero_image <= 0
                    or (
                        source == "camera" and not arret_volontaire
                    )
                    or (
                        nombre_attendu is not None
                        and (
                            numero_image > nombre_attendu
                            or (not arret_volontaire and numero_image != nombre_attendu)
                        )
                    )
                ):
                    raise RuntimeError(
                        "Acquisition incomplète : "
                        "le trajet ne peut pas être finalisé."
                    )

                date_fin = datetime.now(timezone.utc).isoformat()

                # La vidéo doit être vérifiée AVANT de rendre possible
                # la finalisation par le thread de transmission.
                if enregistrement is not None:
                    self.actualiser_suivi(statut="verification_video")
                    bilan_video = enregistrement.finaliser(numero_image)
                    bilan_video["temps_hachage_s"] = round(temps_hash, 3)
                    bilan_video["limite_duree_camera"] = limite_duree_camera
                    self.actualiser_suivi(images_attendues=numero_image)

                # Persistance des métadonnées de fin
                writer.submit(
                    stockage.enregistrer_fin_acquisition,
                    date_fin,
                    numero_image
                ).result()

                print(
                    "Fin d'acquisition enregistrée dans SQLite.",
                    flush=True
                )

                self.actualiser_suivi(
                    statut="synchronisation"
                )

                # La production ET la persistance sont terminées
                lecture_terminee.set()

                # Laisser le thread terminer ses transmissions
                try:

                    future_transmission.result(timeout=30)

                except TimeoutError:

                    print(
                        "Synchronisation incomplète : "
                        "les empreintes et les métadonnées "
                        "sont conservées dans SQLite."
                    )

                    arret_transmission.set()

                    future_transmission.result()

                # Vérifier la file locale
                restantes = writer.submit(
                    stockage.compter
                ).result()

                trajet_local = writer.submit(
                    stockage.recuperer_trajet
                ).result()

                duree_totale = (
                    time.monotonic() - debut_simulation
                )

            finally:

                arret_transmission.set()

                # Fermeture dans le thread propriétaire
                writer.submit(stockage.fermer).result()

        self.actualiser_suivi(
            statut=trajet_local["statut"],
            empreintes_traitees=numero_image,
            empreintes_confirmees=transmission.empreintes_confirmees,
            nombre_lots=transmission.nombre_lots,
            nombre_echecs=transmission.nombre_echecs,
            nombre_echecs_rpc=transmission.nombre_echecs_rpc
        )

        return {
            "trajet_id": trajet_id,
            "source": source,
            "cadence_empreintes_s": cadence,
            "fps_video": cadence if source in ("video", "camera") else None,
            "images_attendues": numero_image if source == "camera" else nombre_attendu,
            "images_traitees": numero_image,
            "arret_volontaire": arret_volontaire,
            "empreintes_confirmees":
                transmission.empreintes_confirmees,
            "empreintes_restantes": restantes,
            "nombre_lots": transmission.nombre_lots,
            "nombre_echecs": transmission.nombre_echecs,
            "duree_lecture_s": round(duree_lecture, 3),
            "duree_totale_s": round(duree_totale, 3),
            "fps_effectifs": round(
                numero_image / duree_lecture, 2
            ) if duree_lecture > 0 else 0,
            "nombre_echecs_rpc": transmission.nombre_echecs_rpc,
            "etat_cloud": transmission.etat_cloud,
            "nombre_reprises_cloud": transmission.nombre_reprises_cloud,
            "statut_local": trajet_local["statut"],
            "date_fin": trajet_local["date_fin"],
            "nombre_images_declare": trajet_local["nombre_images"],
            **bilan_video
        }
    
    def actualiser_suivi(self, **valeurs):

        if self.suivi is not None:

            self.suivi.mettre_a_jour(**valeurs)



