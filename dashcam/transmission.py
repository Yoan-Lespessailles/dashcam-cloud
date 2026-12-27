from dashcam.configuration import INTERVALLE_ENVOI
from dashcam.stockage_local import StockageLocal


class ErreurTransmission(Exception):
    pass


class Transmission:

    def __init__(self, chemin_bdd, cloud, suivi=None, coupure_simulee=None,
                 empreintes_confirmees_initiales=0):

        self.chemin_bdd = chemin_bdd
        self.cloud = cloud
        self.suivi = suivi
        self.coupure_simulee = coupure_simulee
        self.etat_cloud = "non_verifie"
        self.nombre_reprises_cloud = 0

        self.empreintes_confirmees_initiales = empreintes_confirmees_initiales
        self.empreintes_confirmees = 0
        self.nombre_lots = 0
        self.nombre_echecs = 0
        self.nombre_echecs_rpc = 0

    def verifier_coupure_simulee(self):

        # Injection de panne réservée aux tests, avant un appel distant.
        if self.coupure_simulee is not None and self.coupure_simulee.is_set():
            raise ConnectionError("Indisponibilité cloud simulée.")

    def signaler_echec(self):

        self.etat_cloud = "indisponible"
        self.actualiser_suivi()

    def signaler_succes(self):

        if self.etat_cloud == "indisponible":
            self.nombre_reprises_cloud += 1

        self.etat_cloud = "disponible"
        self.actualiser_suivi()

    def transmettre_lot(self, stockage):

        lot = stockage.lire_lot()

        if not lot:
            return 0

        trajet_id = lot[0]["trajet_id"]

        numeros = [
            empreinte["numero_image"]
            for empreinte in lot
        ]

        try:

            # Envoi vers Supabase
            self.verifier_coupure_simulee()
            self.cloud.envoyer_lot(lot)

            # Relecture du lot transmis
            self.verifier_coupure_simulee()
            distantes = self.cloud.relire_lot(
                trajet_id,
                numeros
            )

            # Vérification de la conformité
            self.cloud.verifier_lot(lot, distantes)

        except Exception as erreur:

            self.nombre_echecs += 1

            self.signaler_echec()

            raise ErreurTransmission(
                str(erreur)
            ) from erreur

        # Suppression uniquement après vérification
        stockage.supprimer_lot(lot)

        self.empreintes_confirmees += len(lot)
        self.nombre_lots += 1

        self.signaler_succes()

        return len(lot)

    def synchroniser_cycle_vie(self, stockage):

        trajet = stockage.recuperer_trajet()

        if trajet is None:
            return False

        trajet_id = trajet["trajet_id"]

        # Déclaration de la fin d'acquisition
        if trajet["statut"] == "fin_acquisition":

            try:

                self.verifier_coupure_simulee()
                self.cloud.terminer_acquisition(
                    trajet_id,
                    trajet["date_fin"],
                    trajet["nombre_images"]
                )

            except Exception as erreur:

                self.nombre_echecs_rpc += 1

                self.signaler_echec()

                raise ErreurTransmission(
                    f"RPC terminer_acquisition : {erreur}"
                ) from erreur

            stockage.marquer_synchronisation()
            self.signaler_succes()

            print(
                "Fin d'acquisition confirmée par Supabase.",
                flush=True
            )

            trajet = stockage.recuperer_trajet()

        # Finalisation uniquement si la file est vide
        if (
            trajet["statut"] == "synchronisation"
            and stockage.compter() == 0
        ):

            try:

                self.verifier_coupure_simulee()
                self.cloud.finaliser_trajet(trajet_id)

            except Exception as erreur:

                self.nombre_echecs_rpc += 1

                self.signaler_echec()

                raise ErreurTransmission(
                    f"RPC finaliser_trajet : {erreur}"
                ) from erreur

            stockage.marquer_trajet_termine()
            self.signaler_succes()

            print(
                "Finalisation du trajet confirmée par Supabase.",
                flush=True
            )

            return True

        return trajet["statut"] == "termine"

    def executer(self, lecture_terminee, arret_transmission):

        # Connexion SQLite propre au thread
        stockage = StockageLocal(self.chemin_bdd)

        try:

            while not arret_transmission.is_set():

                try:

                    # Vérification du cycle de vie
                    if lecture_terminee.is_set():

                        if self.synchroniser_cycle_vie(stockage):
                            break

                    # Transmission des empreintes
                    nombre = self.transmettre_lot(stockage)

                    if nombre > 0:

                        print(
                            f"Lot confirmé : {nombre} empreintes | "
                            f"File restante : {stockage.compter()}",
                            flush=True
                        )

                    # Vérification après transmission du lot
                    if lecture_terminee.is_set():

                        if self.synchroniser_cycle_vie(stockage):
                            break

                        # Compatibilité avec les anciens tests
                        if (
                            stockage.recuperer_trajet() is None
                            and stockage.compter() == 0
                        ):
                            break

                except ErreurTransmission as erreur:

                    print(
                        f"ÉCHEC DE TRANSMISSION : {erreur}",
                        flush=True
                    )

                    print(
                        "Données conservées localement.",
                        flush=True
                    )

                arret_transmission.wait(INTERVALLE_ENVOI)

        finally:

            stockage.fermer()

    def actualiser_suivi(self):

        if self.suivi is not None:

            self.suivi.mettre_a_jour(
                empreintes_confirmees=(self.empreintes_confirmees_initiales
                                       + self.empreintes_confirmees),
                nombre_lots=self.nombre_lots,
                nombre_echecs=self.nombre_echecs,
                nombre_echecs_rpc=self.nombre_echecs_rpc,
                etat_cloud=self.etat_cloud,
                nombre_reprises_cloud=self.nombre_reprises_cloud
            )

