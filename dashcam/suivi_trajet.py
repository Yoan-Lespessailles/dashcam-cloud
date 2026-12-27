from threading import Lock


class SuiviTrajet:

    def __init__(self):

        self.verrou = Lock()

        self.etat = {
            "trajet_id": None,
            "statut": "preparation",
            "source": None,
            "cadence": None,
            "images_attendues": 0,
            "empreintes_traitees": 0,
            "empreintes_confirmees": 0,
            "nombre_lots": 0,
            "nombre_echecs": 0,
            "nombre_echecs_rpc": 0,
            "etat_cloud": "non_verifie",
            "nombre_reprises_cloud": 0,
            "erreur": None
        }


    def mettre_a_jour(self, **valeurs):

        with self.verrou:

            inconnues = valeurs.keys() - self.etat.keys()

            if inconnues:

                raise ValueError(
                    f"Indicateurs inconnus : {inconnues}"
                )

            self.etat.update(valeurs)


    def lire(self):

        with self.verrou:

            etat = self.etat.copy()

        etat["empreintes_non_confirmees"] = (
            etat["empreintes_traitees"]
            - etat["empreintes_confirmees"]
        )

        return etat
