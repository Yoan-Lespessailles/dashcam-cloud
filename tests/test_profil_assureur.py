"""Tests unitaires du contrôle du profil assureur (sans accès cloud)."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

from dashcam.profil_assureur import verifier_profil_assureur


UID = "6819673b-9b2f-4f25-94ba-922b21606973"
AUTRE = "e86e78cf-17e3-48ee-9c02-250f9fe018ce"


class TestProfilAssureur(unittest.TestCase):

    def setUp(self):
        self.client = MagicMock()
        self.requete = (
            self.client.table.return_value.select.return_value
            .eq.return_value.limit.return_value
        )

    def reponse(self, data):
        self.requete.execute.return_value = SimpleNamespace(data=data)

    def test_01_profil_valide(self):
        self.reponse([{"id": UID}])
        self.assertTrue(verifier_profil_assureur(self.client, UID))
        self.client.table.assert_called_once_with("assureur")
        self.client.table.return_value.select.assert_called_once_with("id")
        self.client.table.return_value.select.return_value.eq.assert_called_once_with(
            "id", UID
        )

    def test_02_absence_profil(self):
        self.reponse([])
        self.assertFalse(verifier_profil_assureur(self.client, UID))

    def test_03_profil_autre_identite(self):
        self.reponse([{"id": AUTRE}])
        with self.assertRaises(RuntimeError):
            verifier_profil_assureur(self.client, UID)

    def test_04_reponse_multiple(self):
        self.reponse([{"id": UID}, {"id": UID}])
        with self.assertRaises(RuntimeError):
            verifier_profil_assureur(self.client, UID)

    def test_05_reponse_malformee(self):
        for data in (None, {}, [{"email": "test@example.com"}], [None]):
            with self.subTest(data=data):
                self.reponse(data)
                with self.assertRaises(RuntimeError):
                    verifier_profil_assureur(self.client, UID)

    def test_06_erreur_cloud(self):
        self.requete.execute.side_effect = TimeoutError("Cloud indisponible")
        with self.assertRaises(TimeoutError):
            verifier_profil_assureur(self.client, UID)

    def test_07_identifiant_invalide(self):
        with self.assertRaises(ValueError):
            verifier_profil_assureur(self.client, "invalide")
        self.client.table.assert_not_called()

    def test_08_identifiant_uuid(self):
        self.reponse([{"id": UID}])
        self.assertTrue(verifier_profil_assureur(self.client, UUID(UID)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
