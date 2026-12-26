"""Tests de lecture paginée, filtrage et présentation des métadonnées."""
import unittest
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from uuid import uuid4

from dashcam.historique import (
    lire_historique, TAILLE_PAGE, formater_date, formater_duree_trajet,
    libelle_statut, libelle_vehicule, nombre_declare
)


class ClientFictif:
    def __init__(self, lignes):
        self.lignes = lignes
        self.appels = []
        self.echec = False
        self.ignorer_filtres = False

    def table(self, nom):
        self.appels.append(("table", nom))
        return Requete(self)


class Requete:
    def __init__(self, client):
        self.client = client
        self.lignes = list(client.lignes)
        self.tris = []
        self.bornes = None

    def select(self, champs):
        self.client.appels.append(("select", champs))
        return self

    def eq(self, champ, valeur):
        self.client.appels.append(("eq", champ, valeur))
        if not self.client.ignorer_filtres:
            self.lignes = [x for x in self.lignes if x[champ] == valeur]
        return self

    def is_(self, champ, valeur):
        self.client.appels.append(("is", champ, valeur))
        if not self.client.ignorer_filtres:
            self.lignes = [x for x in self.lignes if x[champ] is None]
        return self

    def order(self, champ, desc=False, **kwargs):
        self.client.appels.append(("order", champ, desc))
        self.tris.append((champ, desc))
        return self

    def range(self, debut, fin):
        self.client.appels.append(("range", debut, fin))
        self.bornes = (debut, fin)
        return self

    def execute(self):
        if self.client.echec:
            raise ConnectionError("Réseau indisponible")
        for champ, desc in reversed(self.tris):
            self.lignes.sort(key=lambda t: t[champ], reverse=desc)
        debut, fin = self.bornes
        return SimpleNamespace(data=self.lignes[debut:fin+1])


class TestHistorique(unittest.TestCase):
    def setUp(self):
        self.c1, self.c2, self.v1, self.v2 = [str(uuid4()) for _ in range(4)]
        self.lignes = []
        for i in range(25):
            debut = datetime(2026, 12, 26, tzinfo=timezone.utc) + timedelta(seconds=i)
            self.lignes.append(dict(
                id=str(uuid4()), conducteur_id=self.c1,
                vehicule_id=self.v1 if i % 2 == 0 else self.v2,
                date_debut=debut.isoformat(), date_fin=None,
                date_expiration=None, nombre_images=None,
                statut=["en_cours", "synchronisation", "termine", "expire", None][i % 5]
            ))
        self.tiers = dict(self.lignes[0], id=str(uuid4()), conducteur_id=self.c2)
        self.client = ClientFictif([self.tiers, *self.lignes])

    def test_01_tri_et_pagination(self):
        ids = []
        for p, attendu, suite in [(0, 10, True), (1, 10, True), (2, 5, False)]:
            lignes, suivante = lire_historique(self.client, self.c1, page=p)
            self.assertEqual(len(lignes), attendu)
            self.assertEqual(suivante, suite)
            ids.extend(x["id"] for x in lignes)
        self.assertEqual(ids, [x["id"] for x in reversed(self.lignes)])
        self.assertIn(("range", 0, TAILLE_PAGE), self.client.appels)
        self.assertIn(("order", "id", True), self.client.appels)

    def test_02_filtres(self):
        r, _ = lire_historique(self.client, self.c1, statut="termine", vehicule_id=self.v1)
        self.assertEqual(r, [x for x in reversed(self.lignes)
                             if x["statut"] == "termine" and x["vehicule_id"] == self.v1])
        self.assertIn(("eq", "conducteur_id", self.c1), self.client.appels)
        self.assertIn(("eq", "statut", "termine"), self.client.appels)
        self.assertIn(("eq", "vehicule_id", self.v1), self.client.appels)

    def test_03_ancien_et_vide(self):
        r, _ = lire_historique(self.client, self.c1, statut="ancien")
        self.assertEqual(len(r), 5)
        self.assertTrue(all(x["statut"] is None for x in r))
        self.assertEqual(lire_historique(self.client, str(uuid4())), ([], False))

    def test_04_recherche_exacte_et_isolation(self):
        t = self.lignes[3]
        self.assertEqual(lire_historique(self.client, self.c1, trajet_id=t["id"]), ([t], False))
        self.assertEqual(lire_historique(self.client, self.c2, trajet_id=t["id"]), ([], False))
        self.client.ignorer_filtres = True
        with self.assertRaises(RuntimeError):
            lire_historique(self.client, self.c2)

    def test_05_parametres_invalides(self):
        for kwargs in ({"page": -1}, {"page": 1.5}, {"statut": "faux"},
                       {"vehicule_id": "../x"}, {"trajet_id": "abc"}):
            with self.assertRaises(ValueError):
                lire_historique(self.client, self.c1, **kwargs)
        with self.assertRaises(ValueError):
            lire_historique(self.client, "invalide")
        self.assertFalse(self.client.appels)

    def test_06_erreur_cloud(self):
        self.client.echec = True
        with self.assertRaises(ConnectionError):
            lire_historique(self.client, self.c1)

    def test_07_dates_et_duree(self):
        self.assertEqual(formater_date("2026-12-26T09:00:00+01:00"),
                         "26/12/2026 à 08:00:00 UTC")
        self.assertEqual(formater_duree_trajet("2026-12-26T09:00:00+01:00",
                                              "2026-12-26T08:01:05+00:00"), "00:01:05")
        self.assertEqual(formater_duree_trajet("2026-12-26T08:00:00+00:00", None), "Non disponible")
        self.assertEqual(formater_duree_trajet("2026-12-26T09:00:00+00:00",
                                              "2026-12-26T08:00:00+00:00"), "Non disponible")
        self.assertEqual(formater_date("2026-12-26T09:00:00"), "Non renseignée")

    def test_08_statuts_vehicules_et_compteurs(self):
        self.assertEqual(libelle_statut(None), "Ancien trajet (statut non renseigné)")
        self.assertEqual(libelle_statut("expire"), "Expiré")
        self.assertEqual(libelle_statut("termine"), "Terminé")
        self.assertEqual(libelle_statut("inconnu"), "Statut inconnu")
        self.assertEqual(nombre_declare(None), "Non déclaré")
        self.assertEqual(nombre_declare(0), "0")
        self.assertEqual(nombre_declare(87), "87")
        vehicules = [dict(id=self.v1, marque="Volkswagen", modele="Golf", immatriculation="TEST")]
        self.assertEqual(libelle_vehicule(self.v1, vehicules), "Volkswagen Golf - TEST")
        self.assertEqual(libelle_vehicule(self.v2, vehicules), "Véhicule non accessible")

if __name__ == "__main__":
    unittest.main(verbosity=2)
