from uuid import uuid4
from datetime import datetime, timezone


class StockageCloud:

    def __init__(self, supabase):

        self.supabase = supabase


    def recuperer_vehicules(self):

        resultat = (
            self.supabase.table("vehicule")
            .select("*")
            .execute()
        )

        return resultat.data


    def creer_trajet(self, conducteur_id, vehicule_id):

        trajet_id = str(uuid4())

        trajet = {
            "id": trajet_id,
            "conducteur_id": conducteur_id,
            "vehicule_id": vehicule_id,
            "date_debut": datetime.now(timezone.utc).isoformat()
        }

        self.supabase.table("trajet").insert(trajet).execute()

        return trajet_id


    def envoyer_lot(self, lot):

        if not lot:
            return

        self.supabase.table("empreinte").upsert(
            lot,
            on_conflict="trajet_id,numero_image",
            ignore_duplicates=True
        ).execute()


    def relire_lot(self, trajet_id, numeros):

        if not numeros:
            return []

        resultat = (
            self.supabase.table("empreinte")
            .select(
                "id, trajet_id, numero_image, hash, date_capture"
            )
            .eq("trajet_id", trajet_id)
            .in_("numero_image", numeros)
            .order("numero_image")
            .execute()
        )

        return resultat.data


    def verifier_lot(self, lot, empreintes_distantes):

        distantes = {
            ligne["numero_image"]: ligne
            for ligne in empreintes_distantes
        }

        if len(empreintes_distantes) != len(lot):
            raise ValueError("Nombre d'empreintes incorrect.")

        for locale in lot:

            distante = distantes.get(
                locale["numero_image"]
            )

            if distante is None:
                raise ValueError("Empreinte distante manquante.")

            for champ in [
                "id",
                "trajet_id",
                "numero_image",
                "hash"
            ]:

                if locale[champ] != distante[champ]:
                    raise ValueError(
                        f"Différence détectée : {champ}"
                    )

            if (
                datetime.fromisoformat(locale["date_capture"])
                != datetime.fromisoformat(distante["date_capture"])
            ):
                raise ValueError("Date de capture différente.")

        return True

    def recuperer_empreintes(self, trajet_id):

        empreintes = []
        taille_page = 500
        debut = 0

        while True:

            resultat = (
                self.supabase.table("empreinte")
                .select("numero_image, hash")
                .eq("trajet_id", trajet_id)
                .order("numero_image")
                .range(debut, debut + taille_page - 1)
                .execute()
            )

            page = resultat.data

            empreintes.extend(page)

            if len(page) < taille_page:
                break

            debut += taille_page

        return empreintes

    def terminer_acquisition(
        self,
        trajet_id,
        date_fin,
        nombre_images
    ):

        self.supabase.rpc(
            "terminer_acquisition",
            {
                "p_trajet_id": trajet_id,
                "p_date_fin": date_fin,
                "p_nombre_images": nombre_images
            }
        ).execute()


    def finaliser_trajet(self, trajet_id):

        self.supabase.rpc(
            "finaliser_trajet",
            {
                "p_trajet_id": trajet_id
            }
        ).execute()


    def recuperer_trajet(self, trajet_id):

        resultat = (
            self.supabase.table("trajet")
            .select("*")
            .eq("id", trajet_id)
            .single()
            .execute()
        )

        return resultat.data