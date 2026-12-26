"""Inventaire local des trajets récupérables et exclusion des traitements concurrents."""

import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from threading import Lock
from uuid import UUID

from dashcam.configuration import DOSSIER_STOCKAGE_LOCAL


_verrou = Lock()
_trajets_actifs = set()


def identifiant_valide(trajet_id):
    """Accepter uniquement les UUID canoniques, jamais un chemin arbitraire."""
    try:
        return isinstance(trajet_id, str) and str(UUID(trajet_id)) == trajet_id
    except (ValueError, TypeError, AttributeError):
        return False


@contextmanager
def reserver_trajet(trajet_id):
    """Un seul traitement d'un trajet à la fois dans ce processus Python."""
    if not identifiant_valide(trajet_id):
        raise ValueError("Identifiant de trajet invalide.")
    with _verrou:
        if trajet_id in _trajets_actifs:
            raise RuntimeError("Ce trajet est déjà en cours de traitement.")
        _trajets_actifs.add(trajet_id)
    try:
        yield
    finally:
        with _verrou:
            _trajets_actifs.discard(trajet_id)


def trajet_actif(trajet_id):
    with _verrou:
        return trajet_id in _trajets_actifs


def lire_trajet_recuperable(chemin, conducteur_id, vehicule_id=None):
    """Lire les métadonnées et la file, sans créer ni modifier la base."""
    chemin = Path(chemin)
    if (
        chemin.suffix != ".db" or chemin.is_symlink()
        or not identifiant_valide(chemin.stem) or not chemin.is_file()
    ):
        return None

    with closing(sqlite3.connect(
        chemin.resolve().as_uri() + "?mode=ro", uri=True, timeout=1
    )) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        ligne = db.execute("""
            SELECT trajet_id, conducteur_id, vehicule_id, date_fin,
                   nombre_images, statut
            FROM metadonnees_trajet WHERE id = 1
        """).fetchone()
        if ligne is None:
            return None
        trajet = dict(ligne)
        if (
            trajet["trajet_id"] != chemin.stem
            or trajet["conducteur_id"] != conducteur_id
            or (vehicule_id is not None and trajet["vehicule_id"] != vehicule_id)
            or trajet["statut"] not in ("fin_acquisition", "synchronisation")
        ):
            return None
        n = trajet["nombre_images"]
        if not isinstance(n, int) or n <= 0:
            return None
        if datetime.fromisoformat(trajet["date_fin"]).utcoffset() is None:
            return None
        compte, invalides = db.execute("""
            SELECT COUNT(*), COALESCE(SUM(CASE
                WHEN trajet_id <> ? OR numero_image < 0 OR numero_image >= ?
                THEN 1 ELSE 0 END), 0)
            FROM empreinte_en_attente
        """, (trajet["trajet_id"], n)).fetchone()
        if invalides or compte > n:
            return None
        trajet["empreintes_restantes"] = compte
        return trajet


def lister_trajets_recuperables(conducteur_id, vehicule_id=None, dossier=None):
    """Ne pas exposer les trajets tiers, actifs, terminés ou non finalisables.

    Un fichier illisible ou ancien est ignoré ; il n'est jamais supprimé.
    Une file vide reste récupérable si un RPC doit encore être confirmé.
    """
    dossier = Path(dossier) if dossier is not None else DOSSIER_STOCKAGE_LOCAL
    resultats = []
    for chemin in dossier.glob("*.db"):
        if trajet_actif(chemin.stem):
            continue
        try:
            trajet = lire_trajet_recuperable(chemin, conducteur_id, vehicule_id)
        except (sqlite3.Error, OSError, ValueError, TypeError):
            continue
        if trajet is not None and not trajet_actif(chemin.stem):
            resultats.append(trajet)
    return sorted(resultats, key=lambda t: (
        datetime.fromisoformat(t["date_fin"]), t["trajet_id"]
    ), reverse=True)
