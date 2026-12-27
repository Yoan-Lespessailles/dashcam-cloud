"""Contrôle indépendant du préfixe acquis lors d'un arrêt volontaire."""
import hashlib
from pathlib import Path

import cv2

from tests.interface.ressources import verification_cloud, verification_locale


def verifier_prefixe_trajet(trajet_id, source, chemin, nombre):
    nombre = int(nombre)
    assert nombre > 0

    if source == "txt":
        reference = [
            ligne.strip().lower()
            for ligne in Path(chemin).read_text(encoding="utf-8").splitlines()
        ]
    elif source == "video":
        video = cv2.VideoCapture(str(chemin))
        reference = []
        try:
            assert video.isOpened()
            while True:
                ok, image = video.read()
                if not ok:
                    break
                reference.append(hashlib.sha256(image.tobytes()).hexdigest())
        finally:
            video.release()
    else:
        raise ValueError("Source inconnue.")

    assert nombre < len(reference), "L'arrêt doit précéder la fin naturelle."
    trajet = verification_cloud.verifier_trajet_cloud(trajet_id, reference[:nombre])
    verification_locale.verifier_trajet_local(trajet)
    print(f"Préfixe conforme : {nombre} / {len(reference)}")
    return trajet


def verifier_arret_cloud_local(ids_avant, source, chemin, nombre):
    trajet_id = verification_cloud.identifier_nouveau_trajet(ids_avant)
    return verifier_prefixe_trajet(trajet_id, source, chemin, nombre)
