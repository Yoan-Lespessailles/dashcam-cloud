"""Préparation de trajets de test C1 et contrôle indépendant avec l'assureur."""
import os
from datetime import datetime, timezone

from dashcam.authentification import connecter_utilisateur, deconnecter_utilisateur
from tests.interface.ressources.verification_historique import (
    preparer_trajet_historique, verifier_pagination_disponible,
)


def preparer_reference_assureur(statut="termine"):
    trajet_id = preparer_trajet_historique(statut)
    client, _ = connecter_utilisateur(os.environ["SUPABASE_EMAIL_A"],
                                       os.environ["SUPABASE_PASSWORD_A"])
    try:
        t = client.table("trajet").select("*").eq("id", trajet_id).single().execute().data
        c = client.table("conducteur").select("nom,prenom").eq("id", t["conducteur_id"]).single().execute().data
        v = client.table("vehicule").select("marque,modele,immatriculation").eq("id", t["vehicule_id"]).single().execute().data
        assert t["statut"] == statut
        def date(valeur):
            return datetime.fromisoformat(valeur).astimezone(timezone.utc).strftime("%d/%m/%Y à %H:%M:%S UTC") if valeur else "Non renseignée"
        resultat = {
            "id": trajet_id, "conducteur_id": t["conducteur_id"],
            "nom": f"{c['prenom']} {c['nom']}", "plaque": v["immatriculation"],
            "vehicule": f"{v['marque']} {v['modele']} - {v['immatriculation']}",
            "debut": date(t["date_debut"]), "fin": date(t["date_fin"]),
            "expiration": date(t["date_expiration"]),
            "nombre": str(t["nombre_images"]) if t["nombre_images"] is not None else "Non déclaré",
        }
        print("Référence A2 :", trajet_id, "| statut :", statut)
        return resultat
    finally:
        deconnecter_utilisateur(client)


def preparer_pagination_assureur():
    verifier_pagination_disponible()
