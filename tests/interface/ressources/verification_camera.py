"""Contrôle du trajet caméra créé depuis l'interface conducteur."""
import os
import sqlite3
from contextlib import closing

from dashcam.authentification import connecter_utilisateur, deconnecter_utilisateur
from dashcam.configuration import DOSSIER_STOCKAGE_LOCAL
from dashcam.decodeur import Decodeur
from dashcam.stockage_cloud import StockageCloud
from dashcam.reprise import identifiant_valide


def verifier_camera_cloud_local(trajet_id, nombre):
    assert identifiant_valide(trajet_id)
    nombre = int(nombre)
    assert nombre > 0
    chemin = DOSSIER_STOCKAGE_LOCAL / "videos_camera" / trajet_id / "video.mkv"
    assert chemin.is_file() and chemin.stat().st_size > 0
    assert not chemin.with_name("video.part.mkv").exists()
    client, utilisateur = connecter_utilisateur(
        os.environ["SUPABASE_EMAIL_C1"], os.environ["SUPABASE_PASSWORD_C1"]
    )
    try:
        cloud = StockageCloud(client)
        trajet = cloud.recuperer_trajet(trajet_id)
        assert trajet["conducteur_id"] == utilisateur.id
        assert trajet["statut"] == "termine"
        assert trajet["nombre_images"] == nombre
        assert trajet["date_fin"] and trajet["date_expiration"]
        compteur = (client.table("empreinte").select("id", count="exact")
                    .eq("trajet_id", trajet_id).limit(1).execute())
        assert compteur.count == nombre
        resultat = Decodeur(client).verifier_video(
            trajet_id, chemin, avec_alignement=False
        )
        assert resultat["verdict"] == "CONFORME", resultat
        assert resultat["images_conformes"] == nombre
        assert resultat["nombre_divergences"] == 0
        assert resultat["nombre_manquantes"] == 0
        assert resultat["nombre_supplementaires"] == 0
        bdd = DOSSIER_STOCKAGE_LOCAL / f"{trajet_id}.db"
        assert bdd.is_file()
        with closing(sqlite3.connect(bdd.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert db.execute("SELECT COUNT(*) FROM empreinte_en_attente").fetchone()[0] == 0
            local = db.execute(
                "SELECT trajet_id, conducteur_id, vehicule_id, statut, nombre_images "
                "FROM metadonnees_trajet WHERE id = 1"
            ).fetchone()
            assert local == (trajet_id, utilisateur.id, trajet["vehicule_id"], "termine", nombre)
        print(f"Trajet caméra {trajet_id} : {nombre} empreintes conformes.")
        print(f"Vidéo locale : {chemin}")
    finally:
        deconnecter_utilisateur(client)
    return str(chemin)
