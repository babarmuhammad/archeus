"""Q5: installed size of PySide6 + shiboken6 in the scratch venv, and start-up of q5_child.py (card fyq853 rules).

Run ONLY with the scratch venv python. Writes one JSON file to the path given as argv[1].
Start-up: 3 cold runs and 3 warm runs. Cold = the scratch app's Qt cache folder cleared first, then one start.
Warm = the second start right after that cold start. Measure = parent spawn (time just before Popen) to the first
paint of the window, reported by the child. Load gate before every run: 5 CPU samples 2 s apart, median under 60 %,
free RAM over 4 GB; the load median is recorded next to each run.
"""
import json
import os
import shutil
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CHILD = os.path.join(HERE, "q5_child.py")
SITE = os.path.join(sys.prefix, "Lib", "site-packages")
APP_NAME = "archeus-a0c-q5-scratch"
ORG_NAME = "archeus-a0c-scratch"
CREATE_NO_WINDOW = 0x08000000
BELOW_NORMAL = 0x00004000
LOAD_LIMIT = 60
RAM_MIN_GB = 4.0
GATE_WAIT_S = 900
PS = ["powershell", "-NoProfile", "-Command"]


def tree_mb(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            total += os.path.getsize(os.path.join(root, name))
    return round(total / 2 ** 20, 1)


def median_or_none(values, digits):
    return round(statistics.median(values), digits) if values else None


def cache_dir():
    from PySide6.QtCore import QCoreApplication, QStandardPaths
    QCoreApplication.setOrganizationName(ORG_NAME)
    QCoreApplication.setApplicationName(APP_NAME)
    path = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
    if APP_NAME not in path:
        raise SystemExit("cache folder does not carry the scratch app name; not clearing: " + path)
    return path


def clear_cache():
    path = cache_dir()
    if os.path.isdir(path):
        shutil.rmtree(path)
    return os.path.relpath(path, os.environ.get("LOCALAPPDATA", os.path.dirname(path)))


def load_sample():
    loads = []
    for _ in range(5):
        out = subprocess.run(PS + ["(Get-CimInstance Win32_Processor | Select-Object -First 1).LoadPercentage"],
                             capture_output=True, text=True, timeout=60)
        loads.append(int(out.stdout.strip()))
        time.sleep(2)
    ram = subprocess.run(PS + ["[math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB,2)"],
                         capture_output=True, text=True, timeout=60)
    return {"cpu_samples_pct": loads, "cpu_median_pct": statistics.median(loads),
            "free_ram_gb": float(ram.stdout.strip().replace(",", "."))}


def wait_for_load():
    start = time.monotonic()
    while True:
        sample = load_sample()
        waited = round(time.monotonic() - start)
        if sample["cpu_median_pct"] < LOAD_LIMIT and sample["free_ram_gb"] > RAM_MIN_GB:
            sample["waited_s"] = waited
            return sample
        if waited >= GATE_WAIT_S:
            raise SystemExit("load gate not met for %d s: %s" % (waited, json.dumps(sample)))
        time.sleep(15)


def run_child(kind, index):
    gate = wait_for_load()
    spawn = time.time()
    env = dict(os.environ, A0C_SPAWN=repr(spawn))
    proc = subprocess.run([sys.executable, CHILD], capture_output=True, text=True, timeout=90, env=env,
                          creationflags=CREATE_NO_WINDOW | BELOW_NORMAL)
    wall = round(time.time() - spawn, 3)
    line = [ln for ln in proc.stdout.splitlines() if ln.startswith("RESULT ")]
    if proc.returncode != 0 or not line:
        data = {"error": proc.returncode, "stderr_tail": proc.stderr[-400:]}
    else:
        data = json.loads(line[-1][len("RESULT "):])
    data.update(kind=kind, index=index, wall_s=wall, load_gate=gate)
    return data


def main(out_path):
    import PySide6
    pyside_dir = os.path.join(SITE, "PySide6")
    sizes = {
        "PySide6_MB": tree_mb(pyside_dir),
        "shiboken6_MB": tree_mb(os.path.join(SITE, "shiboken6")),
        "PySide6_by_folder_MB": {
            name: tree_mb(os.path.join(pyside_dir, name))
            for name in sorted(os.listdir(pyside_dir))
            if os.path.isdir(os.path.join(pyside_dir, name))
        },
        "PySide6_top_files_MB": {
            name: round(os.path.getsize(os.path.join(pyside_dir, name)) / 2 ** 20, 1)
            for name in sorted(os.listdir(pyside_dir))
            if name.lower().endswith(".dll")
        },
    }
    runs = []
    cache_rel = None
    for index in range(1, 4):
        cache_rel = clear_cache()
        runs.append(run_child("cold", index))
        runs.append(run_child("warm", index))
        print("done pair %d" % index, flush=True)
    cold = [r for r in runs if r["kind"] == "cold"]
    warm = [r for r in runs if r["kind"] == "warm"]

    def med(rows, key, digits=3):
        return median_or_none([r[key] for r in rows if r.get(key) is not None], digits)

    def loaded_mb(rows):
        return median_or_none([r["loaded_modules"]["sum_MB"] for r in rows
                               if "loaded_modules" in r], 1)

    warm_median = med(warm, "load_finished_s")
    footprint_ok = sizes["PySide6_MB"] < 300
    warm_ok = warm_median is not None and warm_median < 3
    if warm_median is None:
        verdict = "INCONCLUSIVE (no warm first-paint value)"
    elif footprint_ok and warm_ok:
        verdict = "PASS (PROPOSED)"
    else:
        verdict = "FAIL"
    result = {
        "date": time.strftime("%Y-%m-%d"),
        "python": sys.version.split()[0],
        "pyside6": PySide6.__version__,
        "app_name": APP_NAME,
        "cache_folder_cleared_before_each_cold_run": cache_rel,
        "sizes_MB": sizes,
        "sizes_total_MB": round(sizes["PySide6_MB"] + sizes["shiboken6_MB"], 1),
        "cold_runs": cold,
        "warm_runs": warm,
        "timing_measure": "spawn to load finished (first paint not observable: window off-screen, never exposed)",
        "cold_median_first_paint_s": med(cold, "first_paint_s"),
        "warm_median_load_finished_s_for_verdict": warm_median,
        "cold_median_wall_s": med(cold, "wall_s"),
        "warm_median_wall_s": med(warm, "wall_s"),
        "cold_median_load_finished_s": med(cold, "load_finished_s"),
        "warm_median_load_finished_s": med(warm, "load_finished_s"),
        "cold_median_load_median_pct": median_or_none([r["load_gate"]["cpu_median_pct"] for r in cold], 1),
        "warm_median_load_median_pct": median_or_none([r["load_gate"]["cpu_median_pct"] for r in warm], 1),
        "peak_ws_mb_median": med(runs, "peak_ws_mb", 1),
        "loaded_venv_sum_MB_median_cold": loaded_mb(cold),
        "loaded_venv_sum_MB_median_warm": loaded_mb(warm),
        "footprint_limit_MB": 300,
        "warm_limit_s": 3,
        "footprint_ok": footprint_ok,
        "warm_ok": warm_ok,
        "verdict": verdict,
        "child_errors": [r for r in runs if "error" in r],
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)
    print(json.dumps({k: v for k, v in result.items() if k not in ("cold_runs", "warm_runs")}, indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
