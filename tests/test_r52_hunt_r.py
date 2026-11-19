"""Smallest killing tests for the batch-2 guards that the named tests did not kill
(tools/mutate_r52_h.py survivors H07, H16 and H23; H18 is an equivalent mutant, see the suite)."""

import sqlite3

import pytest

from archeus.harnesses.fake import FakeCaller
from archeus.infra.db import Database
from claude_sessions import config, gui
from harness import Sandbox
from v1.unit.test_gaps_core_calls import _OK, _actors, _ask, _own


def test_r52_hunt_r_a_scalar_providers_disabled_does_not_fail_the_boot_payload(monkeypatch, tmp_path):
    s = dict(config._DEFAULT_SETTINGS, providers_disabled=5)
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(config, 'load_settings', lambda: dict(s))
    monkeypatch.setattr(gui, 'load_settings', lambda: dict(s))
    assert gui.state_payload()['providers_disabled'] == []


def test_r52_hunt_r_b_a_failing_pooled_reader_does_not_skip_the_others(tmp_path):
    d = Database.open(str(tmp_path / 'a.db'))
    closed = []

    class Broken:
        def close(self):
            raise sqlite3.ProgrammingError('closed twice')

    class Good:
        def close(self):
            closed.append(True)
    d._idle.put(Broken())
    d._idle.put(Good())
    d.close()
    assert closed == [True]
    assert not d.writer._thread.is_alive()


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


def test_r52_hunt_r_d_a_workdir_error_token_is_redacted_in_the_call_record(db):
    caller = FakeCaller('pi', replies=_OK)
    token = 'sk-' + 'Q1w2E3r4T5y6U7i8O9p0aSdFgH'

    def workdir(_rd):
        raise OSError('denied ' + token)
    got = _ask(_own(db, _actors(db)[0], [caller]), workdir=workdir)
    assert got.state == 'failed'
    assert token not in got.detail
