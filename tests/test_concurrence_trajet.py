import os
import csv
import time
import argparse
import threading

from pathlib import Path
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import psycopg
from dotenv import load_dotenv


# Configuration

RACINE = Path(__file__).resolve().parent.parent

load_dotenv(RACINE / ".env")

URL = os.environ["SUPABASE_DB_URL"]

parser = argparse.ArgumentParser()

parser.add_argument("--essai", type=int, default=1)

args = parser.parse_args()


# Connexion PostgreSQL

def connexion():
    return psycopg.connect(
        URL,
        autocommit=True,
        connect_timeout=10
    )


# Simulation du conducteur authentifié

def authentifier(conn, conducteur_id):

    conn.execute(
        """
        SELECT set_config(
            'request.jwt.claim.sub', %s, true
        )
        """,
        (str(conducteur_id),)
    )

    conn.execute("SET LOCAL ROLE authenticated")

    conn.execute(
        "SET LOCAL statement_timeout = '15s'"
    )

    conn.execute(
        "SET LOCAL lock_timeout = '12s'"
    )


# Création des données de test

def preparer_trajet(admin, nombre_attendu):

    trajet_id = uuid4()

    with admin.transaction():

        conducteur_id, vehicule_id = admin.execute(
            """
            SELECT cv.conducteur_id, cv.vehicule_id
            FROM public.conducteur_vehicule cv
            JOIN auth.users u
                ON u.id = cv.conducteur_id
            WHERE u.email = %s
            LIMIT 1
            """,
            (os.environ["SUPABASE_EMAIL_C1"],)
        ).fetchone()

        admin.execute(
            """
            INSERT INTO public.trajet (
                id,
                conducteur_id,
                vehicule_id,
                date_debut
            )
            VALUES (
                %s, %s, %s,
                now() - INTERVAL '1 minute'
            )
            """,
            (trajet_id, conducteur_id, vehicule_id)
        )

        admin.execute(
            """
            INSERT INTO public.empreinte (
                trajet_id,
                numero_image,
                hash,
                date_capture
            )
            VALUES (%s, 0, %s, now())
            """,
            (trajet_id, "a" * 64)
        )

        admin.execute(
            """
            UPDATE public.trajet
            SET statut = 'synchronisation',
                nombre_images = %s,
                date_fin = now()
            WHERE id = %s
            """,
            (nombre_attendu, trajet_id)
        )

    return trajet_id, conducteur_id


# Actions concurrentes

def executer_action(conn, action, trajet_id):

    if action == "insertion":

        conn.execute(
            """
            INSERT INTO public.empreinte (
                trajet_id,
                numero_image,
                hash,
                date_capture
            )
            VALUES (%s, 1, %s, now())
            """,
            (trajet_id, "b" * 64)
        )

    elif action == "finalisation":

        conn.execute(
            "SELECT public.finaliser_trajet(%s)",
            (trajet_id,)
        )

    else:
        raise ValueError("Action inconnue")


# Exécution de la seconde transaction

def transaction_secondaire(
    conducteur_id,
    trajet_id,
    action,
    contexte,
    evenement
):

    with connexion() as conn:

        contexte["pid"] = conn.execute(
            "SELECT pg_backend_pid()"
        ).fetchone()[0]

        debut = time.monotonic()

        try:

            with conn.transaction():

                authentifier(conn, conducteur_id)

                debut = time.monotonic()

                evenement.set()

                executer_action(
                    conn,
                    action,
                    trajet_id
                )

            resultat = "ACCEPTEE"
            erreur = ""

        except psycopg.Error as exc:

            resultat = "REFUSEE"

            erreur = exc.diag.message_primary

        duree_ms = (
            time.monotonic() - debut
        ) * 1000

        return {
            "resultat": resultat,
            "erreur": erreur,
            "duree_ms": round(duree_ms, 2)
        }


# Vérification du verrou PostgreSQL

def attendre_blocage(admin, pid_a, pid_b):

    debut = time.monotonic()

    while time.monotonic() - debut < 5:

        bloqueurs = admin.execute(
            "SELECT pg_blocking_pids(%s)",
            (pid_b,)
        ).fetchone()[0]

        if pid_a in bloqueurs:
            return True

        time.sleep(0.1)

    return False


# Exécution d'un scénario

def tester_scenario(
    nom,
    action_a,
    action_b,
    nombre_attendu,
    resultat_attendu
):

    print(f"\n--- {nom} ---")

    with connexion() as admin:

        trajet_id, conducteur_id = preparer_trajet(
            admin,
            nombre_attendu
        )

        print("Trajet :", trajet_id)

        try:

            contexte = {}
            evenement = threading.Event()

            with ThreadPoolExecutor(max_workers=1) as pool:

                with connexion() as conn_a:

                    pid_a = conn_a.execute(
                        "SELECT pg_backend_pid()"
                    ).fetchone()[0]

                    with conn_a.transaction():

                        authentifier(conn_a, conducteur_id)

                        executer_action(
                            conn_a,
                            action_a,
                            trajet_id
                        )

                        print(
                            "Transaction A exécutée, "
                            "commit en attente."
                        )

                        future = pool.submit(
                            transaction_secondaire,
                            conducteur_id,
                            trajet_id,
                            action_b,
                            contexte,
                            evenement
                        )

                        if not evenement.wait(timeout=10):

                            raise RuntimeError(
                                "Transaction B non démarrée"
                            )

                        blocage = attendre_blocage(
                            admin,
                            pid_a,
                            contexte["pid"]
                        )

                        if not blocage:

                            raise RuntimeError(
                                "Blocage PostgreSQL non observé"
                            )

                        print("Blocage PostgreSQL confirmé")

                        # Maintien volontaire du verrou
                        time.sleep(2)

                    # Sortie de la transaction : COMMIT
                    print("Transaction A confirmée")

                resultat_b = future.result(timeout=20)

            # Vérification finale

            statut, nombre_images = admin.execute(
                """
                SELECT statut, nombre_images
                FROM public.trajet
                WHERE id = %s
                """,
                (trajet_id,)
            ).fetchone()

            nombre_empreintes = admin.execute(
                """
                SELECT COUNT(*)
                FROM public.empreinte
                WHERE trajet_id = %s
                """,
                (trajet_id,)
            ).fetchone()[0]

            valide = (
                blocage
                and resultat_b["resultat"] == resultat_attendu
                and statut == "termine"
                and nombre_images == nombre_attendu
                and nombre_empreintes == nombre_attendu
            )

            # Vérification de la raison du refus

            if resultat_attendu == "REFUSEE":

                valide = (
                    valide
                    and resultat_b["erreur"] ==
                    "Insertion interdite pour ce statut de trajet"
                )

            print("Transaction B :", resultat_b["resultat"])
            print("Erreur :", resultat_b["erreur"])
            print("Durée :", resultat_b["duree_ms"], "ms")
            print("Statut final :", statut)
            print("Empreintes :", nombre_empreintes)

            print(
                "TEST VALIDÉ"
                if valide
                else "TEST NON VALIDÉ"
            )

            return {
                "date_test": datetime.now(
                    timezone.utc
                ).isoformat(),
                "essai": args.essai,
                "scenario": nom,
                "trajet_id": str(trajet_id),
                "blocage_confirme": blocage,
                "resultat_attendu": resultat_attendu,
                "resultat_observe": resultat_b["resultat"],
                "erreur": resultat_b["erreur"],
                "duree_transaction_b_ms": resultat_b["duree_ms"],
                "statut_final": statut,
                "empreintes_attendues": nombre_attendu,
                "empreintes_presentes": nombre_empreintes,
                "valide": valide
            }

        finally:

            # Nettoyage des seules données expérimentales
            admin.execute(
                "DELETE FROM public.trajet WHERE id = %s",
                (trajet_id,)
            )

            print("Données de test supprimées")


# Scénarios

scenarios = [
    (
        "Insertion avant finalisation",
        "insertion",
        "finalisation",
        2,
        "ACCEPTEE"
    ),
    (
        "Finalisation avant insertion",
        "finalisation",
        "insertion",
        1,
        "REFUSEE"
    ),
    (
        "Double finalisation",
        "finalisation",
        "finalisation",
        1,
        "ACCEPTEE"
    )
]


# Exécution des tests

resultats = []

for scenario in scenarios:

    resultat = tester_scenario(*scenario)

    resultats.append(resultat)


# Sauvegarde des résultats

dossier = (
    RACINE / "tests" / "resultats" / "cycle_vie"
)

dossier.mkdir(parents=True, exist_ok=True)

fichier_csv = dossier / "comparaison_concurrence.csv"

entete = (
    not fichier_csv.exists()
    or fichier_csv.stat().st_size == 0
)

with open(
    fichier_csv,
    "a",
    newline="",
    encoding="utf-8"
) as fichier:

    writer = csv.DictWriter(
        fichier,
        fieldnames=resultats[0].keys(),
        delimiter=";"
    )

    if entete:
        writer.writeheader()

    writer.writerows(resultats)


# Bilan

nombre_valides = sum(
    resultat["valide"]
    for resultat in resultats
)

print("\n--- BILAN ---")

print(
    f"Scénarios validés : "
    f"{nombre_valides}/{len(resultats)}"
)

print("Résultats enregistrés dans :", fichier_csv)

if nombre_valides != len(resultats):
    raise SystemExit(1)