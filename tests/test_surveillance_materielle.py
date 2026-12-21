"""Lance la simulation existante et mesure les ressources de la machine.
À placer dans tests/ à côté de test_simulation_trois_threads.py.
"""
import argparse
import csv
import json
import platform
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import psutil


def optionnel(fonction, defaut=None):
    try:
        return fonction()
    except (OSError, RuntimeError, NotImplementedError, AttributeError,
            psutil.Error):
        return defaut


def temperatures():
    mesures = optionnel(lambda: psutil.sensors_temperatures(), {}) or {}
    return {
        f"temp_{groupe}_{s.label or i}_{i}_c": s.current
        for groupe, capteurs in mesures.items()
        for i, s in enumerate(capteurs)
    }


def disques():
    compteurs = optionnel(lambda: psutil.disk_io_counters(perdisk=True), {}) or {}
    # Les périphériques de bloc entiers évitent de compter les partitions
    # une deuxième fois. Les volumes virtuels peuvent rester présents.
    racine = Path("/sys/block")
    if racine.is_dir():
        noms = {p.name for p in racine.iterdir()
                if not p.name.startswith(("loop", "ram", "zram"))}
        return {k: v for k, v in compteurs.items() if k in noms}
    return compteurs


def arrondir(valeur):
    return round(valeur, 3) if valeur is not None else ""


def modele_cpu():
    try:
        for ligne in Path("/proc/cpuinfo").read_text().splitlines():
            if ligne.startswith("model name"):
                return ligne.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--essai", required=True, type=int)
    parser.add_argument("--intervalle", type=float, default=1.0,
                        help="Période de surveillance en secondes")
    parser.add_argument("--repos", type=float, default=10.0,
                        help="Durée de mesure avant la simulation")
    args = parser.parse_args()
    if args.intervalle <= 0 or args.repos < 0:
        parser.error("L'intervalle doit être positif et le repos non négatif.")

    dossier = Path(__file__).resolve().parent
    simulation = dossier / "test_simulation_trois_threads.py"
    if not simulation.is_file():
        parser.error(f"Script absent : {simulation}")
    sortie = dossier / "resultats" / "surveillance_materielle"
    sortie.mkdir(parents=True, exist_ok=True)
    csv_path = sortie / f"surveillance_essai_{args.essai}.csv"
    json_path = sortie / f"machine_essai_{args.essai}.json"
    log_path = sortie / f"simulation_essai_{args.essai}.txt"
    if any(p.exists() for p in (csv_path, json_path, log_path)):
        parser.error("Cet essai existe déjà. Choisir un autre numéro.")

    nb_cpu = psutil.cpu_count(logical=True) or 1
    noms_disques = sorted(disques())
    noms_temp = sorted(temperatures())
    partitions = optionnel(lambda: psutil.disk_partitions(all=False), []) or []
    info = {
        "essai": args.essai,
        "date": datetime.now().astimezone().isoformat(),
        "systeme": platform.platform(),
        "python": sys.version.split()[0],
        "psutil": psutil.__version__,
        "processeur": modele_cpu(),
        "coeurs_physiques": psutil.cpu_count(logical=False),
        "processeurs_logiques": nb_cpu,
        "ram_totale_mio": round(psutil.virtual_memory().total / 1024**2),
        "disques_observes": noms_disques,
        "montages": [{"device": p.device, "mountpoint": p.mountpoint,
                      "fstype": p.fstype} for p in partitions],
        "capteurs_temperature": noms_temp,
        "intervalle_s": args.intervalle,
        "repos_s": args.repos,
    }
    with json_path.open("x", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)

    champs = ["horodatage", "temps_s", "phase", "temps_simulation_s",
              "intervalle_reel_s", "cpu_total_pct", "cpu_coeur_max_pct",
              "cpu_simulation_pct", "cpu_surveillance_pct",
              "frequence_cpu_moy_mhz", "frequence_cpu_min_mhz",
              "ram_systeme_pct", "ram_disponible_mio", "ram_simulation_mio",
              "swap_utilise_mio", "swap_entree_kio_s", "swap_sortie_kio_s",
              "io_simulation_lecture_kio_s", "io_simulation_ecriture_kio_s"]
    champs += [f"cpu_{i}_pct" for i in range(nb_cpu)]
    champs += noms_temp
    for nom in noms_disques:
        champs += [f"disque_{nom}_lecture_kio_s", f"disque_{nom}_ecriture_kio_s",
                   f"disque_{nom}_occupe_pct"]

    observateur = psutil.Process()
    observateur.cpu_percent(None)
    psutil.cpu_percent(None, percpu=True)
    precedent_disques = disques()
    precedent_swap = psutil.swap_memory()
    precedent_io = None
    t0 = precedent = time.monotonic()
    t_simulation = None
    enfant = processus = None
    code = None
    print(f"Machine : {info['processeur']}", flush=True)
    print(f"Mesure au repos : {args.repos:g} s", flush=True)

    try:
        with csv_path.open("x", newline="", encoding="utf-8") as fichier, \
                log_path.open("x", encoding="utf-8") as journal:
            writer = csv.DictWriter(fichier, fieldnames=champs, delimiter=";")
            writer.writeheader()
            while True:
                maintenant = time.monotonic()
                # Le lancement suit un échantillonnage complet du repos.
                if enfant is None and maintenant - t0 >= args.repos:
                    enfant = subprocess.Popen(
                        [sys.executable, "-u", str(simulation),
                         "--essai", str(args.essai)],
                        cwd=dossier.parent, stdout=journal,
                        stderr=subprocess.STDOUT)
                    t_simulation = time.monotonic()
                    processus = psutil.Process(enfant.pid)
                    optionnel(lambda: processus.cpu_percent(None))
                    precedent_io = optionnel(processus.io_counters)
                    print(f"Simulation lancée (PID {enfant.pid}). "
                          f"Journal : {log_path}", flush=True)
                time.sleep(args.intervalle)
                maintenant = time.monotonic()
                dt = maintenant - precedent
                cpu = psutil.cpu_percent(None, percpu=True)
                mem = psutil.virtual_memory()
                swap = psutil.swap_memory()
                freqs = optionnel(lambda: psutil.cpu_freq(percpu=True), []) or []
                freq = [f.current for f in freqs if f.current is not None
                        and f.current > 0]
                ligne = {
                    "horodatage": datetime.now().astimezone().isoformat(),
                    "temps_s": arrondir(maintenant - t0),
                    "phase": "simulation" if enfant is not None else "repos",
                    "temps_simulation_s": arrondir(maintenant - t_simulation)
                        if t_simulation is not None else "",
                    "intervalle_reel_s": arrondir(dt),
                    "cpu_total_pct": arrondir(sum(cpu) / len(cpu)) if cpu else "",
                    "cpu_coeur_max_pct": arrondir(max(cpu)) if cpu else "",
                    "cpu_surveillance_pct": arrondir(observateur.cpu_percent(None)),
                    "frequence_cpu_moy_mhz": arrondir(sum(freq) / len(freq)) if freq else "",
                    "frequence_cpu_min_mhz": arrondir(min(freq)) if freq else "",
                    "ram_systeme_pct": mem.percent,
                    "ram_disponible_mio": arrondir(mem.available / 1024**2),
                    "swap_utilise_mio": arrondir(swap.used / 1024**2),
                    "swap_entree_kio_s": arrondir((swap.sin - precedent_swap.sin) / 1024 / dt),
                    "swap_sortie_kio_s": arrondir((swap.sout - precedent_swap.sout) / 1024 / dt),
                }
                ligne.update({f"cpu_{i}_pct": cpu[i] for i in range(min(nb_cpu, len(cpu)))})
                temp = temperatures()
                ligne.update({k: arrondir(temp.get(k)) for k in noms_temp})
                if processus is not None:
                    ligne["cpu_simulation_pct"] = arrondir(
                        optionnel(lambda: processus.cpu_percent(None)))
                    rss = optionnel(lambda: processus.memory_info().rss)
                    ligne["ram_simulation_mio"] = arrondir(rss / 1024**2 if rss is not None else None)
                    io = optionnel(processus.io_counters)
                    io_dt = min(dt, maintenant - t_simulation)
                    if io is not None and precedent_io is not None and io_dt > 0:
                        ligne["io_simulation_lecture_kio_s"] = arrondir(
                            (io.read_bytes - precedent_io.read_bytes) / 1024 / io_dt)
                        ligne["io_simulation_ecriture_kio_s"] = arrondir(
                            (io.write_bytes - precedent_io.write_bytes) / 1024 / io_dt)
                    precedent_io = io
                actuels = disques()
                for nom in noms_disques:
                    a, p = actuels.get(nom), precedent_disques.get(nom)
                    if a is None or p is None:
                        continue
                    ligne[f"disque_{nom}_lecture_kio_s"] = arrondir((a.read_bytes-p.read_bytes)/1024/dt)
                    ligne[f"disque_{nom}_ecriture_kio_s"] = arrondir((a.write_bytes-p.write_bytes)/1024/dt)
                    if hasattr(a, "busy_time") and hasattr(p, "busy_time"):
                        ligne[f"disque_{nom}_occupe_pct"] = arrondir((a.busy_time-p.busy_time)/10/dt)
                writer.writerow(ligne)
                fichier.flush()
                precedent, precedent_swap, precedent_disques = maintenant, swap, actuels
                if enfant is not None:
                    code = enfant.poll()
                    if code is not None:
                        break
    except KeyboardInterrupt:
        print("Surveillance interrompue.", flush=True)
        if enfant is not None and enfant.poll() is None:
            enfant.terminate()
            try:
                enfant.wait(timeout=5)
            except subprocess.TimeoutExpired:
                enfant.kill()
                enfant.wait()
        code = 130
    finally:
        if enfant is not None and enfant.poll() is None:
            enfant.terminate()
            try:
                enfant.wait(timeout=5)
            except subprocess.TimeoutExpired:
                enfant.kill()
                enfant.wait()
        print(f"CSV : {csv_path}\nMachine : {json_path}\nJournal : {log_path}", flush=True)
    print(f"Code de sortie de la simulation : {code}", flush=True)
    return code if code is not None else 1


if __name__ == "__main__":
    sys.exit(main())
