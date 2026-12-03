"""tools/check_wheel.py: PATHEXT, the --python argument and the console encoding."""

import importlib.util
import io
import os
import subprocess
import sys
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


def _wheel(tmp_path):
    p = tmp_path / 'archeus-0-py3-none-any.whl'
    with zipfile.ZipFile(p, 'w') as z:
        for name, body in GOOD.items():
            z.writestr(name, body)
    return str(p)


def test_empty_pathext_still_takes_node_off_path(tmp_path, monkeypatch):
    bin_ = tmp_path / 'nodebin'
    bin_.mkdir()
    (bin_ / 'node.exe').write_text('')
    monkeypatch.setenv('PATHEXT', '')
    env = check_wheel.without_node({'PATH': str(bin_)})
    assert env['PATH'] == ''


def test_python_as_last_argument_is_a_usage_error(tmp_path):
    with pytest.raises(SystemExit, match='--python needs'):
        check_wheel.main([_wheel(tmp_path), '--python'])


def test_failure_output_with_non_cp1252_text_is_still_reported(tmp_path, monkeypatch):
    def child_fails(args, **kwargs):
        return subprocess.CompletedProcess(args, 1, stdout='', stderr='Traceback → boom\n')

    monkeypatch.setattr(check_wheel.subprocess, 'run', child_fails)
    monkeypatch.setattr(sys, 'stderr', io.TextIOWrapper(io.BytesIO(), encoding='cp1252',
                                                        errors='strict'))
    assert check_wheel.main([_wheel(tmp_path), '--python', sys.executable]) == 1
