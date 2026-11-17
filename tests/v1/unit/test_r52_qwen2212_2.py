"""r52 verification of the Qwen T-2212 core-application review, part 2.

Each strict xfail names the defect and its file:line. A strict xfail that starts
passing fails the run, so a fixed defect must drop its marker in the same commit.
"""

import hashlib
from types import SimpleNamespace

import pytest

from archeus.core.application import commands as C
from archeus.core.application import queries as Q
from archeus.core.application import resources as RS
from archeus.infra.db import rows


def _record(pin, n, algo='pbkdf2_sha256'):
    salt = bytes(16)
    h = hashlib.pbkdf2_hmac('sha256', pin.encode('utf-8'), salt, n)
    return '%s$%d$%s$%s' % (algo, n, salt.hex(), h.hex())


def test_pin_matches_accepts_its_own_record():
    assert C.pin_matches(_record('1234', 1), '1234') is True
    assert C.pin_matches(_record('1234', 1), '4321') is False


@pytest.mark.xfail(strict=True, reason=(
    "F2 algorithm ignored: pin_matches (commands.py:98-105) binds _algo and never checks "
    "it, so a sha256$1$ record is verified as a 1-round pbkdf2"))
def test_pin_matches_refuses_a_record_of_another_algorithm():
    assert C.pin_matches(_record('1234', 1, algo='sha256'), '1234') is False


@pytest.mark.xfail(strict=True, reason=(
    "F2 unvalidated record: pin_matches (commands.py:102) raises ValueError on int('x') "
    "instead of refusing a record hash_pin did not write"))
def test_pin_matches_refuses_a_malformed_record():
    assert C.pin_matches('pbkdf2_sha256$x$zz$yy', '1234') is False


@pytest.mark.xfail(strict=True, reason=(
    "F3 missing row: resumable (commands.py:166) calls .entity on rows.get() with no "
    "None check, so one dangling mission id raises AttributeError"))
def test_resumable_skips_a_mission_row_that_is_missing(monkeypatch):
    batch = SimpleNamespace(id='pb1', mission_ids=('ghost',))
    monkeypatch.setattr(rows, 'where', lambda *a, **k: [SimpleNamespace(entity=batch)])
    monkeypatch.setattr(rows, 'get', lambda *a, **k: None)
    assert C.resumable(object()) == ('pb1', [])


@pytest.mark.xfail(strict=True, reason=(
    "F6 malformed sha: get_verification (queries.py:~312) passes any non-None "
    "output_sha256 to store.path_for, which raises ValueError on a non-sha256 value"))
def test_verification_evidence_degrades_on_a_malformed_sha(monkeypatch):
    row = SimpleNamespace(entity=SimpleNamespace(checks=[{'name': 'lint', 'output_sha256': 'not-a-sha'}]))
    monkeypatch.setattr(rows, 'get', lambda *a, **k: row)
    monkeypatch.setattr(Q, 'view', lambda r: {})
    out = Q.get_verification(object(), 'ver1')
    assert out['evidence'][0]['available'] is False


@pytest.mark.xfail(strict=True, reason=(
    "F11 unguarded probe: harness_view (resources.py:336-337) calls adapter.discover() "
    "with no try, while the sibling adapter calls degrade"))
def test_harness_view_survives_a_failing_probe():
    class Broken:
        id = 'broken'

        def discover(self):
            raise RuntimeError('probe failed')

    out = RS.harness_view(Broken(), False)
    assert out['installed'] is False
