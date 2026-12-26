"""Contrôle du rendu Streamlit avec des résultats injectés, sans cloud."""
import unittest

from streamlit.testing.v1 import AppTest


class TestInterfaceDiagnostic(unittest.TestCase):
    def lancer(self, code_resultat):
        app = AppTest.from_string(
            "from dashcam.interface_verification import afficher_verdict\n"
            "from dashcam.alignement import analyser_alignement\n"
            + code_resultat + "\nafficher_verdict(resultat)"
        ).run()
        self.assertFalse(app.exception, str(app.exception))
        return app

    def test_01_verification_impossible_sans_diagnostic(self):
        app = self.lancer(
            "resultat = {'verdict': 'VERIFICATION IMPOSSIBLE', "
            "'motif': 'Référence incomplète.'}"
        )
        self.assertIn("Verdict : VÉRIFICATION IMPOSSIBLE",
                      [element.value for element in app.warning])
        self.assertIn("Référence incomplète.", [e.value for e in app.markdown])
        self.assertNotIn("Diagnostic après alignement",
                         [e.value for e in app.subheader])

    def test_02_diagnostic_invalide_preserve_verdict(self):
        app = self.lancer(
            "resultat = {'verdict': 'NON CONFORME', 'images_attendues': 3, "
            "'images_analysees': 3, 'images_conformes': 2, "
            "'nombre_divergences': 1, 'nombre_manquantes': 0, "
            "'nombre_supplementaires': 0, 'alignement': None}"
        )
        self.assertIn("Verdict : NON CONFORME", [e.value for e in app.error])
        self.assertIn("Diagnostic d'alignement indisponible.",
                      [e.value for e in app.warning])

    def test_03_suppression_localisee(self):
        app = self.lancer(
            "resultat = {'verdict': 'NON CONFORME', 'images_attendues': 3, "
            "'images_analysees': 2, 'images_conformes': 1, "
            "'nombre_divergences': 1, 'nombre_manquantes': 1, "
            "'nombre_supplementaires': 0, "
            "'alignement': analyser_alignement(list('ABC'), list('AC'))}"
        )
        textes = [e.value for e in app.markdown]
        self.assertIn("Correspondances ordonnées : 2", textes)
        self.assertIn("Anomalie 1 : Suppression | Référence : 1 | Vidéo : —",
                      textes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
