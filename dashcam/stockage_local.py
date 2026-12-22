import sqlite3

from pathlib import Path
from dashcam.configuration import TAILLE_LOT_MAX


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