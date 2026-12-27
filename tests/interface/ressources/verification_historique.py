"""Fixtures cloud et contrôle indépendant, sans modifier les trajets existants."""
import hashlib
import os
from dashcam.authentification import connecter_utilisateur
from datetime import datetime, timezone
from uuid import uuid4

from dashcam.stockage_cloud import StockageCloud
from tests.interface.ressources import verification_cloud


def preparer_trajet_historique(statut="termine"):
    client, conducteur = verification_cloud.connexion_cloud()
    cloud = StockageCloud(client)
    vehicule = cloud.recuperer_vehicules()[0]
    if statut not in ("en_cours", "termine", "synchronisation"):
        raise ValueError("Statut de fixture non pris en charge.")
    trajet_id = cloud.creer_trajet(conducteur, vehicule["id"])
    if statut != "en_cours":
        date = datetime.now(timezone.utc).isoformat()
        lot = [dict(
            id=str(uuid4()), trajet_id=trajet_id, numero_image=i,
            hash=hashlib.sha256(f"I8-{trajet_id}-{i}".encode()).hexdigest(),
            date_capture=date
        ) for i in range(3)]
        cloud.envoyer_lot(lot)
        cloud.verifier_lot(lot, cloud.relire_lot(trajet_id, [0, 1, 2]))
        cloud.terminer_acquisition(trajet_id, datetime.now(timezone.utc).isoformat(), 3)
        if statut == "termine":
            cloud.finaliser_trajet(trajet_id)
    trajet = cloud.recuperer_trajet(trajet_id)
    assert trajet["statut"] == statut
    print("Trajet I8 préparé :", trajet_id, "| statut :", statut)
    return trajet_id


def lire_metadonnees_historiques(trajet_id):
    client, conducteur = verification_cloud.connexion_cloud()
    trajet = StockageCloud(client).recuperer_trajet(trajet_id)
    assert trajet["conducteur_id"] == conducteur
    debut = datetime.fromisoformat(trajet["date_debut"]).astimezone(timezone.utc)
    fin = datetime.fromisoformat(trajet["date_fin"]).astimezone(timezone.utc) if trajet["date_fin"] else None
    duree = "Non disponible"
    if fin is not None and fin >= debut:
        secondes = int((fin - debut).total_seconds())
        duree = f"{secondes // 3600:02d}:{(secondes // 60) % 60:02d}:{secondes % 60:02d}"
    vehicule = next(v for v in StockageCloud(client).recuperer_vehicules() if v["id"] == trajet["vehicule_id"])
    return {
        "vehicule": f"{vehicule['marque']} {vehicule['modele']} - {vehicule['immatriculation']}",
        "statut": trajet["statut"],
        "nombre": str(trajet["nombre_images"]) if trajet["nombre_images"] is not None else "Non déclaré",
        "debut": debut.strftime("%d/%m/%Y à %H:%M:%S UTC"),
        "fin": fin.strftime("%d/%m/%Y à %H:%M:%S UTC") if fin else "Non renseignée",
        "duree": duree,
    }


def verifier_pagination_disponible():
    # Créer seulement les trajets de test manquants si nécessaire.
    ids = verification_cloud.recuperer_ids_trajets()
    for _ in range(max(0, 11 - len(ids))):
        preparer_trajet_historique("termine")
    assert len(verification_cloud.recuperer_ids_trajets()) >= 11

def verifier_isolation_rls(trajet_id):
    client, utilisateur = connecter_utilisateur(
        os.environ["SUPABASE_EMAIL_C2"], os.environ["SUPABASE_PASSWORD_C2"]
    )
    resultat = client.table("trajet").select("id").eq("id", trajet_id).execute()
    assert resultat.data == [], "Le conducteur 2 peut lire un trajet tiers."
    print("RLS : accès direct au trajet du conducteur 1 refusé.")
