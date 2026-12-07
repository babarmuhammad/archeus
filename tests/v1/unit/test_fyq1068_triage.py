"""T-2563 / T-2564 triage (card fyq1068): pins for the verified Qwen findings."""
from pathlib import Path

import pytest

from archeus.core.context import assemble as A
from tools.pv20_appc import na_probe as NA
from tools.pv20_appc import nc_probe as NC
from tools.pv20_appc.nd0_probe import FAIL, PASS, sha256_of

OWNER = 'a' * 40


class RecordingBindings:
    def __init__(self):
        self.calls = []

    def create_suspended(self, argv, env, cwd, sid, out):
        self.calls.append('create')
        return {'pid': 7}

    def creation_time(self, proc):
        self.calls.append('creation_time')
        return 1.0

    def assign(self, job, proc):
        self.calls.append('assign')

    def resume(self, proc):
        self.calls.append('resume')

    def terminate(self, proc):
        self.calls.append('terminate')


def _spec(order):
    return lambda argv, cwd, env: {'argv': argv, 'env': env, 'cwd': cwd, 'order': order}


def test_na_launch_refuses_an_unknown_step_and_never_resumes(monkeypatch, tmp_path):
    monkeypatch.setattr(NA, 'launch_spec', _spec(('assign_to_job', 'bogus_step')))
    b = RecordingBindings()
    with pytest.raises(Exception):
        NA.launch(b, 'job', 'sid', tmp_path, ['x'], 'lbl')
    assert 'resume' not in b.calls
    assert 'terminate' in b.calls


def test_nc_start_helper_refuses_an_unknown_step_and_never_resumes(monkeypatch, tmp_path):
    monkeypatch.setattr(NC, 'launch_spec', _spec(('assign_to_job', 'bogus_step')))
    b = RecordingBindings()
    with pytest.raises(Exception):
        NC.start_helper(b, 'job', 'sid', tmp_path, Path('helper.exe'), 'pipe')
    assert 'resume' not in b.calls
    assert 'terminate' in b.calls


def test_na_main_exits_2_on_fail(monkeypatch, tmp_path):
    def fail_run(b, curl, record):
        record['verdict'] = FAIL
        return record
    monkeypatch.setattr(NA, 'run_na', fail_run)
    monkeypatch.setenv(NA.OWNER_ENV, OWNER)
    rc = NA.main(['--run', '--out', str(tmp_path / 'r.json')],
                 bindings_factory=lambda: object(), owner=lambda: OWNER)
    assert rc == 2


def test_nc_main_exits_2_on_fail(monkeypatch, tmp_path):
    helper = tmp_path / 'helper.exe'
    helper.write_bytes(b'fake helper, never executed')
    def fail_run(b, helper_path, record, nb):
        record['verdict'] = FAIL
        return record
    monkeypatch.setattr(NC, 'nb_verdict_of', lambda _p: PASS)
    monkeypatch.setattr(NC, 'run_nc', fail_run)
    monkeypatch.setenv(NC.OWNER_ENV, OWNER)
    rc = NC.main(['--run', '--helper', str(helper), '--helper-sha256', sha256_of(helper),
                  '--nb-record', str(tmp_path / 'nb.json'), '--out', str(tmp_path / 'r.json')],
                 bindings_factory=lambda: object(), owner=lambda: OWNER)
    assert rc == 2


def test_recency_does_not_swallow_os_error(monkeypatch):
    def raise_os(_stamp):
        raise OSError('disk gone')
    monkeypatch.setattr(A, '_when', raise_os)
    with pytest.raises(OSError):
        A._recency('2026-01-01T00:00:00+00:00', '2026-01-02T00:00:00+00:00')


@pytest.mark.xfail(strict=True, reason='OWNER: writer.SERVER_ARGS keeps homes out of the replay hash; '
                   'recommend hashing it as a value with a migration like 0016_idempotency_proofs.sql')
def test_a_different_homes_value_under_one_key_is_a_different_request():
    from archeus.infra.db.writer import request_hash
    assert request_hash('post_message', {'text': 'a', 'homes': 'H1'}) != \
        request_hash('post_message', {'text': 'a', 'homes': 'H2'})
