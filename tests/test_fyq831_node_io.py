"""fyq831: the registry line is fsynced, and an answer that is not written is logged."""

import json
import logging
import os

import pytest

from archeus.core.domain import ids
from archeus.infra.paths import processes_registry
from archeus.node import local
from archeus.node.local import LocalNode


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    return tmp_path


def test_a_registry_line_is_fsynced_before_the_write_returns(home, monkeypatch):
    synced = []
    real_fsync = os.fsync
    monkeypatch.setattr(os, 'fsync', lambda fd: (synced.append(fd), real_fsync(fd)))
    LocalNode._registry(None, {'op': 'end', 'execution_id': 'e1'})
    assert synced
    with open(processes_registry(), encoding='utf-8') as f:
        assert json.loads(f.read().splitlines()[-1])['execution_id'] == 'e1'


def test_an_answer_that_is_not_written_is_logged(home, monkeypatch, caplog):
    eid = ids.new_id('execution')
    monkeypatch.setattr(local.config, 'write_json_atomic', lambda *a, **k: False)
    with caplog.at_level(logging.WARNING):
        LocalNode.respond(eid, 3, None, 'halt', 'the request could not be read')
    assert any('answer 3 of %s not written' % eid in r.getMessage() for r in caplog.records)
