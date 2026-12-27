import sqlite3

from contextlib import closing
from datetime import datetime

from dashcam.configuration import DOSSIER_STOCKAGE_LOCAL


# Inventaire des bases SQLite existantes
def recuperer_bases_locales():

    return {
        fichier.name
        for fichier in DOSSIER_STOCKAGE_LOCAL.glob("*.db")
        if fichier.is_file()
    }


# Vérification de l'absence de nouvelle base
def verifier_absence_nouvelle_base(bases_avant):

    bases_apres = recuperer_bases_locales()

    nouvelles = bases_apres - bases_avant

    assert not nouvelles, (
        f"Bases SQLite indésirables : {nouvelles}"
    )

    print("Aucune nouvelle base SQLite : VALIDÉ")


# Vérification indépendante de SQLite
def verifier_trajet_local(trajet_cloud):

    trajet_id = trajet_cloud["id"]

    chemin_bdd = (
        DOSSIER_STOCKAGE_LOCAL / f"{trajet_id}.db"
    )

    assert chemin_bdd.is_file(), (
        "Base SQLite du trajet introuvable."
    )

    print("Base SQLite :", chemin_bdd)

    # Ouverture en lecture seule
    with closing(
        sqlite3.connect(
            f"{chemin_bdd.resolve().as_uri()}?mode=ro",
            uri=True
        )
    ) as connexion:

        connexion.row_factory = sqlite3.Row

        # Vérification de l'intégrité
        integrite = connexion.execute(
            "PRAGMA integrity_check"
        ).fetchall()

        assert [ligne[0] for ligne in integrite] == ["ok"]

        print("Intégrité SQLite : VALIDÉE")

        # Vérification de la file d'attente
        nombre_restantes = connexion.execute("""
            SELECT COUNT(*)
            FROM empreinte_en_attente
        """).fetchone()[0]

        print("Empreintes restantes :", nombre_restantes)

        assert nombre_restantes == 0, (
            "Des empreintes restent en attente."
        )

        # Récupération des métadonnées
        trajet_local = connexion.execute("""
            SELECT *
            FROM metadonnees_trajet
            WHERE id = 1
        """).fetchone()

        assert trajet_local is not None, (
            "Métadonnées locales introuvables."
        )

        assert trajet_local["statut"] == "termine"

        assert trajet_local["trajet_id"] == trajet_id

        # Comparaison des métadonnées locales et cloud
        for champ in [
            "conducteur_id",
            "vehicule_id",
            "nombre_images",
            "statut"
        ]:

            assert (
                trajet_local[champ] == trajet_cloud[champ]
            ), f"Différence détectée : {champ}"

        # Comparaison des dates de fin
        assert (
            datetime.fromisoformat(trajet_local["date_fin"])
            ==
            datetime.fromisoformat(trajet_cloud["date_fin"])
        ), "Dates de fin différentes."

        print("Statut local :", trajet_local["statut"])

        print(
            "Nombre d'images déclaré :",
            trajet_local["nombre_images"]
        )

        print("Cohérence SQLite / Supabase : VALIDÉE")

    print("VÉRIFICATION LOCALE VALIDÉE")