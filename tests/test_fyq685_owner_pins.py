"""OWNER pins for round-52 review findings: each strict xfail waits for the owner's ruling."""

import pytest

from claude_sessions import events, paths, recall_hook


@pytest.mark.xfail(strict=True, reason='OWNER: recall gate fails open to the global default; '
                   'pinned by test_fyq661_hook_gates.py::test_recall_gate_failure_is_recorded. '
                   'Recommendation: return False on gate error, as worklog_hook does.')
def test_recall_gate_failure_does_not_inject_when_the_project_opted_out(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)

    def boom(_p):
        raise OSError('cannot encode the project path')
    monkeypatch.setattr(paths, 'encode_component', boom)

    assert recall_hook._enabled_for(str(tmp_path), {'memory_prompt_hook': True}) is False
