"""Contrôles en lecture seule de la file pendant une panne simulée."""
import sqlite3
from contextlib import closing

from dashcam.configuration import DOSSIER_STOCKAGE_LOCAL
from tests.interface.ressources import verification_cloud


def lire_file_locale(trajet_id):
    chemin = DOSSIER_STOCKAGE_LOCAL / f"{trajet_id}.db"
    assert chemin.is_file(), "Base locale absente."
    with closing(sqlite3.connect(chemin.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return db.execute("SELECT COUNT(*) FROM empreinte_en_attente").fetchone()[0]


def lire_nombre_cloud(trajet_id):
    client, _ = verification_cloud.connexion_cloud()
    return len(verification_cloud.lire_pages(
        lambda: client.table("empreinte").select("numero_image")
        .eq("trajet_id", trajet_id).order("numero_image")
    ))


def verifier_accumulation(trajet_id, file_avant, cloud_avant):
    file_apres = lire_file_locale(trajet_id)
    cloud_apres = lire_nombre_cloud(trajet_id)
    assert file_apres > int(file_avant), (file_avant, file_apres)
    assert cloud_apres == int(cloud_avant), (cloud_avant, cloud_apres)
    print(f"SQLite : {file_avant} -> {file_apres} ; cloud stable : {cloud_apres}")
    return file_apres
