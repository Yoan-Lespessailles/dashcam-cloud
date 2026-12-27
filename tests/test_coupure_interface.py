"""Pannes injectées dans le transport et vérification sur le vrai Supabase."""
import hashlib
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from dashcam.authentification import connecter_utilisateur
from dashcam.configuration import charger_configuration_supabase
from dashcam.gestionnaire_trajet import GestionnaireTrajet
from dashcam.stockage_cloud import StockageCloud
from tests.interface.ressources import verification_cloud, verification_locale
from tests.interface.ressources.verification_reseau import (
    lire_file_locale, lire_nombre_cloud, verifier_accumulation,
)


def attendre(g, condition, delai=20):
    limite = time.monotonic() + delai
    while time.monotonic() < limite:
        etat = g.lire_etat()
        if condition(etat):
            return etat
        if g.est_termine():
            raise AssertionError(f"Trajet terminé trop tôt : {g.recuperer_resultat()}")
        time.sleep(0.1)
    raise AssertionError(f"Délai dépassé : {g.lire_etat()}")


def executer_cas(client, conducteur, vehicule, chemin, reference, scenario):
    g = GestionnaireTrajet(client, conducteur, vehicule, mode_test_reseau=True)
    g.demarrer("txt", chemin.name, chemin.read_bytes(), 30)
    etat = attendre(g, lambda e: e["empreintes_confirmees"] >= 15)
    identifiant = etat["trajet_id"]
    assert g.simuler_coupure(True)
    try:
        etat = attendre(g, lambda e: e["etat_cloud"] == "indisponible")
        cloud_avant = lire_nombre_cloud(identifiant)
        file_avant = lire_file_locale(identifiant)
        traitees_avant = etat["empreintes_traitees"]
        attendre(g, lambda e: e["empreintes_traitees"] >= traitees_avant + 30)
        verifier_accumulation(identifiant, file_avant, cloud_avant)
        if scenario != "pendant":
            assert g.demander_arret()
            attendre(g, lambda e: e["statut"] == "synchronisation")
        if scenario != "prolongee":
            assert g.simuler_coupure(False)
            if scenario == "pendant":
                reprise = attendre(g, lambda e: (
                    e["etat_cloud"] == "disponible"
                    and e["nombre_reprises_cloud"] >= 1
                    and e["empreintes_confirmees"] > cloud_avant
                ))
                print("Reprise observée :", reprise["empreintes_confirmees"])
        limite = time.monotonic() + 85
        while not g.est_termine() and time.monotonic() < limite:
            time.sleep(0.1)
        assert g.est_termine()
        r = g.recuperer_resultat()
        n = r["images_traitees"]
        print("Scénario :", scenario)
        print("Traitées :", n, "Confirmées :", r["empreintes_confirmees"],
              "Restantes :", r["empreintes_restantes"])
        print("Échecs lots :", r["nombre_echecs"], "Échecs RPC :", r["nombre_echecs_rpc"],
              "Reprises :", r["nombre_reprises_cloud"])
        assert 0 < n <= len(reference)
        if scenario == "prolongee":
            assert r["arret_volontaire"]
            assert r["statut_local"] == "fin_acquisition"
            assert r["empreintes_restantes"] > 0
            assert r["empreintes_confirmees"] + r["empreintes_restantes"] == n
            assert lire_file_locale(identifiant) == r["empreintes_restantes"]
            distant = StockageCloud(client).recuperer_empreintes(identifiant)
            assert [x["numero_image"] for x in distant] == list(range(len(distant)))
            assert [x["hash"] for x in distant] == reference[:len(distant)]
            # Une réponse perdue peut laisser un lot à la fois sur le cloud
            # et en file locale ; il ne doit pas être supprimé sans confirmation.
            assert r["empreintes_confirmees"] <= len(distant) <= n
            import sqlite3
            from contextlib import closing
            from dashcam.configuration import DOSSIER_STOCKAGE_LOCAL
            p = DOSSIER_STOCKAGE_LOCAL / f"{identifiant}.db"
            with closing(sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                rest = db.execute("SELECT numero_image, hash FROM empreinte_en_attente ORDER BY numero_image").fetchall()
                assert rest == list(enumerate(reference[r["empreintes_confirmees"]:n], start=r["empreintes_confirmees"]))
                assert db.execute("SELECT statut, nombre_images FROM metadonnees_trajet").fetchone() == ("fin_acquisition", n)
            assert StockageCloud(client).recuperer_trajet(identifiant)["statut"] == "en_cours"
            print("Trajet à reprendre (I7) :", identifiant)
        else:
            assert r["statut_local"] == "termine"
            assert r["nombre_reprises_cloud"] >= 1
            assert r["empreintes_confirmees"] == n
            assert r["empreintes_restantes"] == 0
            assert r["arret_volontaire"] == (scenario == "arret")
            assert (n == len(reference)) if scenario == "pendant" else (n < len(reference))
            trajet = verification_cloud.verifier_trajet_cloud(identifiant, reference[:n])
            verification_locale.verifier_trajet_local(trajet)
        print(f"I6 - {scenario} : VALIDÉ")
    finally:
        if not g.est_termine():
            g.simuler_coupure(False)
            g.demander_arret()


def main():
    charger_configuration_supabase()
    client, utilisateur = connecter_utilisateur(os.environ["SUPABASE_EMAIL_C1"], os.environ["SUPABASE_PASSWORD_C1"])
    vehicules = StockageCloud(client).recuperer_vehicules()
    assert vehicules
    with TemporaryDirectory() as dossier:
        chemin = Path(dossier) / "empreintes.txt"
        reference = [hashlib.sha256(f"I6-{i}".encode()).hexdigest() for i in range(600)]
        chemin.write_text("\n".join(reference) + "\n", encoding="utf-8")
        for scenario in ("pendant", "arret", "prolongee"):
            executer_cas(client, utilisateur.id, vehicules[0]["id"], chemin, reference, scenario)
    print("TESTS DE COUPURE I6 VALIDÉS : 3 / 3")


if __name__ == "__main__":
    main()
