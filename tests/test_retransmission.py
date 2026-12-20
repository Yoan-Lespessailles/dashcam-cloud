import os
import sqlite3
import hashlib

from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
from tempfile import mkdtemp
from dotenv import load_dotenv
from supabase import create_client


# Configuration
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

VEHICULE_ID = "e2d74c7f-5948-470f-b3c3-1a09cf12933c"

trajet_id = str(uuid4())

# Création de la base locale
dossier = Path(mkdtemp(prefix="dashcam_"))
chemin_bdd = dossier / "empreintes_locales.db"

print("Base SQLite :", chemin_bdd)

connexion = sqlite3.connect(chemin_bdd)
connexion.row_factory = sqlite3.Row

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

# Génération des trois empreintes de test
for numero_image in range(3):

    connexion.execute("""
        INSERT INTO empreinte_en_attente
        (id, trajet_id, numero_image, hash, date_capture)
        VALUES (?, ?, ?, ?, ?)
    """, (
        str(uuid4()),
        trajet_id,
        numero_image,
        hashlib.sha256(
            f"image_{numero_image}".encode()
        ).hexdigest(),
        datetime.now(timezone.utc).isoformat()
    ))

connexion.commit()

# Lecture des empreintes en attente
lot = [
    dict(ligne)
    for ligne in connexion.execute("""
        SELECT * FROM empreinte_en_attente
        ORDER BY numero_image
    """).fetchall()
]

print("Empreintes en attente :", len(lot))

try:

    # Connexion à Supabase
    supabase = create_client(
        os.environ["SUPABASE_URL"],
        os.environ["SUPABASE_KEY"]
    )

    auth = supabase.auth.sign_in_with_password({
        "email": os.environ["SUPABASE_EMAIL_C1"],
        "password": os.environ["SUPABASE_PASSWORD_C1"]
    })

    print("Compte connecté :", auth.user.email)

    # Création du trajet dans le cloud
    supabase.table("trajet").insert({
        "id": trajet_id,
        "conducteur_id": auth.user.id,
        "vehicule_id": VEHICULE_ID,
        "date_debut": lot[0]["date_capture"]
    }).execute()

    print("Trajet créé :", trajet_id)

    # Simulation d'un premier échec de transmission
    print("\n--- Première tentative ---")

    try:

        raise ConnectionError("Coupure réseau simulée")

    except ConnectionError as erreur:

        print("Échec de transmission :", erreur)

    # Vérification de la conservation des empreintes
    empreintes_en_attente = [
        dict(ligne)
        for ligne in connexion.execute("""
            SELECT * FROM empreinte_en_attente
            ORDER BY numero_image
        """).fetchall()
    ]

    print("Empreintes conservées dans SQLite :",
        len(empreintes_en_attente))

    assert empreintes_en_attente == lot, \
        "Des empreintes ont été perdues ou modifiées"

    print("TEST DE CONSERVATION VALIDÉ")

    # Vérification de l'absence d'envoi
    resultat = (
        supabase.table("empreinte")
        .select("id", count="exact")
        .eq("trajet_id", trajet_id)
        .execute()
    )

    print("Empreintes présentes dans Supabase :",
        resultat.count)

    assert resultat.count == 0

    # Nouvelle tentative avec les mêmes empreintes
    print("\n--- Deuxième tentative ---")

    supabase.table("empreinte").insert(
        empreintes_en_attente
    ).execute()

    print("Lot retransmis à Supabase.")

    # Relecture des empreintes dans le cloud
    resultat = (
        supabase.table("empreinte")
        .select("id, trajet_id, numero_image, hash, date_capture")
        .eq("trajet_id", trajet_id)
        .order("numero_image")
        .execute()
    )

    empreintes_cloud = resultat.data

    print("Empreintes présentes dans le cloud :",
          len(empreintes_cloud))

    # Vérification du nombre d'empreintes
    assert len(empreintes_cloud) == len(lot), \
        "Nombre d'empreintes incorrect"

    # Vérification du contenu
    for locale, distante in zip(lot, empreintes_cloud):

        for champ in ["id", "trajet_id", "numero_image", "hash"]:

            assert locale[champ] == distante[champ], \
                f"Différence détectée : {champ}"

        assert (
            datetime.fromisoformat(locale["date_capture"])
            == datetime.fromisoformat(distante["date_capture"])
        ), "Date de capture différente"

    print("Conformité des empreintes : VALIDÉE")

    # Suppression des empreintes confirmées
    connexion.executemany("""
        DELETE FROM empreinte_en_attente
        WHERE id = ?
    """, [(empreinte["id"],) for empreinte in lot])

    connexion.commit()

    nombre_restant = connexion.execute("""
        SELECT COUNT(*) FROM empreinte_en_attente
    """).fetchone()[0]

    print("Empreintes restantes dans SQLite :", nombre_restant)

    assert nombre_restant == 0, \
        "La file locale devrait être vide"

    print("TEST DE RETRANSMISSION VALIDÉ")

except Exception as erreur:

    print("Erreur :", erreur)
    print("Base locale conservée :", chemin_bdd)

    raise

finally:

    connexion.close()