"""make_gifs seeds each cage's rotation phase from the node label. hash() of a
str is salted per process, so two runs of the same tool drew different frames."""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, 'tools', 'make_gifs.py')

CODE = r'''
import importlib.util, sys
spec = importlib.util.spec_from_file_location('mg', sys.argv[1])
mg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mg)
phases = []
mg._cluster = lambda d, x, y, r, col, T, ph: phases.append(round(ph, 6))
mg._frame(0, mg.Image.new('RGB', (mg.W, mg.H)), mg._positions())
print(phases)
'''


def _phases(seed):
    env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONDONTWRITEBYTECODE='1')
    run = subprocess.run([sys.executable, '-c', CODE, TOOL], env=env,
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr
    return run.stdout


def test_cage_phase_is_the_same_in_every_process():
    assert _phases('1') == _phases('2')
