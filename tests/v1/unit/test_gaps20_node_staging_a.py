"""T-1654: the wrappers at the end of archeus/node/staging.py (agent_grants, import_results,
recheck_execution). Their collaborators are faked and record what they were given. Note:
agent_grants and import_results have no caller outside the tests (dead in production);
the recheck wiring into the launcher is pinned by tests/v1/unit/test_mxc_wire_seed.py."""

import os

import pytest

from archeus.node import linkscan, seed, staging


def test_import_results_forwards_and_translates_errors(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(seed, 'import_back', lambda *args: calls.append(args) or 'back')
    assert staging.import_results('src', ['one.txt'], 'dst') == 'back'
    assert calls == [('src', ['one.txt'], 'dst', linkscan.multi_linked_files)]

    def refuse(*args):
        raise seed.SeedError('fixture refusal')

    monkeypatch.setattr(seed, 'import_back', refuse)
    with pytest.raises(staging.StageError, match='fixture refusal') as caught:
        staging.import_results('src', [], 'dst')
    assert type(caught.value) is staging.StageError
    assert isinstance(caught.value.__cause__, seed.SeedError)

    secret = str(tmp_path / 'secret')

    def os_fail(*args):
        raise OSError(13, 'denied', secret)

    monkeypatch.setattr(seed, 'import_back', os_fail)
    with pytest.raises(staging.StageError) as caught:
        staging.import_results('src', [], 'dst')
    assert str(caught.value) == 'the execution folder could not be staged'
    assert secret not in str(caught.value)
    assert isinstance(caught.value.__cause__, OSError)


def test_agent_grants_verifies_both_then_scans(tmp_path, monkeypatch):
    agent, stage = str(tmp_path / 'agent'), str(tmp_path / 'stage')
    log = []
    monkeypatch.setattr(staging, 'verify_agent',
                        lambda root, pins=None: log.append(('agent', root, pins)) or 'EXE')
    monkeypatch.setattr(staging, 'verify', lambda path: log.append(('verify', path)))
    monkeypatch.setattr(staging, 'scan_grants', lambda grants: log.append(('scan', grants)))
    exe, grants = staging.agent_grants(agent, stage)
    assert exe == 'EXE'
    assert grants == (os.path.abspath(agent), os.path.abspath(stage))
    assert log == [('agent', agent, None), ('verify', stage), ('scan', grants)]


def test_recheck_passes_linkscan_hook(monkeypatch):
    calls = []
    monkeypatch.setattr(seed, 'recheck', lambda *args: calls.append(args) or 'dst')
    assert staging.recheck_execution('dst') == 'dst'
    assert calls == [('dst', linkscan.multi_linked_files)]
