
import time
import re

from datetime import datetime, timezone

from dashcam.acquisition import AcquisitionVideo
from dashcam.hachage import calculer_empreinte
from dashcam.stockage_cloud import StockageCloud
from collections import Counter
from dashcam.alignement import analyser_alignement


class Decodeur:

    def __init__(self, supabase):

        self.cloud = StockageCloud(supabase)


    def recuperer_reference(self, trajet_id):

        trajet = self.cloud.recuperer_trajet(trajet_id)

        if trajet is None:
            raise ValueError("Trajet introuvable.")

        if trajet["statut"] != "termine":
            raise ValueError("Le trajet n'est pas finalisé.")

        if not trajet["date_expiration"]:
            raise ValueError("Date d'expiration absente.")

        date_expiration = datetime.fromisoformat(
            trajet["date_expiration"]
        )

        if date_expiration <= datetime.now(timezone.utc):
            raise ValueError("Le trajet est expiré.")

        nombre_attendu = trajet["nombre_images"]

        if not isinstance(nombre_attendu, int) or nombre_attendu <= 0:
            raise ValueError("Nombre d'images invalide.")

        empreintes = self.cloud.recuperer_empreintes(trajet_id)

        # Vérification de la complétude
        if len(empreintes) != nombre_attendu:

            raise ValueError(
                "Référence incomplète."
            )

        # Vérification de la continuité et du format SHA-256
        for numero, empreinte in enumerate(empreintes):

            if empreinte["numero_image"] != numero:

                raise ValueError(
                    "Séquence de référence invalide."
                )

            if not re.fullmatch(
                r"[0-9a-f]{64}",
                empreinte["hash"]
            ):

                raise ValueError(
                    "Empreinte de référence invalide."
                )

        return trajet, empreintes


    def verifier_video(
        self,
        trajet_id,
        chemin_video,
        inclure_empreintes=False,
        avec_alignement=True
    ):

        debut_total = time.monotonic()

        # Récupération de la référence cloud
        try:

            trajet, empreintes = self.recuperer_reference(
                trajet_id
            )

        except Exception as erreur:

            return {
                "trajet_id": trajet_id,
                "verdict": "VERIFICATION IMPOSSIBLE",
                "motif": str(erreur)
            }

        duree_recuperation = (
            time.monotonic() - debut_total
        )

        nombre_attendu = trajet["nombre_images"]

        numero_image = 0

        conformes = 0
        divergences = []
        supplementaires = []

        # Conservation facultative des empreintes
        empreintes_video = []

        debut_analyse = time.monotonic()

        # Lecture et comparaison des images
        try:

            acquisition = AcquisitionVideo(chemin_video)

            try:

                while True:

                    image = acquisition.lire_image()

                    if image is None:
                        break

                    hash_image = calculer_empreinte(image)

                    # Conservation pour l'alignement
                    if inclure_empreintes or avec_alignement:

                        empreintes_video.append(hash_image)

                    if numero_image >= nombre_attendu:

                        supplementaires.append(numero_image)

                    elif hash_image == empreintes[numero_image]["hash"]:

                        conformes += 1

                    else:

                        divergences.append(numero_image)

                    numero_image += 1

                    if numero_image % 100 == 0:

                        print(
                            "Images vérifiées :",
                            numero_image,
                            flush=True
                        )

                if numero_image == 0:

                    raise RuntimeError(
                        "Aucune image décodée."
                    )

                if (
                    acquisition.nombre_images > 0
                    and numero_image != acquisition.nombre_images
                ):

                    raise RuntimeError(
                        "Lecture vidéo incomplète."
                    )

            finally:

                acquisition.fermer()

        except Exception as erreur:

            return {
                "trajet_id": trajet_id,
                "verdict": "VERIFICATION IMPOSSIBLE",
                "motif": str(erreur)
            }

        duree_analyse = time.monotonic() - debut_analyse

        # Positions de référence sans image correspondante
        manquantes = list(
            range(numero_image, nombre_attendu)
        )

        # Détermination du verdict
        if (
            numero_image == nombre_attendu
            and conformes == nombre_attendu
            and not divergences
            and not manquantes
            and not supplementaires
        ):

            verdict = "CONFORME"

        else:

            verdict = "NON CONFORME"

        # Diagnostic complémentaire par alignement
        diagnostic_alignement = None

        if avec_alignement:

            hashs_reference = [
                empreinte["hash"]
                for empreinte in empreintes
            ]

            debut_alignement = time.perf_counter()

            diagnostic_alignement = analyser_alignement(
                hashs_reference,
                empreintes_video
            )

            compteur_reference = Counter(hashs_reference)

            compteur_video = Counter(empreintes_video)

            nombre_correspondances = sum(
                operation["fin_reference"]
                - operation["debut_reference"]
                for operation in diagnostic_alignement["operations"]
                if operation["operation"] == "equal"
            )

            diagnostic_alignement["correspondances_ordonnees"] = (
                nombre_correspondances
            )

            diagnostic_alignement["correspondances_recuperees"] = (
                nombre_correspondances - conformes
            )

            diagnostic_alignement["empreintes_absentes"] = sum(
                (compteur_reference - compteur_video).values()
            )

            diagnostic_alignement["empreintes_ajoutees"] = sum(
                (compteur_video - compteur_reference).values()
            )

            diagnostic_alignement["duree_alignement_ms"] = round(
                (time.perf_counter() - debut_alignement) * 1000,
                3
            )

        duree_totale = time.monotonic() - debut_total

        resultats = {
            "trajet_id": trajet_id,
            "verdict": verdict,
            "images_attendues": nombre_attendu,
            "images_analysees": numero_image,
            "images_conformes": conformes,
            "nombre_divergences": len(divergences),
            "nombre_manquantes": len(manquantes),
            "nombre_supplementaires": len(supplementaires),
            "positions_divergentes": divergences,
            "positions_manquantes": manquantes,
            "positions_supplementaires": supplementaires,
            "taux_conformite": round(
                conformes / nombre_attendu * 100, 2
            ),
            "duree_recuperation_s": round(
                duree_recuperation, 3
            ),
            "duree_analyse_s": round(
                duree_analyse, 3
            ),
            "duree_totale_s": round(
                duree_totale, 3
            ),
            "fps_effectifs": round(
                numero_image / duree_analyse, 2
            ) if duree_analyse > 0 else 0
        }

        # Ajout facultatif des empreintes au résultat
        if inclure_empreintes:

            resultats["empreintes_video"] = empreintes_video

        if avec_alignement:

            resultats["alignement"] = diagnostic_alignement

        return resultats
