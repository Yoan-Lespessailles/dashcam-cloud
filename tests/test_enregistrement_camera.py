"""C2 : acquisition webcam, enregistrement FFV1 et comparaison SHA-256 locale."""
import argparse
import hashlib
import math
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2


def empreinte(image):
    # Même représentation que l'encodeur et le décodeur : pixels BGR décodés.
    return hashlib.sha256(image.tobytes()).hexdigest()


def verifier_video(chemin, reference, forme):
    video = cv2.VideoCapture(str(chemin))
    nombre = 0
    divergences = []
    formats_invalides = []
    debut = time.monotonic()
    try:
        if not video.isOpened():
            raise RuntimeError("Impossible de relire la vidéo enregistrée.")
        fps_video = video.get(cv2.CAP_PROP_FPS)
        while True:
            ok, image = video.read()
            if not ok:
                break
            if image is None:
                raise RuntimeError("Image décodée vide malgré une lecture réussie.")
            if image.shape != forme or image.dtype.name != "uint8":
                formats_invalides.append(nombre)
            if nombre < len(reference) and empreinte(image) != reference[nombre]:
                divergences.append(nombre)
            nombre += 1
    finally:
        video.release()
    duree = time.monotonic() - debut
    return nombre, divergences, formats_invalides, fps_video, duree


def experimenter(chemin, camera_id, duree_cible):
    camera = cv2.VideoCapture(camera_id, cv2.CAP_V4L2)
    writer = None
    reference = []
    forme = None
    fps = None
    temps_lecture = temps_hash = temps_ecriture = 0.0
    erreurs_lecture = 0
    try:
        if not camera.isOpened():
            raise RuntimeError("Impossible d'ouvrir la caméra.")

        fps = camera.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(fps) or fps <= 0:
            raise RuntimeError("Cadence nominale de la caméra indisponible.")
        print("Caméra ouverte : VALIDÉ")
        print("FPS annoncés :", fps)

        # Ouverture du writer hors chronométrage : mesurer la capture active.
        ok, premiere = camera.read()
        if not ok or premiere is None:
            raise RuntimeError("Impossible d'acquérir la première image de préparation.")
        if premiere.ndim != 3 or premiere.shape[2] != 3 or premiere.dtype.name != "uint8":
            raise RuntimeError("Format attendu : image BGR uint8 à trois canaux.")
        forme = premiere.shape
        hauteur, largeur = forme[:2]
        print("Résolution :", largeur, "x", hauteur)
        writer = cv2.VideoWriter(
            str(chemin), cv2.CAP_FFMPEG,
            cv2.VideoWriter_fourcc(*"FFV1"), fps, (largeur, hauteur)
        )
        if not writer.isOpened():
            raise RuntimeError("Impossible d'ouvrir VideoWriter FFV1/MKV.")
        print("Enregistrement FFV1 : ouvert")
        # Première image de préparation exclue des mesures et de la référence.
        debut = time.monotonic()
        while time.monotonic() - debut < duree_cible:
            t = time.perf_counter()
            ok, image = camera.read()
            temps_lecture += time.perf_counter() - t
            if not ok or image is None:
                erreurs_lecture += 1
                break
            if image.shape != forme or image.dtype.name != "uint8":
                raise RuntimeError("Format des images modifié en cours d'acquisition.")
            t = time.perf_counter()
            h = empreinte(image)
            temps_hash += time.perf_counter() - t
            t = time.perf_counter()
            writer.write(image)
            temps_ecriture += time.perf_counter() - t
            # VideoWriter.write ne confirme pas la persistance : la relecture le fera.
            reference.append(h)
        duree_capture = time.monotonic() - debut
    finally:
        try:
            if writer is not None:
                t = time.perf_counter()
                writer.release()
                temps_finalisation = time.perf_counter() - t
        finally:
            camera.release()

    n = len(reference)
    if n == 0:
        raise RuntimeError("Aucune image enregistrée.")
    if not chemin.is_file() or chemin.stat().st_size == 0:
        raise RuntimeError("Fichier vidéo absent ou vide.")

    taille = chemin.stat().st_size
    nombre, divergences, formats, fps_video, duree_verification = verifier_video(
        chemin, reference, forme
    )
    manquantes = max(0, n - nombre)
    supplementaires = max(0, nombre - n)
    nb_conformes = min(n, nombre) - len(set(divergences) | {i for i in formats if i < min(n, nombre)})
    print("\n--- Bilan acquisition et enregistrement ---")
    print("Codec demandé : FFV1 / conteneur MKV")
    print("Durée réelle acquisition (s) :", round(duree_capture, 3))
    print("Images acquises et soumises à l'écriture :", n)
    print("Échecs de lecture caméra :", erreurs_lecture)
    print("FPS effectifs :", round(n / duree_capture, 2))
    print("Temps cumulé lecture (s) :", round(temps_lecture, 3))
    print("Temps cumulé SHA-256 (s) :", round(temps_hash, 3))
    print("Temps cumulé écriture (s) :", round(temps_ecriture, 3))
    print("SHA-256 moyen (ms/image) :", round(temps_hash / n * 1000, 3))
    print("Écriture moyenne (ms/image) :", round(temps_ecriture / n * 1000, 3))
    print("Finalisation VideoWriter (s) :", round(temps_finalisation, 3))
    print("Taille vidéo (octets) :", taille)
    print("Taille vidéo (Mio) :", round(taille / 1024**2, 3))
    print("Débit stockage (Mio/s d'acquisition) :", round(taille / 1024**2 / duree_capture, 3))
    print("FPS vidéo relue :", fps_video)
    if math.isfinite(fps_video) and fps_video > 0:
        print("Durée nominale de lecture (s) :", round(nombre / fps_video, 3))
    print("\n--- Bilan de conformité SHA-256 ---")
    print("Empreintes de référence :", n)
    print("Images relues :", nombre)
    print("Correspondances au même indice :", nb_conformes)
    print("Empreintes divergentes :", len(divergences))
    print("Indices divergents (30 premiers) :", divergences[:30])
    print("Formats invalides :", len(formats))
    print("Images manquantes :", manquantes)
    print("Images supplémentaires :", supplementaires)
    print("Durée relecture et hachage (s) :", round(duree_verification, 3))
    valide = (
        erreurs_lecture == 0 and duree_capture >= duree_cible
        and nombre == n and not divergences and not formats
    )
    print("TEST C2 ENREGISTREMENT ET INTEGRITE VALIDÉ" if valide
          else "TEST C2 ENREGISTREMENT ET INTEGRITE NON VALIDÉ")
    return valide


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--duree", type=float, default=10)
    args = parser.parse_args()
    if args.camera < 0 or not math.isfinite(args.duree) or not 1 <= args.duree <= 120:
        parser.error("Caméra >= 0 et durée entre 1 et 120 secondes.")
    # Aucun fichier vidéo personnel n'est conservé ni transmis.
    # Le répertoire est privé et supprimé à la fin normale, même en cas d'erreur.
    try:
        with TemporaryDirectory(prefix="dashcam_c2_") as dossier:
            valide = experimenter(Path(dossier) / "camera.mkv", args.camera, args.duree)
    except (RuntimeError, OSError, cv2.error) as erreur:
        print("TEST C2 NON VALIDÉ :", erreur)
        return 1
    print("Vidéo temporaire supprimée.")
    return 0 if valide else 1


if __name__ == "__main__":
    raise SystemExit(main())
