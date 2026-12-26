"""fyq849 (review T-9334 #5): the p18 runner keeps the guarded run's stderr in its
evidence, so a process that dies outside pytest's own report still says why."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))

import mutate_p11  # noqa: E402
import mutate_p18  # noqa: E402


def test_a_guarded_run_keeps_its_stderr_as_evidence(monkeypatch):
    def fake_guard(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 3, 'collected 0 items\n', 'ImportError: boom-marker\n')

    monkeypatch.setattr(mutate_p11, 'run_guard', fake_guard)
    code, out = mutate_p18._run(['tests/test_fake.py::test_x'], fail_fast=False)
    assert code == 3
    assert 'boom-marker' in out
