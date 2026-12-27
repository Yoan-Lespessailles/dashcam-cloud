"""C5 : oracles indépendants et variantes vidéo temporaires, sans écriture cloud."""
import hashlib
import math
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

import cv2

from dashcam.authentification import connecter_utilisateur, deconnecter_utilisateur
from dashcam.configuration import DOSSIER_STOCKAGE_LOCAL

_temp = None


def _hash(image):
    return hashlib.sha256(image.tobytes()).hexdigest()


def _lire(chemin):
    video = cv2.VideoCapture(str(chemin))
    try:
        assert video.isOpened(), "Vidéo illisible."
        fps = video.get(cv2.CAP_PROP_FPS)
        assert math.isfinite(fps) and fps > 0, "Cadence invalide."
        hashes = []
        while True:
            ok, image = video.read()
            if not ok:
                break
            hashes.append(_hash(image))
        assert hashes, "Aucune image décodée."
        return hashes, fps
    finally:
        video.release()


def verifier_reference_assureur(trajet_id, chemin, nombre):
    """Lire les empreintes avec un compte assureur indépendant de l'interface."""
    trajet_id = str(UUID(trajet_id))
    nombre = int(nombre)
    chemin = Path(chemin)
    assert chemin == DOSSIER_STOCKAGE_LOCAL / "videos_camera" / trajet_id / "video.mkv"
    reference, _ = _lire(chemin)
    assert len(reference) == nombre
    client, utilisateur = connecter_utilisateur(
        os.environ["SUPABASE_EMAIL_A"], os.environ["SUPABASE_PASSWORD_A"]
    )
    try:
        profil = (client.table("assureur").select("id")
                  .eq("id", utilisateur.id).execute().data)
        assert len(profil) == 1, "Profil assureur absent."
        trajet = (client.table("trajet").select("*")
                  .eq("id", trajet_id).single().execute().data)
        assert trajet["id"] == trajet_id and trajet["statut"] == "termine"
        assert trajet["conducteur_id"] != utilisateur.id
        assert trajet["nombre_images"] == nombre
        debut = datetime.fromisoformat(trajet["date_debut"])
        fin = datetime.fromisoformat(trajet["date_fin"])
        expiration = datetime.fromisoformat(trajet["date_expiration"])
        assert debut <= fin < expiration and expiration > datetime.now(timezone.utc)
        lignes = []
        while True:
            page = (client.table("empreinte")
                    .select("numero_image,hash,date_capture,date_reception")
                    .eq("trajet_id", trajet_id).order("numero_image")
                    .range(len(lignes), len(lignes) + 199).execute().data)
            lignes.extend(page)
            assert len(lignes) <= nombre
            if len(page) < 200:
                break
        assert [x["numero_image"] for x in lignes] == list(range(nombre))
        assert [x["hash"] for x in lignes] == reference
        for ligne in lignes:
            for champ in ("date_capture", "date_reception"):
                assert datetime.fromisoformat(ligne[champ]).utcoffset() is not None
        print(f"C5 : lecture assureur indépendante, {nombre} empreintes exactes.")
        return nombre
    finally:
        deconnecter_utilisateur(client)


def nettoyer_variantes_camera():
    global _temp
    if _temp is not None:
        _temp.cleanup()
        _temp = None


def creer_variantes_camera(chemin, nombre):
    """Modifier une image au milieu et supprimer la dernière, sans réencoder avec pertes."""
    global _temp
    nettoyer_variantes_camera()
    chemin = Path(chemin)
    nombre = int(nombre)
    reference, fps = _lire(chemin)
    assert len(reference) == nombre and nombre >= 3, "Capture trop courte."
    _temp = TemporaryDirectory(prefix="dashcam_c5_")
    dossier = Path(_temp.name)
    mod = dossier / "camera_modifiee.mkv"
    sup = dossier / "camera_suppression.mkv"
    indice = nombre // 2
    video = cv2.VideoCapture(str(chemin))
    writers = []
    try:
        assert video.isOpened()
        for i in range(nombre):
            ok, image = video.read()
            assert ok and _hash(image) == reference[i]
            if i == 0:
                h, w = image.shape[:2]
                for cible in (mod, sup):
                    writer = cv2.VideoWriter(str(cible), cv2.VideoWriter_fourcc(*"FFV1"),
                                             fps, (w, h))
                    writers.append(writer)
                    assert writer.isOpened(), "Codec FFV1 indisponible."
            # Remplacement déterministe ; choisir une couleur qui ne correspond
            # à aucune empreinte originale. Ne jamais modifier l'image source.
            if i == indice:
                modifiee = image.copy()
                for valeur in range(256):
                    modifiee[:] = valeur
                    if _hash(modifiee) not in reference:
                        break
                else:
                    raise AssertionError("Impossible de produire une image distincte.")
                writers[0].write(modifiee)
            else:
                writers[0].write(image)
            if i != nombre - 1:
                writers[1].write(image)
        assert not video.read()[0], "La référence contient des images supplémentaires."
    finally:
        video.release()
        for writer in writers:
            writer.release()

    # Oracle indépendant : seules les transformations prévues sont autorisées.
    hmod, _ = _lire(mod)
    hsup, _ = _lire(sup)
    assert len(hmod) == nombre
    assert hmod[:indice] == reference[:indice]
    assert hmod[indice + 1:] == reference[indice + 1:]
    assert hmod[indice] not in reference
    assert hsup == reference[:-1]
    assert _lire(chemin)[0] == reference, "L'original a changé."
    assert all(p.stat().st_size <= 200 * 1024**2 for p in (chemin, mod, sup)), (
        "Fichier supérieur à la limite du téléversement assureur."
    )
    distinctes = len(Counter(reference)) == nombre
    print(f"C5 : remplacement à l'indice {indice}, suppression à l'indice {nombre - 1}.")
    print(f"C5 : {len(set(reference))}/{nombre} empreintes distinctes.")
    return {"modifiee": str(mod), "suppression": str(sup), "indice": indice,
            "distinctes": distinctes}
