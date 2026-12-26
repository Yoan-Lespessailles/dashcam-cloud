"""Consultation des métadonnées des trajets par un assureur authentifié.

Les RLS restent responsables de l'autorisation côté serveur. Aucun hash
n'est chargé à cette étape ; le décodeur contrôlera la référence complète.
"""

from datetime import datetime, timezone

from dashcam.historique import STATUTS, lire_date, uuid_canonique

TAILLE_PAGE = 10
CHAMPS = (
    "id,conducteur_id,vehicule_id,date_debut,date_fin,"
    "statut,nombre_images,date_expiration"
)


def _liste(reponse, maximum):
    lignes = reponse.data
    if not isinstance(lignes, list) or len(lignes) > maximum:
        raise RuntimeError("Réponse cloud invalide.")
    if any(not isinstance(ligne, dict) for ligne in lignes):
        raise RuntimeError("Réponse cloud invalide.")
    return lignes


def _indexer(client, table, champs, ids):
    if not ids:
        return {}
    lignes = _liste(
        client.table(table).select(champs).in_("id", sorted(ids)).execute(),
        len(ids),
    )
    resultat = {}
    for ligne in lignes:
        identifiant = ligne.get("id")
        if identifiant not in ids or identifiant in resultat:
            raise RuntimeError("Métadonnées associées incohérentes.")
        resultat[identifiant] = ligne
    return resultat


def lire_trajets_assureur(
    client, *, page=0, trajet_id=None, conducteur_id=None,
    immatriculation=None, statut=None
):
    """Lire dix trajets maximum, avec recherche exacte et filtres combinés."""
    if type(page) is not int or page < 0:
        raise ValueError("Page invalide.")
    for valeur, libelle in (
        (trajet_id, "trajet"), (conducteur_id, "conducteur")
    ):
        if valeur is not None and not uuid_canonique(valeur):
            raise ValueError(f"Saisissez un UUID de {libelle} valide.")
    if statut is not None and statut not in STATUTS:
        raise ValueError("Statut inconnu.")

    vehicule_id = None
    if immatriculation is not None:
        if not isinstance(immatriculation, str) or not immatriculation.strip():
            raise ValueError("Immatriculation invalide.")
        plaque = immatriculation.strip().upper()
        if len(plaque) > 32:
            raise ValueError("Immatriculation invalide.")
        vehicules = _liste(
            client.table("vehicule").select("id,immatriculation")
            .eq("immatriculation", plaque).limit(2).execute(), 2
        )
        if not vehicules:
            return [], False
        if (
            len(vehicules) != 1
            or not uuid_canonique(vehicules[0].get("id"))
            or vehicules[0].get("immatriculation") != plaque
        ):
            raise RuntimeError("Immatriculation ambiguë ou incohérente.")
        vehicule_id = vehicules[0]["id"]

    requete = client.table("trajet").select(CHAMPS)
    for champ, valeur in (
        ("id", trajet_id), ("conducteur_id", conducteur_id),
        ("vehicule_id", vehicule_id)
    ):
        if valeur is not None:
            requete = requete.eq(champ, valeur)
    if statut == "ancien":
        requete = requete.is_("statut", "null")
    elif statut is not None:
        requete = requete.eq("statut", statut)

    debut = page * TAILLE_PAGE
    lignes = _liste(
        requete.order("date_debut", desc=True, nullsfirst=False)
        .order("id", desc=True)
        .range(debut, debut + TAILLE_PAGE).execute(), TAILLE_PAGE + 1
    )
    ids_vus = set()
    for ligne in lignes:
        if (
            any(not uuid_canonique(ligne.get(c)) for c in
                ("id", "conducteur_id"))
            or (ligne.get("vehicule_id") is not None and not uuid_canonique(ligne["vehicule_id"]))
            or ligne["id"] in ids_vus
            or (trajet_id is not None and ligne["id"] != trajet_id)
            or (conducteur_id is not None and ligne["conducteur_id"] != conducteur_id)
            or (vehicule_id is not None and ligne["vehicule_id"] != vehicule_id)
            or (statut is not None and ligne.get("statut") !=
                (None if statut == "ancien" else statut))
        ):
            raise RuntimeError("Réponse trajet incohérente.")
        ids_vus.add(ligne["id"])

    suivants = len(lignes) > TAILLE_PAGE
    page_lignes = lignes[:TAILLE_PAGE]
    conducteurs = _indexer(
        client, "conducteur", "id,nom,prenom",
        {ligne["conducteur_id"] for ligne in page_lignes}
    )
    vehicules = _indexer(
        client, "vehicule", "id,marque,modele,immatriculation",
        {ligne["vehicule_id"] for ligne in page_lignes if ligne.get("vehicule_id") is not None}
    )
    return [
        dict(ligne, conducteur=conducteurs.get(ligne["conducteur_id"]),
             vehicule=vehicules.get(ligne.get("vehicule_id")))
        for ligne in page_lignes
    ], suivants


def etat_reference(trajet, maintenant=None):
    """Éligibilité sur les métadonnées, pas verdict cryptographique."""
    maintenant = maintenant if maintenant is not None else datetime.now(timezone.utc)
    if trajet.get("statut") == "expire":
        return False, "Référence expirée."
    if trajet.get("statut") != "termine":
        return False, "Trajet non finalisé."
    expiration = lire_date(trajet.get("date_expiration"))
    if expiration is None:
        return False, "Date d'expiration absente ou invalide."
    if expiration <= maintenant:
        return False, "Référence expirée."
    nombre = trajet.get("nombre_images")
    if type(nombre) is not int or nombre <= 0:
        return False, "Nombre d'empreintes déclaré invalide."
    return True, "Référence potentiellement exploitable."


def nom_conducteur(trajet):
    conducteur = trajet.get("conducteur") or {}
    nom = " ".join(
        str(conducteur.get(c) or "").strip() for c in ("prenom", "nom")
    ).strip()
    return nom or "Conducteur non accessible"


def nom_vehicule(trajet):
    vehicule = trajet.get("vehicule") or {}
    nom = " ".join(
        str(vehicule.get(c) or "").strip() for c in ("marque", "modele")
    ).strip()
    plaque = vehicule.get("immatriculation")
    return " - ".join(p for p in (nom, plaque) if p) or "Véhicule non accessible"
