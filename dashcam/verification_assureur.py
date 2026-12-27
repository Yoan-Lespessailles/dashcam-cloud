"""Orchestration de la vérification à partir d'un fichier téléversé."""

import hashlib

from dashcam.consultation_assureur import etat_reference
from dashcam.selection_video import video_temporaire

VERDICTS = {"CONFORME", "NON CONFORME", "VERIFICATION IMPOSSIBLE"}
# Ne pas exposer les messages techniques du client cloud (URL, détails SQL...).
MOTIFS_PUBLICS = {
    "Trajet introuvable.",
    "Le trajet n'est pas finalisé.",
    "Date d'expiration absente.",
    "Le trajet est expiré.",
    "Nombre d'images invalide.",
    "Référence incomplète.",
    "Séquence de référence invalide.",
    "Empreinte de référence invalide.",
    "Aucune image décodée.",
    "Lecture vidéo incomplète.",
    "Impossible d'ouvrir la vidéo.",
    "FPS invalides.",
}


def identite_video(trajet_id, nom, contenu):
    """Associer le résultat aux octets exacts et au trajet sélectionné."""
    return trajet_id, nom, hashlib.sha256(contenu).hexdigest()


def resultat_impossible(trajet_id, motif):
    return {"trajet_id": trajet_id, "verdict": "VERIFICATION IMPOSSIBLE", "motif": motif}


def verifier_video_assureur(client, trajet, nom, contenu, *, decodeur_factory=None):
    """Réutiliser le décodeur avec la session assureur et un fichier privé."""
    trajet_id = trajet["id"]
    eligible, motif = etat_reference(trajet)
    if not eligible:
        return resultat_impossible(trajet_id, motif)
    try:
        # Le décodeur effectue à nouveau les contrôles de référence dans le cloud.
        with video_temporaire(nom, contenu) as chemin:
            if decodeur_factory is None:
                from dashcam.decodeur import Decodeur
                decodeur_factory = Decodeur
            resultat = decodeur_factory(client).verifier_video(
                trajet_id, chemin, inclure_empreintes=False, avec_alignement=True
            )
        if (not isinstance(resultat, dict)
                or resultat.get("trajet_id") != trajet_id
                or resultat.get("verdict") not in VERDICTS):
            return resultat_impossible(trajet_id, "Résultat du décodeur invalide.")
        if resultat["verdict"] == "VERIFICATION IMPOSSIBLE":
            motif = resultat.get("motif")
            if not isinstance(motif, str) or motif not in MOTIFS_PUBLICS:
                motif = "Impossible de récupérer la référence ou d'analyser la vidéo."
            return resultat_impossible(trajet_id, motif)
        for champ in ("images_attendues", "images_analysees", "images_conformes",
                      "nombre_divergences", "nombre_manquantes", "nombre_supplementaires"):
            if type(resultat.get(champ)) is not int or resultat[champ] < 0:
                return resultat_impossible(trajet_id, "Résultat du décodeur invalide.")
        # Préserver le diagnostic du décodeur pour l'étape A5.
        return resultat
    except Exception:
        return resultat_impossible(trajet_id, "Impossible de vérifier la vidéo.")
