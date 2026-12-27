"""Lecture paginée et présentation des métadonnées des trajets."""

from datetime import datetime, timezone
from uuid import UUID

TAILLE_PAGE = 10
STATUTS = {
    "en_cours": "En cours",
    "synchronisation": "En synchronisation",
    "termine": "Terminé",
    "expire": "Expiré",
    "ancien": "Ancien trajet (statut non renseigné)",
}


def uuid_canonique(valeur):
    try:
        return isinstance(valeur, str) and str(UUID(valeur)) == valeur
    except (ValueError, TypeError, AttributeError):
        return False


def lire_historique(client, conducteur_id, *, page=0, statut=None,
                    vehicule_id=None, trajet_id=None):
    """Lire au plus une page + une ligne, avec filtrage côté serveur.

    Le client est authentifié avec la session du conducteur. Le filtre
    explicite complète la RLS, qui reste la barrière d'autorisation.
    L'ordre date/UUID est déterministe ; une insertion/suppression entre
    deux pages peut néanmoins déplacer les résultats (pagination offset).
    """
    if not uuid_canonique(conducteur_id):
        raise ValueError("Identifiant conducteur invalide.")
    if type(page) is not int or page < 0:
        raise ValueError("Page invalide.")
    if statut is not None and statut not in STATUTS:
        raise ValueError("Statut inconnu.")
    if vehicule_id is not None and not uuid_canonique(vehicule_id):
        raise ValueError("Identifiant véhicule invalide.")
    if trajet_id is not None and not uuid_canonique(trajet_id):
        raise ValueError("Identifiant trajet invalide.")

    requete = (
        client.table("trajet")
        .select("id,conducteur_id,vehicule_id,date_debut,date_fin,statut,nombre_images,date_expiration")
        .eq("conducteur_id", conducteur_id)
    )
    if statut == "ancien":
        requete = requete.is_("statut", "null")
    elif statut is not None:
        requete = requete.eq("statut", statut)
    if vehicule_id is not None:
        requete = requete.eq("vehicule_id", vehicule_id)
    if trajet_id is not None:
        requete = requete.eq("id", trajet_id)

    debut = page * TAILLE_PAGE
    lignes = (
        requete.order("date_debut", desc=True, nullsfirst=False)
        .order("id", desc=True)
        .range(debut, debut + TAILLE_PAGE)
        .execute().data
    )
    if not isinstance(lignes, list) or len(lignes) > TAILLE_PAGE + 1:
        raise RuntimeError("Réponse historique invalide.")
    # Ne jamais afficher une réponse incohérente avec le compte/filtre.
    for ligne in lignes:
        if (
            ligne["conducteur_id"] != conducteur_id
            or (vehicule_id is not None and ligne["vehicule_id"] != vehicule_id)
            or (trajet_id is not None and ligne["id"] != trajet_id)
            or (statut is not None and ligne["statut"] != (
                None if statut == "ancien" else statut
            ))
        ):
            raise RuntimeError("Réponse historique incohérente.")
    return lignes[:TAILLE_PAGE], len(lignes) > TAILLE_PAGE


def lire_date(valeur):
    if not valeur:
        return None
    try:
        date = datetime.fromisoformat(valeur)
        if date.utcoffset() is None:
            return None
        return date.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None


def formater_date(valeur):
    date = lire_date(valeur)
    return date.strftime("%d/%m/%Y à %H:%M:%S UTC") if date else "Non renseignée"


def formater_duree_trajet(debut, fin):
    debut, fin = lire_date(debut), lire_date(fin)
    if debut is None or fin is None or fin < debut:
        return "Non disponible"
    secondes = int((fin - debut).total_seconds())
    h, reste = divmod(secondes, 3600)
    m, s = divmod(reste, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def libelle_statut(statut):
    return STATUTS.get(statut or "ancien", "Statut inconnu")


def nombre_declare(nombre):
    return str(nombre) if type(nombre) is int and nombre >= 0 else "Non déclaré"


def libelle_vehicule(vehicule_id, vehicules):
    for vehicule in vehicules:
        if vehicule["id"] == vehicule_id:
            return (
                f"{vehicule['marque']} {vehicule['modele']}"
                f" - {vehicule['immatriculation']}"
            )
    # L'historique reste consultable après une dissociation du véhicule.
    return "Véhicule non accessible"
