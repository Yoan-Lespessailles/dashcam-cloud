import sqlite3

from pathlib import Path
from dashcam.configuration import TAILLE_LOT_MAX
from datetime import datetime

class StockageLocal:

    def __init__(self, chemin_bdd):

        self.chemin_bdd = Path(chemin_bdd)

        self.chemin_bdd.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.bdd = sqlite3.connect(self.chemin_bdd)

        self.bdd.row_factory = sqlite3.Row

        self.bdd.execute("PRAGMA journal_mode=WAL")
        self.bdd.execute("PRAGMA synchronous=FULL")

        self.initialiser()


    def initialiser(self):

        with self.bdd:

            self.bdd.execute("""
                CREATE TABLE IF NOT EXISTS empreinte_en_attente (
                    id TEXT PRIMARY KEY,
                    trajet_id TEXT NOT NULL,
                    numero_image INTEGER NOT NULL,
                    hash TEXT NOT NULL,
                    date_capture TEXT NOT NULL,
                    UNIQUE (trajet_id, numero_image)
                )
            """)

            self.bdd.execute("""
                CREATE TABLE IF NOT EXISTS metadonnees_trajet (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    trajet_id TEXT NOT NULL UNIQUE,
                    conducteur_id TEXT NOT NULL,
                    vehicule_id TEXT NOT NULL,
                    date_fin TEXT,
                    nombre_images INTEGER,
                    statut TEXT NOT NULL DEFAULT 'en_cours',

                    CHECK (
                        statut IN (
                            'en_cours',
                            'fin_acquisition',
                            'synchronisation',
                            'termine'
                        )
                    ),

                    CHECK (
                        (
                            statut = 'en_cours'
                            AND date_fin IS NULL
                            AND nombre_images IS NULL
                        )
                        OR
                        (
                            statut <> 'en_cours'
                            AND date_fin IS NOT NULL
                            AND nombre_images IS NOT NULL
                            AND nombre_images > 0
                        )
                    )
                )
            """)


    def enregistrer(self, empreinte):

        with self.bdd:

            self.bdd.execute("""
                INSERT INTO empreinte_en_attente
                (id, trajet_id, numero_image, hash, date_capture)
                VALUES (?, ?, ?, ?, ?)
            """, empreinte)


    def lire_lot(self, taille_max=TAILLE_LOT_MAX):

        return [
            dict(ligne)
            for ligne in self.bdd.execute("""
                SELECT *
                FROM empreinte_en_attente
                ORDER BY numero_image
                LIMIT ?
            """, (taille_max,)).fetchall()
        ]


    def supprimer_lot(self, lot):

        with self.bdd:

            self.bdd.executemany("""
                DELETE FROM empreinte_en_attente
                WHERE id = ?
            """, [
                (empreinte["id"],)
                for empreinte in lot
            ])


    def compter(self):

        return self.bdd.execute("""
            SELECT COUNT(*)
            FROM empreinte_en_attente
        """).fetchone()[0]


    def verifier_integrite(self):

        return self.bdd.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"


    def fermer(self):

        self.bdd.close()
    
    
    def initialiser_trajet(
        self,
        trajet_id,
        conducteur_id,
        vehicule_id
    ):

        with self.bdd:

            self.bdd.execute("""
                INSERT INTO metadonnees_trajet (
                    id,
                    trajet_id,
                    conducteur_id,
                    vehicule_id
                )
                VALUES (1, ?, ?, ?)
                ON CONFLICT(id) DO NOTHING
            """, (
                trajet_id,
                conducteur_id,
                vehicule_id
            ))

            trajet = self.recuperer_trajet()

            if (
                trajet["trajet_id"] != trajet_id
                or trajet["conducteur_id"] != conducteur_id
                or trajet["vehicule_id"] != vehicule_id
            ):
                raise ValueError(
                    "La base appartient à un autre trajet."
                )
    
    def recuperer_trajet(self):

        ligne = self.bdd.execute("""
            SELECT *
            FROM metadonnees_trajet
            WHERE id = 1
        """).fetchone()

        return dict(ligne) if ligne is not None else None

    def enregistrer_fin_acquisition(
        self,
        date_fin,
        nombre_images
    ):

        if nombre_images <= 0:
            raise ValueError("Nombre d'images invalide.")

        if datetime.fromisoformat(date_fin).utcoffset() is None:
            raise ValueError("Horodatage sans fuseau horaire.")

        with self.bdd:

            trajet = self.recuperer_trajet()

            if trajet is None:
                raise ValueError("Trajet local introuvable.")

            if trajet["statut"] != "en_cours":

                if (
                    trajet["date_fin"] == date_fin
                    and trajet["nombre_images"] == nombre_images
                ):
                    return

                raise ValueError(
                    "Les métadonnées de fin sont déjà enregistrées."
                )

            self.bdd.execute("""
                UPDATE metadonnees_trajet
                SET date_fin = ?,
                    nombre_images = ?,
                    statut = 'fin_acquisition'
                WHERE id = 1
            """, (
                date_fin,
                nombre_images
            ))
    
    def marquer_synchronisation(self):

        with self.bdd:

            trajet = self.recuperer_trajet()

            if trajet is None:
                raise ValueError("Trajet local introuvable.")

            if trajet["statut"] in (
                "synchronisation",
                "termine"
            ):
                return

            if trajet["statut"] != "fin_acquisition":
                raise ValueError("Transition interdite.")

            self.bdd.execute("""
                UPDATE metadonnees_trajet
                SET statut = 'synchronisation'
                WHERE id = 1
            """)

    def marquer_trajet_termine(self):

        with self.bdd:

            trajet = self.recuperer_trajet()

            if trajet is None:
                raise ValueError("Trajet local introuvable.")

            if trajet["statut"] == "termine":
                return

            if trajet["statut"] != "synchronisation":
                raise ValueError("Transition interdite.")

            if self.compter() != 0:
                raise ValueError(
                    "Des empreintes restent en attente."
                )

            self.bdd.execute("""
                UPDATE metadonnees_trajet
                SET statut = 'termine'
                WHERE id = 1
            """)