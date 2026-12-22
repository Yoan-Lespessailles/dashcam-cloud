import hashlib


def calculer_empreinte(image):
    return hashlib.sha256(image).hexdigest()