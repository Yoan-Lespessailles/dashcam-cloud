"""Contrôle avant/après du véritable trajet interrompu durant I6."""
import argparse
import hashlib
import os
import sqlite3
from contextlib import closing
from datetime import datetime

from dashcam.authentification import connecter_utilisateur
from dashcam.configuration import charger_configuration_supabase, DOSSIER_STOCKAGE_LOCAL
from dashcam.stockage_cloud import StockageCloud
from tests.interface.ressources import verification_cloud, verification_locale


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("avant", "apres"), required=True)
    parser.add_argument("--trajet-id", required=True)
    parser.add_argument("--nombre", type=int, default=87)
    parser.add_argument("--confirmes", type=int, default=15)
    args = parser.parse_args()
    from dashcam.reprise import identifiant_valide
    assert identifiant_valide(args.trajet_id)
    assert 0 < args.confirmes < args.nombre <= 600
    reference = [hashlib.sha256(f"I6-{i}".encode()).hexdigest()
                 for i in range(args.nombre)]
    charger_configuration_supabase()
    client, utilisateur = connecter_utilisateur(os.environ["SUPABASE_EMAIL_C1"],
                                                os.environ["SUPABASE_PASSWORD_C1"])
    cloud = StockageCloud(client)
    trajet = cloud.recuperer_trajet(args.trajet_id)
    assert trajet["conducteur_id"] == utilisateur.id
    p = DOSSIER_STOCKAGE_LOCAL / f"{args.trajet_id}.db"
    assert p.is_file()
    with closing(sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        local = dict(db.execute("SELECT * FROM metadonnees_trajet WHERE id=1").fetchone())
        attente = [dict(x) for x in db.execute(
            "SELECT * FROM empreinte_en_attente ORDER BY numero_image")]
    assert local["trajet_id"] == args.trajet_id
    assert local["conducteur_id"] == utilisateur.id
    assert local["vehicule_id"] == trajet["vehicule_id"]
    assert local["nombre_images"] == args.nombre
    distant = cloud.recuperer_empreintes(args.trajet_id)
    print("Trajet :", args.trajet_id)
    print("Statut local :", local["statut"], "| Statut cloud :", trajet["statut"])
    print("Empreintes cloud :", len(distant), "| Attente SQLite :", len(attente))
    if args.phase == "avant":
        assert local["statut"] == "fin_acquisition"
        assert trajet["statut"] == "en_cours"
        assert args.confirmes <= len(distant) <= args.nombre
        assert [(x["numero_image"], x["hash"]) for x in distant] == list(enumerate(reference[:len(distant)]))
        assert [(x["numero_image"], x["hash"]) for x in attente] == list(
            enumerate(reference[args.confirmes:], args.confirmes))
        assert all(x["trajet_id"] == args.trajet_id and
                   datetime.fromisoformat(x["date_capture"]).utcoffset() is not None
                   for x in attente)
        print("ÉTAT AVANT REPRISE VALIDÉ")
    else:
        assert not attente
        trajet = verification_cloud.verifier_trajet_cloud(args.trajet_id, reference)
        verification_locale.verifier_trajet_local(trajet)
        print("REPRISE DU TRAJET I6 VALIDÉE")


if __name__ == "__main__":
    main()
