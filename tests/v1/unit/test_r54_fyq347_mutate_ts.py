"""Guard for the TypeScript mutant check (triage r54 T-9069 F9): the node call is capped
by TIMEOUT_S, and a hang stops the run with a message instead of blocking forever.
subprocess.run is faked; no node process starts."""

import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))), 'tools'))
import mutate_p11  # noqa: E402


def test_the_node_check_is_capped_and_a_hang_stops_the_run(monkeypatch):
    seen = {}

    def hang(*_a, **kw):
        seen.update(kw)
        raise subprocess.TimeoutExpired('node', kw.get('timeout'))
    monkeypatch.setattr(subprocess, 'run', hang)
    with pytest.raises(SystemExit, match='TypeScript mutants timed out'):
        mutate_p11.ts_errors([('clients/app/src/x.ts', 'let a = 1;\n')])
    assert seen['timeout'] == mutate_p11.TIMEOUT_S
