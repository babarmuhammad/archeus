"""fyq672: check_wheel refuses a --python path that is not a file with a clean message.

2463 F3: the guard only checked that a value follows --python, so a typo ran into an
uncaught FileNotFoundError from subprocess.
"""

import importlib.util
import os
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location('check_wheel',
                                              os.path.join(ROOT, 'tools', 'check_wheel.py'))
check_wheel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_wheel)

S = 'archeus/api/static/'
GOOD = {S + 'index.html': '<script type="module" src="/assets/app-1.js"></script>',
        S + 'assets/app-1.js': 'x', S + 'sw.js': '',
        S + 'manifest.webmanifest': '{"icons": []}'}


def test_a_python_path_that_is_not_a_file_is_refused_with_a_message(tmp_path):
    p = tmp_path / 'archeus-0-py3-none-any.whl'
    with zipfile.ZipFile(p, 'w') as z:
        for name, body in GOOD.items():
            z.writestr(name, body)
    with pytest.raises(SystemExit, match='no such file'):
        check_wheel.main([str(p), '--python', str(tmp_path / 'venv' / 'pythn')])
