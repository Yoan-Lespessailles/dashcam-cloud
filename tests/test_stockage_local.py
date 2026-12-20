import sqlite3
import hashlib

from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
from tempfile import TemporaryDirectory


with TemporaryDirectory() as dossier:

    chemin_bdd = Path(dossier) / "empreintes_locales.db"

    # Connexion à la base SQLite
    connexion = sqlite3.connect(chemin_bdd)

    # Création de la table
    connexion.execute("""
        CREATE TABLE empreinte_en_attente (
            id TEXT PRIMARY KEY,
            trajet_id TEXT NOT NULL,
            numero_image INTEGER NOT NULL,
            hash TEXT NOT NULL,
            date_capture TEXT NOT NULL,
            UNIQUE (trajet_id, numero_image)
        )
    """)

    trajet_id = str(uuid4())
    empreintes = []

    # Génération de trois empreintes de test
    for numero_image in range(3):

        empreinte = (
            str(uuid4()),
            trajet_id,
            numero_image,
            hashlib.sha256(
                f"image_{numero_image}".encode()
            ).hexdigest(),
            datetime.now(timezone.utc).isoformat()
        )

        empreintes.append(empreinte)

    # Écriture des empreintes
    connexion.executemany("""
        INSERT INTO empreinte_en_attente
        (id, trajet_id, numero_image, hash, date_capture)
        VALUES (?, ?, ?, ?, ?)
    """, empreintes)

    connexion.commit()

    nombre = connexion.execute("""
        SELECT COUNT(*) FROM empreinte_en_attente
    """).fetchone()[0]

    print("Empreintes enregistrées :", nombre)

    assert nombre == 3, "Nombre d'empreintes incorrect"

    print("TEST D'ÉCRITURE VALIDÉ")

    # Fermeture de la base
    connexion.close()

    print("\nBase SQLite fermée.")

    # Réouverture de la base
    connexion = sqlite3.connect(chemin_bdd)

    print("Base SQLite réouverte.")

    empreintes_recuperees = connexion.execute("""
        SELECT id, trajet_id, numero_image, hash, date_capture
        FROM empreinte_en_attente
        ORDER BY numero_image
    """).fetchall()

    connexion.close()

    print("Empreintes récupérées :", len(empreintes_recuperees))

    # Vérification de l'intégralité des données
    assert empreintes == empreintes_recuperees, \
        "Les données récupérées sont différentes"

    print("TEST DE PERSISTANCE VALIDÉ")