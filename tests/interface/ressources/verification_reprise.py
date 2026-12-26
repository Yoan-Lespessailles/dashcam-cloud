"""Préparer une vraie référence cloud et une file locale à reprendre."""
import hashlib
from datetime import datetime, timezone
from uuid import uuid4

from dashcam.configuration import DOSSIER_STOCKAGE_LOCAL
from dashcam.stockage_cloud import StockageCloud
from dashcam.stockage_local import StockageLocal
from tests.interface.ressources import verification_cloud, verification_locale


def preparer_trajet_a_reprendre(rpc_seul=False):
    rpc_seul = str(rpc_seul).lower() in ("true", "1")
    client, conducteur = verification_cloud.connexion_cloud()
    cloud = StockageCloud(client)
    vehicule = cloud.recuperer_vehicules()[0]["id"]
    trajet = cloud.creer_trajet(conducteur, vehicule)
    date = datetime.now(timezone.utc).isoformat()
    reference = [hashlib.sha256(f"I7-{trajet}-{i}".encode()).hexdigest()
                 for i in range(10)]
    lignes = [dict(id=str(uuid4()), trajet_id=trajet, numero_image=i,
                   hash=h, date_capture=date) for i, h in enumerate(reference)]
    n = 10 if rpc_seul else 3
    db = StockageLocal(DOSSIER_STOCKAGE_LOCAL / f"{trajet}.db")
    try:
        db.initialiser_trajet(trajet, conducteur, vehicule)
        for e in lignes:
            db.enregistrer(tuple(e[k] for k in ("id", "trajet_id", "numero_image",
                                                "hash", "date_capture")))
        cloud.envoyer_lot(lignes[:n])
        cloud.verifier_lot(lignes[:n], cloud.relire_lot(trajet, list(range(n))))
        db.supprimer_lot(lignes[:n])
        db.enregistrer_fin_acquisition(datetime.now(timezone.utc).isoformat(), len(lignes))
        if rpc_seul:
            local = db.recuperer_trajet()
            cloud.terminer_acquisition(trajet, local["date_fin"], len(lignes))
            db.marquer_synchronisation()
    finally:
        db.fermer()
    print(f"Trajet préparé : {trajet} ; cloud={n} ; SQLite={10-n}")
    return trajet, reference


def verifier_reprise_cloud_local(trajet_id, reference, ids_avant):
    trajet = verification_cloud.verifier_trajet_cloud(trajet_id, reference)
    verification_locale.verifier_trajet_local(trajet)
    verification_cloud.verifier_absence_nouveau_trajet(ids_avant)
    print("REPRISE : même UUID, intégrité, absence de nouveau trajet VALIDÉES")
