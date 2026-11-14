"""T-1787: claude_sessions/models.py and claude_sessions/health.py branches no
existing test pins. Candidates, with the source lines they cover:

  1  models.py:266-283   status() on an empty cache: the bundled floor, live False
  2  models.py:273-283   status() counts families without blank ones, and the age
  3  models.py:147-148   fetch drops non-object entries and rows with no id
  4  models.py:149-150   fetch refuses a catalogue that has no usable row
  5  models.py:81-86     family() on a 3.x id, where the generation comes before the line
                         (strict xfail: the name is lost, see the probe)
  6  health.py:209-216   session log lists at most five touched files
  7  health.py:212-213   session log with no preview says 'goal: ?'
  8  health.py:240-241   frequent_bash_commands on a missing folder never reads transcripts
  9  health.py:270-283   propose_allowlist reads a BOM settings file and keeps its rules
  10 health.py:153-161   _check_dirs swallows a failing reader and returns []

Everything reads and writes under tmp_path. models.config_dir, the token, the
settings, urlopen, health's history reader, diffview.confirm, write_atomic and the
transcript path are faked. No process is spawned and no request leaves the process.
"""

import json
import os
import time
import urllib.request

import pytest

from claude_sessions import config, diffview, health, jsonstore, models as m, sessions, store


@pytest.fixture(autouse=True)
def _isolated_config(monkeypatch, tmp_path):
    monkeypatch.setattr(config, 'config_dir', str(tmp_path / 'cfg'))
    monkeypatch.setattr(config, 'load_settings', lambda: {})


def _seed_cache(rows, fetched):
    path = m._cache_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    jsonstore.save(path, {'models': rows, 'fetched': fetched})


class _Resp:
    def __init__(self, body):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _api_returns(monkeypatch, data):
    body = json.dumps({'data': data}).encode('utf-8')
    monkeypatch.setattr(m, '_token', lambda: 'fake-token')
    monkeypatch.setattr(urllib.request, 'urlopen', lambda req, timeout=None: _Resp(body))


def test_status_on_an_empty_cache_reports_the_bundled_floor():
    assert m.status() == {'count': 0, 'families': 0, 'fetched': 0.0,
                          'age': 0.0, 'error': '', 'live': False}


def test_status_counts_families_but_not_blank_ones_and_reports_the_age(tmp_path):
    fetched = time.time() - 100
    _seed_cache([{'id': 'claude-haiku-4-5', 'family': 'haiku'},
                 {'id': 'claude-haiku-4-6', 'family': 'haiku'},
                 {'id': 'claude-1', 'family': ''}], fetched)
    st = m.status()
    assert st['count'] == 3
    assert st['families'] == 1
    assert st['live'] is True
    assert 99 <= st['age'] < 1000


def test_fetch_drops_entries_that_are_not_objects_or_have_no_id(monkeypatch):
    _api_returns(monkeypatch, ['junk', {'display_name': 'no id here'},
                               {'id': 'claude-haiku-4-5', 'created_at': '2026-01-01T00:00:00Z'}])
    out = m.fetch(refresh=True)
    assert [r['id'] for r in out['models']] == ['claude-haiku-4-5']
    assert out['error'] == ''


def test_fetch_refuses_a_catalogue_with_no_usable_row(monkeypatch):
    _api_returns(monkeypatch, ['junk', {'display_name': 'no id here'}, {'id': ''}])
    out = m.fetch(refresh=True)
    assert out['models'] == []
    assert out['error'] == 'the catalogue came back empty'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/models.py:81-86 family() stops at the first '
                          'numeric part, so the 3.x generation number ends the name and '
                          'claude-3-haiku-20240307 gets family "" instead of "haiku"')
def test_family_of_a_3x_id_is_its_line_name():
    assert m.family('claude-3-haiku-20240307') == 'haiku'


def test_session_log_lists_at_most_five_touched_files(monkeypatch, tmp_path):
    transcript = tmp_path / 'sess.jsonl'
    transcript.write_text('', encoding='utf-8')
    project = tmp_path / 'proj'
    project.mkdir()
    monkeypatch.setattr(store, 'transcript_path', lambda _f, _s: str(transcript))
    monkeypatch.setattr(sessions, 'get_session_info', lambda _p: ('goal text', 3))
    monkeypatch.setattr(sessions, 'session_changed_files',
                        lambda _p: [('f%d.py' % i, 1) for i in range(7)])
    assert health.append_session_log(str(project), str(tmp_path), 'abcdef1234567890') is True
    log = (project / '.archeus' / 'session-log.md').read_text(encoding='utf-8')
    assert 'touched: f0.py, f1.py, f2.py, f3.py, f4.py\n' in log
    assert 'f5.py' not in log


def test_session_log_with_no_preview_says_goal_question_mark(monkeypatch, tmp_path):
    transcript = tmp_path / 'sess.jsonl'
    transcript.write_text('', encoding='utf-8')
    project = tmp_path / 'proj'
    project.mkdir()
    monkeypatch.setattr(store, 'transcript_path', lambda _f, _s: str(transcript))
    monkeypatch.setattr(sessions, 'get_session_info', lambda _p: (None, 0))
    monkeypatch.setattr(sessions, 'session_changed_files', lambda _p: [])
    assert health.append_session_log(str(project), str(tmp_path), 'abcdef1234567890') is True
    log = (project / '.archeus' / 'session-log.md').read_text(encoding='utf-8')
    assert 'goal: ?\n' in log
    assert 'touched:' not in log


def test_frequent_bash_commands_on_a_missing_folder_never_reads_transcripts(monkeypatch, tmp_path):
    from claude_sessions import transcripts

    def boom(_folder):
        raise AssertionError('transcripts read for a folder that does not exist')

    monkeypatch.setattr(transcripts, 'session_files', boom)
    assert health.frequent_bash_commands(str(tmp_path / 'missing')) == []


def test_propose_allowlist_reads_a_bom_settings_file_and_keeps_its_rules(monkeypatch, tmp_path):
    project = tmp_path / 'proj'
    (project / '.claude').mkdir(parents=True)
    original = {'permissions': {'allow': ['Bash(npm:*)']}}
    (project / '.claude' / 'settings.json').write_text(
        '﻿' + json.dumps(original), encoding='utf-8')
    monkeypatch.setattr(health, 'frequent_bash_commands', lambda _f: [('git', 5)])
    shown, written = [], []

    def confirm(old, new, title):
        shown.append((old, new))
        return True

    monkeypatch.setattr(diffview, 'confirm', confirm)
    monkeypatch.setattr(config, 'write_atomic', lambda p, text, mode=None: written.append((p, text)) or True)
    n, err = health.propose_allowlist(str(project), str(tmp_path))
    assert (n, err) == (1, '')
    assert json.loads(shown[0][0]) == original
    assert json.loads(written[0][1])['permissions']['allow'] == ['Bash(npm:*)', 'Bash(git:*)']


def test_check_dirs_returns_nothing_when_both_readers_fail(monkeypatch, tmp_path):
    def broken(_folder):
        raise OSError('listing unavailable')

    monkeypatch.setattr(sessions, 'load_add_dirs', broken)
    monkeypatch.setattr(sessions, 'load_extra_paths', broken)
    assert health._check_dirs(str(tmp_path)) == []
