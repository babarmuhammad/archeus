"""Q5: installed size of PySide6 + shiboken6 in the scratch venv, and start-up of q5_child.py.

Run ONLY with the scratch venv python. Writes one JSON file to the path given as argv[1].
"""
import json
import os
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CHILD = os.path.join(HERE, "q5_child.py")
SITE = os.path.join(sys.prefix, "Lib", "site-packages")
CREATE_NO_WINDOW = 0x08000000
BELOW_NORMAL = 0x00004000


def tree_mb(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            total += os.path.getsize(os.path.join(root, name))
    return round(total / 2 ** 20, 1)


def median_or_none(values, digits):
    return round(statistics.median(values), digits) if values else None


def run_child():
    start = time.perf_counter()
    env = dict(os.environ, A0C_SPAWN=repr(time.time()))
    proc = subprocess.run([sys.executable, CHILD], capture_output=True, text=True, timeout=90, env=env,
                          creationflags=CREATE_NO_WINDOW | BELOW_NORMAL)
    wall = round(time.perf_counter() - start, 3)
    line = [ln for ln in proc.stdout.splitlines() if ln.startswith("RESULT ")]
    if proc.returncode != 0 or not line:
        return {"error": proc.returncode, "stderr_tail": proc.stderr[-400:], "wall_s": wall}
    data = json.loads(line[-1][len("RESULT "):])
    data["wall_s"] = wall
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
    runs = [run_child() for _ in range(6)]
    warm = runs[1:]
    shown = [r.get("t_shown_s") for r in warm if r.get("t_shown_s") is not None]
    result = {
        "date": time.strftime("%Y-%m-%d"),
        "python": sys.version.split()[0],
        "pyside6": PySide6.__version__,
        "sizes_MB": sizes,
        "sizes_total_MB": round(sizes["PySide6_MB"] + sizes["shiboken6_MB"], 1),
        "cold_run": runs[0],
        "warm_runs": warm,
        "warm_median_t_shown_s": median_or_none(shown, 3),
        "warm_median_wall_s": median_or_none([r["wall_s"] for r in warm], 3),
        "warm_median_first_paint_s": median_or_none([r.get("first_paint_s") for r in warm
                                                      if r.get("first_paint_s") is not None], 3),
        "peak_ws_mb_median": median_or_none([r["peak_ws_mb"] for r in runs if r.get("peak_ws_mb") is not None], 1),
        "child_errors": [r for r in runs if "error" in r],
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
