"""fyq1329 (P24 fix): meeting-date rules, the test-filter hook, jsonstore save and the hand-off body."""

import hashlib
import io
import json
import sys
import types

import pytest

from archeus.core.knowledge import ingest
from claude_sessions import context_inject, jsonstore
from claude_sessions import testfilter_hook as th


class _Artifacts:
    def put(self, data):
        return hashlib.sha256(data).hexdigest()


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(ingest, 'artifacts', _Artifacts())


def _notes(tmp_path, name, body):
    p = tmp_path / name
    p.write_text(body, encoding='utf-8')
    return str(p)


@pytest.mark.parametrize('name', ['Meeting2024-01-31beta.md', 'sync2026-05-04Notes.md'])
def test_a_date_glued_to_a_letter_on_its_right_is_not_a_meeting_date(store, tmp_path, name):
    with pytest.raises(ValueError):
        ingest.read_notes(_notes(tmp_path, name, 'body\n'))


def test_an_iso_time_after_the_date_is_still_a_meeting_date(store, tmp_path):
    got = ingest.read_notes(_notes(tmp_path, 'kickoff.md', '2026-05-04T10:00 start\n'))
    assert got['held_at'] == '2026-05-04'


def test_a_strict_body_date_beats_a_date_glued_to_a_letter_in_the_name(store, tmp_path):
    got = ingest.read_notes(_notes(tmp_path, 'Meeting2024-01-31.md', '# Call\nheld 2026-05-04\n'))
    assert got['held_at'] == '2026-05-04'


def test_a_refused_glued_date_sets_no_held_at_and_leaves_the_name_alone(store, tmp_path):
    got = ingest.read_notes(_notes(tmp_path, 'Meeting2024-01-31beta.md', 'body\n'),
                            allow_undated=True)
    assert (got['held_at'], got['name']) == (None, 'Meeting2024-01-31beta')


def _hook_output(monkeypatch, capsys, command):
    data = json.dumps({'tool_input': {'command': command}}).encode('utf-8')
    monkeypatch.setattr(sys, 'stdin', types.SimpleNamespace(buffer=io.BytesIO(data)))
    th.main()
    return capsys.readouterr().out


def test_no_rewrite_when_the_interpreter_path_has_a_dollar_sign(monkeypatch, capsys, tmp_path):
    py = tmp_path / 'a$b' / 'python.exe'
    py.parent.mkdir()
    py.write_text('', encoding='utf-8')
    monkeypatch.setattr(sys, 'executable', str(py))
    assert 'updatedInput' not in _hook_output(monkeypatch, capsys, 'pytest tests -q')


def test_save_writes_once_an_unreadable_path_is_gone(monkeypatch, tmp_path):
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    p = tmp_path / 'state.json'
    p.mkdir()
    jsonstore.load(str(p))
    p.rmdir()
    assert jsonstore.save(str(p), {'a': 1}) is True
    assert json.loads(p.read_text(encoding='utf-8')) == {'a': 1}


def test_hand_off_body_drops_control_characters():
    body = context_inject._hand_off_body([{'role': 'user', 'text': 'run\x07 the\x1b[2J job'}])
    assert '\x07' not in body and '\x1b' not in body


def test_save_refuses_when_an_unreadable_path_is_readable_again(monkeypatch, tmp_path):
    # Codex delta19: data built on the default must not replace state the caller never read
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, '_os_error', set())
    p = tmp_path / 'state.json'
    p.mkdir()
    jsonstore.load(str(p))
    p.rmdir()
    p.write_text('{"attempts": [1, 2, 3]}', encoding='utf-8')
    assert jsonstore.save(str(p), {'attempts': [4]}) is False
    assert json.loads(p.read_text(encoding='utf-8')) == {'attempts': [1, 2, 3]}
    assert jsonstore.load(str(p)) == {'attempts': [1, 2, 3]}
    assert jsonstore.save(str(p), {'attempts': [1, 2, 3, 4]}) is True
