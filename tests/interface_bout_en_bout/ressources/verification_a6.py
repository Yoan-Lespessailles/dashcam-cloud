"""Oracles A6 en lecture seule : aucune création de trajet ni insertion d'empreintes."""

import hashlib
import os
from datetime import datetime, timezone
from uuid import UUID

import cv2

from dashcam.authentification import connecter_utilisateur, deconnecter_utilisateur

NOMBRE_IMAGES = 600
INDICE_ANOMALIE = 300


def _exiger(condition, message):
    if not condition:
        raise AssertionError(message)


def _empreintes(chemin):
    video = cv2.VideoCapture(str(chemin))
    try:
        _exiger(video.isOpened(), "Vidéo de test illisible.")
        empreintes = []
        while True:
            ok, image = video.read()
            if not ok:
                break
            empreintes.append(hashlib.sha256(image.tobytes()).hexdigest())
        _exiger(abs(video.get(cv2.CAP_PROP_FPS) - 30.0) < 0.01,
                "Cadence de la fixture incorrecte.")
        return empreintes
    finally:
        video.release()


def verifier_fixtures_a6(reference, modifiee, suppression):
    ref = _empreintes(reference)
    mod = _empreintes(modifiee)
    sup = _empreintes(suppression)
    i = INDICE_ANOMALIE
    _exiger(len(ref) == NOMBRE_IMAGES and len(set(ref)) == NOMBRE_IMAGES,
            "Référence de 600 images distinctes attendue.")
    _exiger(len(mod) == NOMBRE_IMAGES and mod[:i] == ref[:i]
            and mod[i + 1:] == ref[i + 1:] and mod[i] not in ref,
            "La substitution attendue n'est pas isolée.")
    _exiger(sup == ref[:i] + ref[i + 1:],
            "La suppression attendue n'est pas isolée.")
    return len(ref)


def valider_identifiant_trajet(identifiant):
    try:
        return str(UUID(identifiant.strip()))
    except (ValueError, AttributeError) as erreur:
        raise AssertionError("Identifiant de trajet invalide.") from erreur


def _lire_empreintes(client, trajet_id):
    """Pagination indépendante de celle du décodeur (pages de 200)."""
    lignes = []
    taille = 200
    while True:
        page = (client.table("empreinte")
                .select("numero_image, hash, date_capture, date_reception")
                .eq("trajet_id", trajet_id).order("numero_image")
                .range(len(lignes), len(lignes) + taille - 1).execute().data)
        lignes.extend(page)
        if len(page) < taille:
            return lignes
        _exiger(len(lignes) <= NOMBRE_IMAGES,
                "Le cloud contient plus d'empreintes que prévu.")


def verifier_reference_cloud(trajet_id, reference):
    """Vérifier identité, finalisation, continuité, contenu et dates sans écrire."""
    trajet_id = valider_identifiant_trajet(trajet_id)
    attendues = _empreintes(reference)
    _exiger(len(attendues) == NOMBRE_IMAGES, "Fixture de référence invalide.")

    conducteur_client, conducteur = connecter_utilisateur(
        os.environ["SUPABASE_EMAIL_C1"], os.environ["SUPABASE_PASSWORD_C1"]
    )
    try:
        trajet_c = (conducteur_client.table("trajet").select("*")
                    .eq("id", trajet_id).single().execute().data)
        _exiger(trajet_c["conducteur_id"] == conducteur.id, "Propriétaire incorrect.")
        _exiger(trajet_c["statut"] == "termine", "Trajet non finalisé côté conducteur.")
    finally:
        deconnecter_utilisateur(conducteur_client)

    assureur_client, _ = connecter_utilisateur(
        os.environ["SUPABASE_EMAIL_A"], os.environ["SUPABASE_PASSWORD_A"]
    )
    try:
        trajet = (assureur_client.table("trajet").select("*")
                  .eq("id", trajet_id).single().execute().data)
        _exiger(trajet["id"] == trajet_id and trajet["conducteur_id"] == conducteur.id
                and trajet["vehicule_id"] == trajet_c["vehicule_id"],
                "Métadonnées conducteur et assureur incohérentes.")
        _exiger(trajet["statut"] == "termine", "Référence non finalisée côté assureur.")
        _exiger(trajet["nombre_images"] == NOMBRE_IMAGES, "Nombre déclaré incorrect.")
        debut = datetime.fromisoformat(trajet["date_debut"])
        fin = datetime.fromisoformat(trajet["date_fin"])
        expiration = datetime.fromisoformat(trajet["date_expiration"])
        _exiger(debut <= fin < expiration and expiration > datetime.now(timezone.utc),
                "Dates du trajet incohérentes.")
        lignes = _lire_empreintes(assureur_client, trajet_id)
        _exiger(len(lignes) == NOMBRE_IMAGES, "Nombre d'empreintes cloud incorrect.")
        _exiger([x["numero_image"] for x in lignes] == list(range(NOMBRE_IMAGES)),
                "Séquence de référence non continue.")
        _exiger([x["hash"] for x in lignes] == attendues, "Empreintes cloud différentes.")
        for ligne in lignes:
            # Contrôler que les horodatages sont renseignés et interprétables.
            for champ in ("date_capture", "date_reception"):
                date = datetime.fromisoformat(ligne[champ])
                _exiger(date.utcoffset() is not None, f"Horodatage sans fuseau : {champ}.")
        return len(lignes)
    finally:
        deconnecter_utilisateur(assureur_client)
