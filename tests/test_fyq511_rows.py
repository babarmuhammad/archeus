import os
import runpy
import sys
import time
import urllib.error

import pytest


@pytest.fixture
def isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    return tmp_path


def _ent(name, valid=True, **extra):
    e = {'name': name, 'summary': name + ' summary', 'repo': 'r', 'module': 'm',
         'type': 'fact', 'valid': valid}
    e.update(extra)
    return e


# recall: superseded facts must not come back through relation expansion

def test_relation_expansion_skips_superseded_neighbour():
    from claude_sessions import recall
    a = _ent('alpha')
    old = _ent('beta-old', valid=False)
    mem = {'entities': [a, old],
           'relations': [{'source': 'alpha', 'target': 'beta-old', 'rel': 'uses'}]}
    index = recall.build_index(mem)
    found = recall.expand_relations(mem, index, [(1.0, a)], hops=1)
    assert 'beta-old' not in [e['name'] for _s, e in found]


# recall: relation and past-session lines are redacted like entity lines

def test_render_context_redacts_relation_and_episode_lines():
    from claude_sessions import recall
    secret = 'sk-ABCDEFGH12345678'
    a, b = _ent('alpha'), _ent('beta')
    mem = {'entities': [a, b],
           'relations': [{'source': 'alpha', 'target': 'beta', 'rel': 'key ' + secret}]}
    ep = {'summary': 'work', 'files': [secret + '.py'], 'ended_at': '2026-01-01T00:00:00Z'}
    text, _ = recall.render_context([(1.0, a), (1.0, b)], mem, 2000,
                                    episodes=[(1.0, ep)])
    assert 'Relations:' in text and 'PAST SESSIONS' in text
    assert secret not in text


# recall: the fold file is fresh before it is visible to another fold

def test_fold_hits_marks_fold_file_fresh_before_rename(monkeypatch, tmp_path):
    from claude_sessions import recall
    side = tmp_path / 'hits.log'
    side.write_text('alpha\n', encoding='utf-8')
    old = time.time() - 7200
    os.utime(side, (old, old))
    monkeypatch.setattr(recall, 'hits_log_path', lambda *_a: str(side))
    seen = []
    real_replace = os.replace

    def spy_replace(src, dst):
        seen.append(time.time() - os.path.getmtime(src))
        return real_replace(src, dst)

    monkeypatch.setattr(recall.os, 'replace', spy_replace)
    recall.fold_hits('p', None, {'entities': [_ent('alpha')]})
    assert seen and seen[0] < 60


# worklog: episode append is a read-modify-write under a lock

def test_add_entry_does_not_save_when_worklog_lock_is_busy(monkeypatch, isolated_home):
    from claude_sessions import worklog, term, events
    monkeypatch.setattr(term, 'lock_file', lambda f: False)
    notes = []
    monkeypatch.setattr(events, 'record', lambda *a, **k: notes.append(a) or True)
    project = str(isolated_home / 'proj')
    os.makedirs(project)
    worklog.add_entry(project, {'session_id': 's1', 'summary': 'x', 'files': []})
    assert not os.path.exists(worklog.worklog_path(project))
    assert notes and notes[0][0] == 'worklog'


# transcript export: the header carries the session name and must be redacted

def test_export_header_redacts_session_name(monkeypatch, isolated_home):
    from claude_sessions import transcript
    from claude_sessions import stats
    secret = 'sk-ABCDEFGH12345678'
    jsonl = isolated_home / 'session.jsonl'
    jsonl.write_text('{"type":"user","message":{"role":"user","content":"hi"}}\n',
                     encoding='utf-8')
    monkeypatch.setattr(transcript.store, 'transcript_path', lambda f, s: str(jsonl))
    monkeypatch.setattr(transcript, 'load_name', lambda f, s: 'deploy ' + secret)
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda p: {})
    monkeypatch.setattr(transcript, 'open_in_editor', lambda p: None)
    project = isolated_home / 'proj'
    project.mkdir()
    ok, _msg = transcript.export_transcript(str(isolated_home), 'sid', str(project))
    assert ok
    written = [p for p in project.iterdir() if p.name.startswith('claude-session-')]
    assert written and secret not in written[0].read_text(encoding='utf-8')


# worklog hook: a failing gate is recorded, not silently an opt-out

def test_worklog_gate_failure_is_recorded(monkeypatch, isolated_home):
    from claude_sessions import config, events
    from claude_sessions import worklog_hook
    calls = []

    def boom(*_a, **_k):
        raise OSError('settings unreadable')

    monkeypatch.setattr(config, 'load_settings', boom)
    monkeypatch.setattr(events, 'record', lambda *a, **k: calls.append(a) or True)
    assert worklog_hook._enabled_for(str(isolated_home)) is False
    assert calls and calls[0][0] == 'worklog'


# concise hook: an import failure must still exit 0

def test_concise_hook_exits_zero_when_rule_import_fails(monkeypatch):
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        'claude_sessions', 'concise_hook.py')
    monkeypatch.setitem(sys.modules, 'claude_sessions.hookrules', None)
    with pytest.raises(SystemExit) as e:
        runpy.run_path(path, run_name='__main__')
    assert e.value.code == 0


# checkpoints: a diff must see changes past the read cap

def test_diff_versions_sees_change_past_400000_chars(monkeypatch, tmp_path):
    from claude_sessions import checkpoints
    monkeypatch.setattr(checkpoints, '_sdir', lambda sid, cfgdir=None: str(tmp_path))
    key = checkpoints._key('f.txt')
    (tmp_path / f'{key}@v1').write_text('a' * 400000 + 'X\n', encoding='utf-8')
    (tmp_path / f'{key}@v2').write_text('a' * 400000 + 'Y\n', encoding='utf-8')
    diff = checkpoints.diff_versions('sid', 'f.txt', 1, 2)
    assert 'X' in diff and 'Y' in diff


# accounts: settings are re-read before a switch is saved

def test_account_switch_keeps_settings_changed_during_menu(monkeypatch, isolated_home):
    from claude_sessions import accounts, config, harnesses
    on_disk = {'claude_config_dir': '', 'theme': 'dark'}
    saved = []
    monkeypatch.setattr(accounts, 'menu', lambda items, title: 'switch')
    monkeypatch.setattr(accounts, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(config, 'load_settings', lambda: dict(on_disk))
    monkeypatch.setattr(config, 'save_settings', lambda s: saved.append(dict(s)) or True)
    accounts._account_actions({'claude_config_dir': ''}, '', hid=harnesses.DEFAULT)
    assert saved and saved[0].get('theme') == 'dark'


# omniroute: an HTTP error answer means the host is up

def test_is_reachable_true_when_host_answers_with_http_error(monkeypatch):
    from claude_sessions import omniroute

    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 404, 'not found', None, None)

    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', fake_urlopen)
    assert omniroute.is_reachable('http://127.0.0.1:1') is True


# omniroute: the binary is resolved with the CWD-safe finder

def test_omniroute_cli_resolves_binary_with_proc_which(monkeypatch):
    from claude_sessions import omniroute, proc
    asked = []
    monkeypatch.setattr(proc, 'which', lambda name, *a, **k: asked.append(name))
    assert omniroute._cli(['--version']) is None
    assert asked == ['omniroute']
