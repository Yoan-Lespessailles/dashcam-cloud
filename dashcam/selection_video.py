"""Contrôle préalable d'un fichier vidéo, sans calcul d'empreintes."""

from contextlib import contextmanager
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

EXTENSIONS_VIDEO = ("mp4", "avi", "mkv", "mov")
TAILLE_MAX_VIDEO = 200 * 1024 * 1024


@contextmanager
def video_temporaire(nom, contenu):
    """Fichier temporaire privé, supprimé même si le contrôle échoue."""
    suffixe = Path(nom).suffix.lower()
    if suffixe.lstrip(".") not in EXTENSIONS_VIDEO:
        raise ValueError("Format vidéo non autorisé.")
    if not len(contenu):
        raise ValueError("Le fichier vidéo est vide.")
    if len(contenu) > TAILLE_MAX_VIDEO:
        raise ValueError("La vidéo dépasse la limite de 200 Mo.")
    with TemporaryDirectory(prefix="dashcam_assureur_") as dossier:
        chemin = Path(dossier) / ("video" + suffixe)
        chemin.write_bytes(contenu)
        yield chemin


def inspecter_video(nom, contenu, *, acquisition_factory=None):
    """Vérifier la première image et relever les métadonnées annoncées.

    Le nombre d'images annoncé peut être inconnu ou inexact. Il n'est
    pas comparé à la référence à ce stade. Le décodeur analysera la
    séquence entière dans l'étape suivante.
    """
    with video_temporaire(nom, contenu) as chemin:
        if acquisition_factory is None:
            from dashcam.acquisition import AcquisitionVideo
            acquisition_factory = AcquisitionVideo
        acquisition = None
        try:
            acquisition = acquisition_factory(chemin)
            fps = float(acquisition.fps)
            if not isfinite(fps) or fps <= 0:
                raise ValueError("Cadence vidéo invalide.")
            image = acquisition.lire_image()
            if image is None or image.size == 0:
                raise ValueError("Aucune image vidéo lisible.")
            hauteur, largeur = image.shape[:2]
            if hauteur <= 0 or largeur <= 0:
                raise ValueError("Dimensions vidéo invalides.")
            nombre = acquisition.nombre_images
            nombre = nombre if type(nombre) is int and nombre > 0 else None
            return {
                "nom": Path(nom).name,
                "taille": len(contenu),
                "fps": fps,
                "largeur": largeur,
                "hauteur": hauteur,
                "images_annoncees": nombre,
                "duree_estimee_s": nombre / fps if nombre else None,
            }
        except (RuntimeError, ValueError, OverflowError) as erreur:
            raise ValueError("Impossible de lire la vidéo.") from erreur
        finally:
            if acquisition is not None:
                acquisition.fermer()
