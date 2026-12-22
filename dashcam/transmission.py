from dashcam.configuration import INTERVALLE_ENVOI
from dashcam.stockage_local import StockageLocal


class ErreurTransmission(Exception):
    pass


class Transmission:

    def __init__(self, chemin_bdd, cloud):

        self.chemin_bdd = chemin_bdd
        self.cloud = cloud

        self.empreintes_confirmees = 0
        self.nombre_lots = 0
        self.nombre_echecs = 0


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
            self.cloud.envoyer_lot(lot)

            # Relecture du lot transmis
            distantes = self.cloud.relire_lot(
                trajet_id,
                numeros
            )

            # Vérification de la conformité
            self.cloud.verifier_lot(lot, distantes)

        except Exception as erreur:

            self.nombre_echecs += 1

            raise ErreurTransmission(
                str(erreur)
            ) from erreur

        # Suppression uniquement après vérification
        stockage.supprimer_lot(lot)

        self.empreintes_confirmees += len(lot)
        self.nombre_lots += 1

        return len(lot)


    def executer(self, lecture_terminee, arret_transmission):

        # Connexion SQLite propre au thread
        stockage = StockageLocal(self.chemin_bdd)

        try:

            while not arret_transmission.is_set():

                try:

                    nombre = self.transmettre_lot(stockage)

                    if nombre > 0:

                        print(
                            f"Lot confirmé : {nombre} empreintes | "
                            f"File restante : {stockage.compter()}",
                            flush=True
                        )

                    elif lecture_terminee.is_set():

                        break

                except ErreurTransmission as erreur:

                    print(
                        f"ÉCHEC DE TRANSMISSION : {erreur}",
                        flush=True
                    )

                    print(
                        "Empreintes conservées localement.",
                        flush=True
                    )

                arret_transmission.wait(INTERVALLE_ENVOI)

        finally:

            stockage.fermer()