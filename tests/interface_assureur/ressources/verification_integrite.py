"""Créer une référence réelle avec le compte C1, sans modifier les trajets existants."""
import hashlib
import os
from datetime import datetime, timezone
from uuid import uuid4

import cv2

from dashcam.authentification import connecter_utilisateur, deconnecter_utilisateur
from dashcam.stockage_cloud import StockageCloud


def empreintes_independantes(chemin):
    video = cv2.VideoCapture(str(chemin))
    try:
        assert video.isOpened(), "Fixture vidéo illisible."
        empreintes = []
        while True:
            ok, image = video.read()
            if not ok:
                break
            empreintes.append(hashlib.sha256(image.tobytes()).hexdigest())
        assert empreintes, "Fixture vidéo sans images."
        return empreintes
    finally:
        video.release()


def preparer_reference_video(chemin):
    attendues = empreintes_independantes(chemin)
    assert len(attendues) == 3 and len(set(attendues)) == 3
    client, conducteur = connecter_utilisateur(
        os.environ["SUPABASE_EMAIL_C1"], os.environ["SUPABASE_PASSWORD_C1"]
    )
    try:
        cloud = StockageCloud(client)
        vehicule = cloud.recuperer_vehicules()[0]
        trajet_id = cloud.creer_trajet(conducteur.id, vehicule["id"])
        date = datetime.now(timezone.utc).isoformat()
        lot = [dict(id=str(uuid4()), trajet_id=trajet_id, numero_image=i,
                    hash=h, date_capture=date) for i, h in enumerate(attendues)]
        cloud.envoyer_lot(lot)
        cloud.verifier_lot(lot, cloud.relire_lot(trajet_id, list(range(len(lot)))))
        cloud.terminer_acquisition(trajet_id, datetime.now(timezone.utc).isoformat(), len(lot))
        cloud.finaliser_trajet(trajet_id)
        assert cloud.recuperer_trajet(trajet_id)["statut"] == "termine"
        assert cloud.recuperer_empreintes(trajet_id) == [
            {"numero_image": i, "hash": h} for i, h in enumerate(attendues)
        ]
        print("Référence vidéo A4 préparée :", trajet_id)
        return trajet_id
    finally:
        deconnecter_utilisateur(client)


def verifier_fixtures_a4(reference, modifiee, suppression, insertion):
    ref = empreintes_independantes(reference)
    mod = empreintes_independantes(modifiee)
    sup = empreintes_independantes(suppression)
    ins = empreintes_independantes(insertion)
    assert len(ref) == 3 and len(set(ref)) == 3
    assert len(mod) == 3 and mod[0] == ref[0] and mod[2] == ref[2] and mod[1] not in ref
    assert sup == [ref[0], ref[2]]
    assert len(ins) == 4 and ins[:2] == ref[:2] and ins[3] == ref[2] and ins[2] not in ref
