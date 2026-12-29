"""fyq684 OWNER pins: each strict xfail states the behaviour a review asks for, while a pinned
test elsewhere still asserts the current one. Removing the xfail needs the owner's ruling
on the pinned test (see runs/triage-fyq684.md)."""
import io
import os

import pytest

from archeus.cli.tui import client as C
from archeus.core.verification import evidence
from claude_sessions import worklog
from test_fyq645_error_body_deadline import _Opener


@pytest.mark.xfail(strict=True, reason='OWNER: test_fyq645 pins code network for an answered refusal')
def test_an_answered_refusal_past_the_deadline_keeps_cores_code(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(C, '_DEADLINE_OPENER', _Opener(clock))
    with pytest.raises(C.CoreError) as e:
        C.Core(9001, 'tok').get('/v1/x', timeout=0.5, clock=lambda: clock[0])
    assert e.value.code != 'network'


@pytest.mark.xfail(strict=True, reason='OWNER: test_client pins a bare TimeoutError for a complete body')
def test_a_complete_body_at_the_deadline_is_a_core_error(monkeypatch):
    clock = [0.0]

    class Response(io.BytesIO):
        headers = {}

        def read(self, *_a):
            clock[0] = 0.1
            return b'null'
    monkeypatch.setattr(C.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(C.Core, '_open', lambda *a, **k: Response())
    with pytest.raises(C.CoreError):
        C.Core(9001, 'tok').get('/x', timeout=0.1, deadline=0.1, clock=lambda: clock[0])


@pytest.mark.xfail(strict=True, reason='OWNER: test_fyq642 pins argv as one element per token')
def test_a_secret_split_across_argv_elements_is_not_kept(monkeypatch):
    run = {'output': None, 'exit_code': 0, 'duration_ms': 1, 'output_bytes': 0,
           'truncated': False, 'error': None}
    check = evidence.check_of('test', 'mysql -p hunter2 db', ['mysql', '-p', 'hunter2', 'db'], run)
    assert 'hunter2' not in ' '.join(check['argv'] or [])


@pytest.mark.xfail(strict=True, reason='OWNER: test_fyq648_t3172 pins the target basename')
def test_a_symlink_out_of_the_project_is_not_named_by_its_target(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    link = proj / 'notes.txt'
    secret = tmp_path / 'out' / 'secret.txt'
    real = {str(link): str(secret)}
    orig = os.path.realpath
    monkeypatch.setattr(os.path, 'realpath', lambda p: real.get(str(p), orig(p)))
    assert worklog._rel(str(link), str(proj)) != 'secret.txt'
