"""Tests isolés du diagnostic A5, sans cloud ni interface."""
import copy
import unittest

from dashcam.alignement import analyser_alignement
from dashcam.diagnostic_assureur import preparer_diagnostic


def fabriquer(reference, video):
    return {
        "verdict": "CONFORME" if reference == video else "NON CONFORME",
        "images_attendues": len(reference),
        "images_analysees": len(video),
        "alignement": analyser_alignement(list(reference), list(video)),
    }


class TestDiagnosticAssureur(unittest.TestCase):
    def diagnostic(self, ref, video):
        r = fabriquer(ref, video)
        avant = copy.deepcopy(r)
        bilan = preparer_diagnostic(r)
        self.assertEqual(r, avant)
        self.assertEqual(bilan["correspondances"] + bilan["suppressions"]
                         + bilan["remplacements_reference"], len(ref))
        self.assertEqual(bilan["correspondances"] + bilan["insertions"]
                         + bilan["remplacements_video"], len(video))
        return bilan

    def test_01_conforme(self):
        d = self.diagnostic("ABC", "ABC")
        self.assertEqual(d["correspondances"], 3)
        self.assertEqual(d["anomalies"], [])

    def test_02_remplacement(self):
        d = self.diagnostic("ABC", "ADC")
        self.assertEqual(d["correspondances"], 2)
        self.assertEqual(d["blocs_remplacement"], 1)
        self.assertEqual(d["remplacements_reference"], 1)
        self.assertEqual(d["remplacements_video"], 1)
        self.assertEqual(d["anomalies"][0]["Indices référence"], "1")
        self.assertEqual(d["anomalies"][0]["Indices vidéo"], "1")

    def test_03_suppression_milieu(self):
        d = self.diagnostic("ABC", "AC")
        self.assertEqual(d["correspondances"], 2)
        self.assertEqual(d["suppressions"], 1)
        self.assertEqual(d["anomalies"][0]["Indices référence"], "1")
        self.assertEqual(d["anomalies"][0]["Indices vidéo"], "—")

    def test_04_insertion_milieu(self):
        d = self.diagnostic("ABC", "ABDC")
        self.assertEqual(d["correspondances"], 3)
        self.assertEqual(d["insertions"], 1)
        self.assertEqual(d["anomalies"][0]["Indices référence"], "—")
        self.assertEqual(d["anomalies"][0]["Indices vidéo"], "2")

    def test_05_remplacement_tailles_differentes(self):
        d = self.diagnostic("ABCDE", "AXE")
        self.assertEqual(d["blocs_remplacement"], 1)
        self.assertEqual(d["remplacements_reference"], 3)
        self.assertEqual(d["remplacements_video"], 1)
        self.assertEqual(d["suppressions"], 0)
        self.assertEqual(d["anomalies"][0]["Indices référence"], "1 à 3")

    def test_06_suppression_fin(self):
        d = self.diagnostic("ABCDE", "ABC")
        self.assertEqual(d["suppressions"], 2)
        self.assertEqual(d["anomalies"][0]["Indices référence"], "3 à 4")

    def test_07_reordonnancement(self):
        d = self.diagnostic("ABC", "ACB")
        self.assertTrue(d["reordonnancement_possible"])
        self.assertEqual(d["correspondances"], 2)

    def test_08_repetitions(self):
        d = self.diagnostic("AABB", "ABB")
        self.assertEqual(d["suppressions"], 1)
        self.assertEqual(d["correspondances"], 3)

    def test_09_verification_impossible(self):
        with self.assertRaises(ValueError):
            preparer_diagnostic({"verdict": "VERIFICATION IMPOSSIBLE"})

    def test_10_alignement_absent(self):
        r = fabriquer("ABC", "ABC")
        r.pop("alignement")
        with self.assertRaises(ValueError):
            preparer_diagnostic(r)

    def test_11_alignement_discontinu(self):
        r = fabriquer("ABC", "AC")
        r["alignement"]["operations"][1]["debut_reference"] = 0
        with self.assertRaises(ValueError):
            preparer_diagnostic(r)

    def test_12_alignement_incomplet(self):
        r = fabriquer("ABC", "AC")
        r["alignement"]["operations"].pop()
        with self.assertRaises(ValueError):
            preparer_diagnostic(r)

    def test_13_verdict_incoherent(self):
        r = fabriquer("ABC", "AC")
        r["verdict"] = "CONFORME"
        with self.assertRaises(ValueError):
            preparer_diagnostic(r)

    def test_14_operation_invalide(self):
        r = fabriquer("ABC", "AC")
        r["alignement"]["operations"][1]["operation"] = "insert"
        with self.assertRaises(ValueError):
            preparer_diagnostic(r)


if __name__ == "__main__":
    unittest.main(verbosity=2)
