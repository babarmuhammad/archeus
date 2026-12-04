import json

import pytest

from archeus.harnesses import sessions
from claude_sessions import pi


@pytest.mark.xfail(strict=True, reason='OWNER: PiSessions.locate never compares the transcript '
                   'header cwd with the asked cwd; tests/v1/unit/test_gaps27_harness_sessions_ports_a.py '
                   'pins lookup by id alone')
def test_pi_locate_refuses_a_transcript_whose_header_names_another_cwd(tmp_path, monkeypatch):
    sdir = tmp_path / 'pi-sessions'
    sdir.mkdir()
    other = sdir / 's1.jsonl'
    other.write_text(json.dumps({'type': 'session', 'id': 's1', 'cwd': str(tmp_path / 'other')}) + '\n')
    monkeypatch.setattr(pi, '_dir_for', lambda folder: str(sdir))
    assert sessions.PiSessions().locate('s1', str(tmp_path), str(tmp_path / 'app')) is None


def test_pi_locate_finds_a_transcript_whose_header_names_the_asked_cwd(tmp_path, monkeypatch):
    sdir = tmp_path / 'pi-sessions'
    sdir.mkdir()
    mine = sdir / 's2.jsonl'
    mine.write_text(json.dumps({'type': 'session', 'id': 's2', 'cwd': str(tmp_path / 'app')}) + '\n')
    monkeypatch.setattr(pi, '_dir_for', lambda folder: str(sdir))
    located = sessions.PiSessions().locate('s2', str(tmp_path), str(tmp_path / 'app'))
    assert located is not None and located.transcript_path == str(mine)
