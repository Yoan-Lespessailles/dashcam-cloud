import os
import re
import sqlite3
import argparse

from pathlib import Path
from datetime import datetime
from uuid import UUID
from dotenv import load_dotenv
from supabase import create_client
from supabase.client import ClientOptions


# Configuration
DOSSIER_TESTS = Path(__file__).resolve().parent

load_dotenv(DOSSIER_TESTS.parent / ".env")

TAILLE_LOT_MAX = 250

parser = argparse.ArgumentParser()

parser.add_argument(
    "--journal",
    required=True,
    type=Path,
    help="Journal de la simulation interrompue"
)

args = parser.parse_args()


# Identification du trajet interrompu
journal = args.journal.read_text(encoding="utf-8")

correspondance = re.search(
    r"Trajet créé : ([0-9a-fA-F-]+)",
    journal
)

if not correspondance:
    raise RuntimeError("Trajet introuvable dans le journal.")

trajet_id = str(UUID(correspondance.group(1)))

chemin_bdd = (
    DOSSIER_TESTS
    / "stockage_local"
    / f"{trajet_id}.db"
)

print("Trajet interrompu :", trajet_id)
print("Base SQLite :", chemin_bdd)


# Dernier nombre d'images traitées indiqué dans le journal
captures = re.findall(
    r"Images traitées : (\d+)",
    journal
)

minimum_attendu = max(map(int, captures), default=0)

print("Nombre minimal d'empreintes attendues :", minimum_attendu)


# Connexion à Supabase
supabase = create_client(
    os.environ["SUPABASE_URL"],
    os.environ["SUPABASE_KEY"],
    options=ClientOptions(
        postgrest_client_timeout=3
    )
)

auth = supabase.auth.sign_in_with_password({
    "email": os.environ["SUPABASE_EMAIL_C1"],
    "password": os.environ["SUPABASE_PASSWORD_C1"]
})

print("Compte connecté :", auth.user.email)


# Lecture des empreintes distantes avec pagination
def lire_empreintes_distantes():

    empreintes = []
    position = 0

    while True:

        resultat = (
            supabase.table("empreinte")
            .select(
                "id, trajet_id, numero_image, hash, date_capture"
            )
            .eq("trajet_id", trajet_id)
            .order("numero_image")
            .range(position, position + 499)
            .execute()
        )

        empreintes.extend(resultat.data)

        if len(resultat.data) < 500:
            break

        position += 500

    return empreintes


# Comparaison de deux empreintes
def empreintes_identiques(a, b):

    return (
        all(
            a[champ] == b[champ]
            for champ in [
                "id",
                "trajet_id",
                "numero_image",
                "hash"
            ]
        )
        and datetime.fromisoformat(a["date_capture"])
        == datetime.fromisoformat(b["date_capture"])
    )


# Ouverture de la base existante
# mode=rw interdit la création d'une nouvelle base vide
connexion = sqlite3.connect(
    chemin_bdd.as_uri() + "?mode=rw",
    uri=True
)

connexion.row_factory = sqlite3.Row
connexion.execute("PRAGMA synchronous=FULL")


try:

    # Vérification de l'intégrité de SQLite
    integrite = connexion.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0]

    print("\n--- Vérification de SQLite ---")
    print("Intégrité SQLite :", integrite)

    if integrite != "ok":
        raise RuntimeError("Base SQLite endommagée.")


    # État initial des deux bases
    locales = [
        dict(ligne)
        for ligne in connexion.execute("""
            SELECT *
            FROM empreinte_en_attente
            ORDER BY numero_image
        """).fetchall()
    ]

    distantes = lire_empreintes_distantes()

    print("\n--- État avant reprise ---")

    print("Empreintes en attente dans SQLite :", len(locales))
    print("Empreintes déjà dans Supabase :", len(distantes))

    if not locales:
        raise RuntimeError(
            "Aucune empreinte en attente : "
            "le scénario de reprise n'est pas démontré."
        )


    # Reconstitution de l'état attendu
    attendues = {
        ligne["numero_image"]: ligne
        for ligne in distantes
    }

    for ligne in locales:

        if ligne["trajet_id"] != trajet_id:
            raise RuntimeError("Trajet local incorrect.")

        numero = ligne["numero_image"]

        if numero in attendues:

            if not empreintes_identiques(
                ligne,
                attendues[numero]
            ):
                raise RuntimeError(
                    f"Conflit détecté pour l'image {numero}"
                )

        attendues[numero] = ligne


    # Vérification de la continuité avant reprise
    numeros_attendus = set(
        range(max(attendues) + 1)
    )

    if set(attendues) != numeros_attendus:
        raise RuntimeError(
            "Séquence initiale incomplète."
        )

    if len(attendues) < minimum_attendu:
        raise RuntimeError(
            "Des empreintes traitées sont manquantes."
        )

    print("Empreintes uniques à conserver :", len(attendues))
    print("Continuité avant reprise : VALIDÉE")


    # Retransmission des empreintes en attente
    print("\n--- Reprise des transmissions ---")

    nombre_recupere = 0
    nombre_lots = 0

    while True:

        lot = [
            dict(ligne)
            for ligne in connexion.execute("""
                SELECT *
                FROM empreinte_en_attente
                ORDER BY numero_image
                LIMIT ?
            """, (TAILLE_LOT_MAX,)).fetchall()
        ]

        if not lot:
            break

        supabase.table("empreinte").upsert(
            lot,
            on_conflict="trajet_id,numero_image",
            ignore_duplicates=True
        ).execute()

        numeros = [
            ligne["numero_image"]
            for ligne in lot
        ]

        resultat = (
            supabase.table("empreinte")
            .select(
                "id, trajet_id, numero_image, hash, date_capture"
            )
            .eq("trajet_id", trajet_id)
            .in_("numero_image", numeros)
            .execute()
        )

        recues = {
            ligne["numero_image"]: ligne
            for ligne in resultat.data
        }

        # Vérification avant suppression locale
        for ligne in lot:

            numero = ligne["numero_image"]

            if (
                numero not in recues
                or not empreintes_identiques(
                    ligne,
                    recues[numero]
                )
            ):
                raise RuntimeError(
                    f"Empreinte non conforme : image {numero}"
                )

        connexion.executemany("""
            DELETE FROM empreinte_en_attente
            WHERE id = ?
        """, [
            (ligne["id"],)
            for ligne in lot
        ])

        connexion.commit()

        nombre_recupere += len(lot)
        nombre_lots += 1

        print(
            f"Lot {nombre_lots} confirmé : "
            f"{len(lot)} empreintes"
        )


    # Vérification finale
    finales = lire_empreintes_distantes()

    finales_indexees = {
        ligne["numero_image"]: ligne
        for ligne in finales
    }

    restantes = connexion.execute("""
        SELECT COUNT(*)
        FROM empreinte_en_attente
    """).fetchone()[0]

    continuite = (
        set(finales_indexees) == set(attendues)
    )

    doublons = (
        len(finales) - len(finales_indexees)
    )

    conformite = (
        continuite
        and all(
            empreintes_identiques(
                ligne,
                finales_indexees[numero]
            )
            for numero, ligne in attendues.items()
        )
    )


    # Bilan
    print("\n--- Bilan du test de reprise ---")

    print("Trajet :", trajet_id)

    print("Intégrité SQLite :", integrite)

    print("Empreintes attendues :", len(attendues))
    print("Empreintes récupérées :", nombre_recupere)
    print("Nombre de lots :", nombre_lots)

    print("Empreintes finales dans Supabase :", len(finales))
    print("Empreintes restantes dans SQLite :", restantes)

    print("Doublons :", doublons)
    print("Continuité :", continuite)
    print("Conformité des empreintes :", conformite)

    if (
        len(finales) == len(attendues)
        and nombre_recupere == len(locales)
        and restantes == 0
        and doublons == 0
        and continuite
        and conformite
    ):
        print("TEST DE REPRISE VALIDÉ")

    else:
        raise RuntimeError("TEST DE REPRISE NON VALIDÉ")

finally:

    connexion.close()