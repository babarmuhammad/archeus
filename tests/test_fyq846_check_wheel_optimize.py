"""tools/check_wheel.py must still refuse a broken wheel under `python -O`,
where a bare assert is stripped and the gate would print success for a wheel
that ships source maps."""

import os
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, 'tools', 'check_wheel.py')
S = 'archeus/api/static/'


def test_optimized_run_still_refuses_a_wheel_that_ships_maps(tmp_path):
    wheel = tmp_path / 'archeus-0-py3-none-any.whl'
    with zipfile.ZipFile(wheel, 'w') as z:
        z.writestr(S + 'index.html', '<!doctype html><script type="module" src="/assets/app-1.js"></script>')
        z.writestr(S + 'assets/app-1.js', 'x')
        z.writestr(S + 'sw.js', '')
        z.writestr(S + 'manifest.webmanifest', '{"icons": []}')
        z.writestr(S + 'assets/app-1.js.map', '{}')
        z.writestr('archeus/__init__.py', '')
    proc = subprocess.run([sys.executable, '-O', TOOL, str(wheel)],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert 'maps' in (proc.stdout + proc.stderr)
