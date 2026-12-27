"""A7 : rejouer les suites stables, sans benchmarks ni coupure Wi-Fi réelle.
À lancer depuis la racine du dépôt avec les deux serveurs Streamlit actifs.
"""
import argparse
import csv
import importlib.util
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree as ET

RACINE = Path(__file__).resolve().parents[1]
RESULTATS = RACINE / "tests/resultats/interface_non_regression"

# Liste explicite : aucun test dépendant d'un ancien UUID ou d'une intervention manuelle.
# Les scripts à assertions sont lancés comme modules, sans -O ; les tests unittest
# sont également dotés de leur propre point d'entrée.
PYTHON = (
    ("lecture_empreintes", 7, False),
    ("suivi_trajet", 5, False),
    ("etat_cloud", 4, False),
    ("reprise_interface", 6, True),
    ("historique", 8, True),
    ("alignement", 10, False),
    ("references_invalides", 12, False),
    ("profil_assureur", 8, True),
    ("consultation_assureur", 11, True),
    ("selection_video", 12, True),
    ("verification_assureur", 10, True),
    ("diagnostic_assureur", 14, True),
    ("interface_diagnostic", 3, True),
)
# Code, dossier, fichier, nombre de cas attendus.
ROBOT = (
    ("ENV", "interface", "environnement", 1),
    ("I1", "interface", "authentification", 9),
    ("I2", "interface", "acquisition", 13),
    ("I3", "interface", "lancement", 3),
    ("I4", "interface", "suivi", 4),
    ("I5", "interface", "arret", 2),
    ("I6", "interface", "reseau", 2),
    ("I7", "interface", "reprise", 3),
    ("I8", "interface", "historique", 5),
    ("A1", "interface_assureur", "authentification", 9),
    ("A2", "interface_assureur", "consultation", 6),
    ("A3", "interface_assureur", "selection_video", 9),
    ("A4", "interface_assureur", "verification_integrite", 7),
    ("A5", "interface_assureur", "diagnostic_integrite", 6),
    ("A6", "interface_bout_en_bout", "bout_en_bout", 1),
)


def verifier_prerequis():
    from dotenv import load_dotenv
    load_dotenv(RACINE / ".env")
    variables = ["SUPABASE_URL", "SUPABASE_KEY"] + [
        f"SUPABASE_{champ}_{role}" for role in ("C1", "C2", "A")
        for champ in ("EMAIL", "PASSWORD")]
    manquantes = [v for v in variables if not os.getenv(v)]
    if manquantes:
        raise RuntimeError("Variables manquantes : " + ", ".join(manquantes))
    for module in ("cv2", "supabase", "streamlit", "robot", "Browser"):
        if importlib.util.find_spec(module) is None:
            raise RuntimeError(f"Dépendance absente : {module} (activer .venv)")
    chemins = [RACINE / f"tests/test_{nom}.py" for nom, _, _ in PYTHON]
    chemins += [RACINE / f"tests/{dossier}/test_{nom}.robot" for _, dossier, nom, _ in ROBOT]
    absents = [str(p.relative_to(RACINE)) for p in chemins if not p.is_file()]
    if absents:
        raise RuntimeError("Fichiers absents : " + ", ".join(absents))
    for port in (8501, 8502):
        try:
            with urlopen(f"http://localhost:{port}/_stcore/health", timeout=5) as r:
                if r.status != 200 or r.read().strip() != b"ok":
                    raise RuntimeError("Réponse inattendue")
        except Exception as erreur:
            raise RuntimeError(f"Serveur Streamlit non disponible sur le port {port}") from erreur


def git(*args):
    r = subprocess.run(["git", *args], cwd=RACINE, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else "inconnu"


def executer(commande, journal, timeout):
    env = os.environ.copy()
    # Empêcher la désactivation des assertions et les filtres Robot hérités.
    for cle in ("PYTHONOPTIMIZE", "ROBOT_OPTIONS", "REBOT_OPTIONS"):
        env.pop(cle, None)
    env["PYTHONUNBUFFERED"] = "1"
    with journal.open("w", encoding="utf-8") as flux:
        p = subprocess.Popen(commande, cwd=RACINE, env=env, stdout=flux,
                             stderr=subprocess.STDOUT, start_new_session=True)
        try:
            return p.wait(timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as erreur:
            # Le groupe contient également les éventuels sous-processus navigateur.
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                p.wait()
            if isinstance(erreur, KeyboardInterrupt):
                raise
            return 124


def lire_robot(xml):
    """Compter les cas réellement enregistrés, pas seulement le code de sortie."""
    racine = ET.parse(xml).getroot()
    statuts = [test.find("status").get("status") for test in racine.iter("test")]
    return tuple(statuts.count(nom) for nom in ("PASS", "FAIL", "SKIP"))


def bilan_python(journal, attendu, unittest, code):
    if not unittest:
        # Un script à assertions ne fournit pas de compteur standard machine-readable.
        # Le nombre de scénarios est documenté ; le verdict repose sur son code retour.
        return (attendu if code == 0 else None, None, None, code == 0)
    contenu = journal.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"^Ran (\d+) tests? in ", contenu, re.MULTILINE)
    if not match:
        return None, None, None, False
    total = int(match.group(1))
    def nombre(cle):
        m = re.search(rf"\b{cle}=(\d+)\b", contenu)
        return int(m.group(1)) if m else 0
    echecs = nombre("failures") + nombre("errors") + nombre("unexpected successes")
    ignores = nombre("skipped") + nombre("expected failures")
    succes = total - echecs - ignores
    return succes, echecs, ignores, code == 0 and total == attendu and echecs == ignores == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--essai", type=int, default=1)
    parser.add_argument("--liste", action="store_true", help="Afficher le plan sans exécuter les tests.")
    args = parser.parse_args()
    if args.essai < 1:
        parser.error("--essai doit être positif")
    if args.liste:
        for nom, n, _ in PYTHON:
            print(f"Python  {nom:<30} {n:>3} scénarios")
        for code, dossier, nom, n in ROBOT:
            print(f"Robot   {code:<5} {dossier}/test_{nom}.robot ({n})")
        print(f"Total : {len(PYTHON)} modules Python, {len(ROBOT)} suites Robot ; "
              f"{sum(x[1] for x in PYTHON)} scénarios Python et {sum(x[3] for x in ROBOT)} tests Robot.")
        return 0
    dossier = RESULTATS / f"essai_{args.essai}"
    if dossier.exists():
        parser.error(f"Essai déjà présent : {dossier}. Choisir un autre numéro.")
    if not __debug__:
        parser.error("Ne pas lancer Python avec -O.")
    try:
        verifier_prerequis()
    except (RuntimeError, ImportError) as erreur:
        print(f"PRÉREQUIS NON VALIDÉS : {erreur}", file=sys.stderr)
        return 2
    commit = git("rev-parse", "HEAD")
    branche = git("branch", "--show-current")
    modifie = bool(git("status", "--porcelain"))
    details = dossier / "details"
    details.mkdir(parents=True, exist_ok=False)
    debut = datetime.now(timezone.utc).isoformat()
    chrono = time.monotonic()
    lignes = []
    interrompu = False
    print(f"=== A7 — Non-régression globale — essai {args.essai} ===", flush=True)
    print(f"Branche : {branche} | commit de base : {commit}", flush=True)
    print("Ne pas utiliser les interfaces ni créer de trajet pendant la campagne.", flush=True)

    def lancer(type_test, nom, attendu, commande, repertoire, unittest=False):
        repertoire.mkdir(parents=True, exist_ok=True)
        journal = repertoire / "console.txt"
        print(f"\n[{len(lignes)+1}/{len(PYTHON)+len(ROBOT)}] {type_test} - {nom}", flush=True)
        t = time.monotonic()
        code = executer(commande, journal, timeout=600 if type_test == "Robot" else 180)
        if type_test == "Robot":
            try:
                ok, ko, ignores = lire_robot(repertoire / "output.xml")
                valide = code == 0 and ok == attendu and ko == ignores == 0
            except (OSError, ET.ParseError, AttributeError):
                ok = ko = ignores = None
                valide = False
        else:
            ok, ko, ignores, valide = bilan_python(journal, attendu, unittest, code)
        if code == 124:
            valide = False
        verdict = "VALIDÉ" if valide else "ÉCHEC"
        ligne = dict(type=type_test, suite=nom, attendus=attendu, reussis=ok,
                     echecs=ko, ignores=ignores, code_retour=code,
                     duree_s=round(time.monotonic()-t, 3), verdict=verdict)
        lignes.append(ligne)
        print(f"{verdict} | réussis : {ok if ok is not None else 'non mesuré'}/{attendu} | "
              f"code : {code} | {ligne['duree_s']:.2f} s", flush=True)
        if not valide:
            print(f"Détails locaux : {journal.relative_to(RACINE)}", flush=True)

    try:
        for nom, attendu, unittest in PYTHON:
            lancer("Python", nom, attendu, [sys.executable, "-m", f"tests.test_{nom}"],
                   details / f"python_{nom}", unittest)
        for code, suite, nom, attendu in ROBOT:
            chemin = f"tests/{suite}/test_{nom}.robot"
            rep = details / f"robot_{code}"
            lancer("Robot", code, attendu,
                   [sys.executable, "-m", "robot", "--pythonpath", str(RACINE),
                    "--outputdir", str(rep), chemin], rep)
    except KeyboardInterrupt:
        interrompu = True
        print("\nCampagne interrompue ; bilan partiel conservé.", flush=True)
    total_suites = len(PYTHON) + len(ROBOT)
    valides = sum(x["verdict"] == "VALIDÉ" for x in lignes)
    ok_global = not interrompu and len(lignes) == valides == total_suites
    champs = ("type", "suite", "attendus", "reussis", "echecs", "ignores", "code_retour", "duree_s", "verdict")
    with (dossier / "bilan.csv").open("w", encoding="utf-8", newline="") as fichier:
        writer = csv.DictWriter(fichier, fieldnames=champs, delimiter=";")
        writer.writeheader()
        writer.writerows(lignes)
    textes = [f"A7 — NON-RÉGRESSION — ESSAI {args.essai}", f"Début UTC : {debut}",
              f"Branche : {branche}", f"Commit de base : {commit}",
              f"Arbre de travail non propre au départ : {'oui' if modifie else 'non'}", ""]
    for type_test, config, n_attendu in (("Python", PYTHON, sum(x[1] for x in PYTHON)),
                                        ("Robot", ROBOT, sum(x[3] for x in ROBOT))):
        groupe = [x for x in lignes if x["type"] == type_test]
        v = sum(x["verdict"] == "VALIDÉ" for x in groupe)
        n = sum(x["reussis"] or 0 for x in groupe)
        textes += [f"{type_test} : {v}/{len(config)} suites validées ; {n}/{n_attendu} scénarios validés comptabilisés."]
    textes += ["", *[f"{x['type']:6} {x['suite']:30} {x['verdict']:7} "
                    f"({x['reussis'] if x['reussis'] is not None else '?'}/{x['attendus']}) "
                    f"{x['duree_s']:.3f} s | retour={x['code_retour']}" for x in lignes], "",
               f"Suites exécutées : {len(lignes)}/{total_suites}",
               f"Suites validées : {valides}/{total_suites}",
               f"Durée totale : {time.monotonic()-chrono:.3f} s",
               "Les scripts Python à assertions sont comptabilisés par bloc en cas de succès ; "
               "un échec ne permet pas de connaître le nombre de cas réussis.",
               "NON-RÉGRESSION VALIDÉE" if ok_global else "NON-RÉGRESSION NON VALIDÉE"]
    bilan = "\n".join(textes) + "\n"
    (dossier / "bilan.txt").write_text(bilan, encoding="utf-8")
    print("\n" + bilan, end="")
    print("Résultats :", dossier.relative_to(RACINE))
    return 0 if ok_global else 1


if __name__ == "__main__":
    raise SystemExit(main())
