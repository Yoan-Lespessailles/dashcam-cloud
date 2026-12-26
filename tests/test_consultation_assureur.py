"""Tests unitaires de la consultation assureur, sans requêtes distantes."""
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

from dashcam.consultation_assureur import (
    lire_trajets_assureur, etat_reference, nom_conducteur, nom_vehicule,
)

C = str(UUID(int=100))
V = str(UUID(int=200))
T = str(UUID(int=1))
MAINTENANT = datetime(2026, 12, 26, tzinfo=timezone.utc)


def trajet(i=1, **kwargs):
    return dict(
        id=str(UUID(int=i)), conducteur_id=C, vehicule_id=V,
        statut="termine", date_debut="2026-12-25T10:00:00+00:00",
        date_fin="2026-12-25T10:01:00+00:00", nombre_images=3,
        date_expiration="2027-01-01T10:00:00+00:00", **{}
    ) | kwargs


class TestConsultationAssureur(unittest.TestCase):
    def setUp(self):
        self.client = MagicMock()
        self.tables = {nom: MagicMock() for nom in ("trajet", "conducteur", "vehicule")}
        self.client.table.side_effect = self.tables.__getitem__
        self.req = self.tables["trajet"].select.return_value
        for methode in ("eq", "is_", "order", "range"):
            getattr(self.req, methode).return_value = self.req
        self.reponse([trajet()])
        self.tables["conducteur"].select.return_value.in_.return_value.execute.return_value = SimpleNamespace(
            data=[dict(id=C, nom="Test", prenom="Conducteur1")]
        )
        self.tables["vehicule"].select.return_value.in_.return_value.execute.return_value = SimpleNamespace(
            data=[dict(id=V, marque="Volkswagen", modele="Golf", immatriculation="CT 564 YY")]
        )

    def reponse(self, data):
        self.req.execute.return_value = SimpleNamespace(data=data)

    def plaque(self, data):
        self.tables["vehicule"].select.return_value.eq.return_value.limit.return_value.execute.return_value = SimpleNamespace(data=data)

    def test_01_tri_pagination(self):
        self.reponse([trajet(i) for i in range(1, 12)])
        lignes, suivant = lire_trajets_assureur(self.client, page=2)
        self.assertEqual(len(lignes), 10)
        self.assertTrue(suivant)
        self.req.range.assert_called_once_with(20, 30)
        self.req.order.assert_any_call("date_debut", desc=True, nullsfirst=False)
        self.req.order.assert_any_call("id", desc=True)

    def test_02_filtres_combines(self):
        self.plaque([dict(id=V, immatriculation="CT 564 YY")])
        lignes, suivant = lire_trajets_assureur(
            self.client, trajet_id=T, conducteur_id=C,
            immatriculation=" ct 564 yy ", statut="termine"
        )
        self.assertEqual(len(lignes), 1)
        self.assertFalse(suivant)
        for champ, valeur in (("id", T), ("conducteur_id", C), ("vehicule_id", V), ("statut", "termine")):
            self.req.eq.assert_any_call(champ, valeur)

    def test_03_resultat_vide(self):
        self.reponse([])
        self.assertEqual(lire_trajets_assureur(self.client, trajet_id=T), ([], False))
        self.assertNotIn("conducteur", [c.args[0] for c in self.client.table.call_args_list])

    def test_04_plaque_absente(self):
        self.plaque([])
        self.assertEqual(lire_trajets_assureur(self.client, immatriculation="ABSENT"), ([], False))
        self.req.execute.assert_not_called()

    def test_05_plaque_ambigue(self):
        self.plaque([dict(id=V, immatriculation="CT 564 YY")]*2)
        with self.assertRaises(RuntimeError):
            lire_trajets_assureur(self.client, immatriculation="CT 564 YY")

    def test_06_ancien_trajet(self):
        self.reponse([trajet(statut=None, vehicule_id=None)])
        lignes, _ = lire_trajets_assureur(self.client, statut="ancien")
        self.req.is_.assert_called_once_with("statut", "null")
        self.assertEqual(nom_vehicule(lignes[0]), "Véhicule non accessible")

    def test_07_parametres_invalides(self):
        for kwargs in ({"trajet_id":"invalide"}, {"conducteur_id":"invalide"},
                       {"page":-1}, {"page":True}, {"statut":"inconnu"},
                       {"immatriculation":" "}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    lire_trajets_assureur(self.client, **kwargs)
        self.client.table.assert_not_called()

    def test_08_reponse_incoherente(self):
        self.reponse([trajet(2)])
        with self.assertRaises(RuntimeError):
            lire_trajets_assureur(self.client, trajet_id=T)
        self.reponse([trajet(), trajet()])
        with self.assertRaises(RuntimeError):
            lire_trajets_assureur(self.client)

    def test_09_cloud_indisponible(self):
        self.req.execute.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            lire_trajets_assureur(self.client)

    def test_10_metadonnees_associees(self):
        lignes, _ = lire_trajets_assureur(self.client)
        self.assertEqual(nom_conducteur(lignes[0]), "Conducteur1 Test")
        self.assertEqual(nom_vehicule(lignes[0]), "Volkswagen Golf - CT 564 YY")
        self.assertEqual(nom_conducteur({}), "Conducteur non accessible")

    def test_11_eligibilite(self):
        self.assertEqual(etat_reference(trajet(), MAINTENANT),
                         (True, "Référence potentiellement exploitable."))
        for changements in ({"statut":"en_cours"}, {"statut":"synchronisation"},
                            {"statut":"expire"}, {"statut":None}, {"date_expiration":None},
                            {"date_expiration":"invalide"},
                            {"date_expiration":"2026-12-26T00:00:00+00:00"},
                            {"nombre_images":0}, {"nombre_images":True}):
            with self.subTest(changements=changements):
                self.assertFalse(etat_reference(trajet(**changements), MAINTENANT)[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
