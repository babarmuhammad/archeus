"""FYQ-408 rows: worklog summary bounds (T-3059) and the worklog hook's Stop
contract (T-3060). Every path is under tmp_path; no subprocess, no network.

Red before the fix: the touched-file set is sorted whole, the hook captures on
Stop, and the uninstall/installed check cannot see a Stop entry an older build
left.
"""

import copy
import io
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import config, hooks, worklog
from claude_sessions import worklog_hook as wh
from claude_sessions.paths import encode_component

FILES_N = 5000
SORT_MAX = 500


@pytest.fixture(autouse=True)
def _no_real_home(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)


# ── T-3059: summarize_transcript bounds ──────────────────────

def _write(tmp_path, name, *records):
    p = tmp_path / name
    p.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in records) + '\n',
                 encoding='utf-8')
    return str(p)


def _user(text):
    return {'type': 'user', 'message': {'role': 'user',
                                        'content': [{'type': 'text', 'text': text}]}}


def _edit(name, path):
    return {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
        {'type': 'tool_use', 'name': name, 'input': {'file_path': path}}]}}


def _failed(content):
    return {'type': 'user', 'message': {'role': 'user', 'content': [
        {'type': 'tool_result', 'is_error': True, 'content': content}]}}


def test_files_set_and_final_sort_are_bounded(tmp_path, monkeypatch):
    # kills worklog.py:198: the final sort must not receive all 5,000 paths; the
    # answer must stay the 20 smallest overall.
    root = tmp_path / 'proj'
    (root / 'pkg').mkdir(parents=True)
    names = ['pkg/mod_%04d.py' % i for i in range(FILES_N)]
    order = list(names)
    random.Random(408).shuffle(order)
    records = [_edit('Write', os.path.join(str(root), n.replace('/', os.sep))) for n in order]
    tp = _write(tmp_path, 'many.jsonl', *records)
    expected = sorted(names)[:20]

    recorded = []
    real_sorted = sorted

    def spy_sorted(x, *a, **k):
        if isinstance(x, (list, set, tuple, frozenset)) \
                and all(isinstance(i, str) for i in x):
            recorded.append(len(x))
        return real_sorted(x, *a, **k)

    monkeypatch.setattr('builtins.sorted', spy_sorted)
    _summary, files, _marks = worklog.summarize_transcript(tp, str(root))

    assert files == expected
    assert recorded, 'the spy never saw a sort'
    assert max(recorded) <= SORT_MAX


def test_a_short_transcript_is_untouched_by_the_bound(tmp_path):
    root = tmp_path / 'proj'
    (root / 'app').mkdir(parents=True)
    (root / 'tests').mkdir()
    tp = _write(tmp_path, 'short.jsonl',
                _user('fix the login form in app forms'),
                _edit('Edit', str(root / 'app' / 'forms.py')),
                _edit('Write', str(root / 'app' / 'validators.py')),
                _edit('Edit', str(root / 'tests' / 'test_forms.py')),
                _failed('ValueError: could not parse the expiry date field'))

    summary, files, marks = worklog.summarize_transcript(str(tp), str(root))

    assert summary == 'fix the login form in app forms'
    assert files == ['app/forms.py', 'app/validators.py', 'tests/test_forms.py']
    assert marks == {'tool_errors': 1,
                     'last_error': 'ValueError: could not parse the expiry date field',
                     'outcome': 'error'}


# ── T-3060: worklog hook Stop contract ───────────────────────

def _ours_hook():
    return {'type': 'command', 'command': hooks._worklog_hook_command(), 'timeout': 10}


class _Settings:
    """In-memory replacement for hooks._load/hooks._save; nothing under a real home opens."""

    def __init__(self, monkeypatch, doc):
        self.doc = doc
        monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: copy.deepcopy(self.doc))

        def save(d, cfgdir=None):
            self.doc = copy.deepcopy(d)
            return True
        monkeypatch.setattr(hooks, '_save', save)


def _mentions_worklog(doc):
    hits = []
    for block in (doc.get('hooks'), doc.get('hooks_disabled')):
        if not isinstance(block, dict):
            continue
        for entries in block.values():
            for e in entries if isinstance(entries, list) else []:
                hs = e.get('hooks') if isinstance(e, dict) else None
                for h in hs if isinstance(hs, list) else []:
                    if isinstance(h, dict) and 'worklog_hook.py' in str(h.get('command', '')):
                        hits.append(str(h['command']))
    return hits


def test_uninstall_sweeps_a_stop_entry_left_by_an_older_build(monkeypatch):
    # kills hooks.py uninstall: a Stop entry naming worklog_hook.py must go too
    doc = {'hooks': {
        'Stop': [{'hooks': [_ours_hook()]}],
        'SessionStart': [{'hooks': [_ours_hook()]}],
        'SessionEnd': [{'hooks': [_ours_hook()]}],
    }}
    st = _Settings(monkeypatch, doc)
    assert hooks.uninstall_worklog_hook(cfgdir='synthetic-cfg') is True
    assert hooks.worklog_hook_installed(cfgdir='synthetic-cfg') is False
    assert _mentions_worklog(st.doc) == []


def test_installed_is_true_when_only_a_stop_entry_is_armed(monkeypatch):
    _Settings(monkeypatch, {'hooks': {'Stop': [{'hooks': [_ours_hook()]}]}})
    assert hooks.worklog_hook_installed(cfgdir='synthetic-cfg') is True


def test_the_sweep_leaves_foreign_hooks_untouched(monkeypatch):
    foreign_stop = {'hooks': [{'type': 'command', 'timeout': 10,
                               'command': '"python" "/elsewhere/other_hook.py"'}]}
    foreign_start = {'matcher': 'startup', 'hooks': [{'type': 'command', 'command': 'echo hi'}]}
    doc = {'hooks': {'Stop': [foreign_stop], 'SessionStart': [foreign_start]}}
    before = copy.deepcopy(doc)
    st = _Settings(monkeypatch, doc)
    assert hooks.uninstall_worklog_hook(cfgdir='synthetic-cfg') is True
    assert st.doc == before
    assert hooks.worklog_hook_installed(cfgdir='synthetic-cfg') is False


def test_the_sweep_keeps_a_foreign_sibling_sharing_our_entry(monkeypatch):
    foreign = {'type': 'command', 'command': 'git status -sb'}
    doc = {'hooks': {'Stop': [{'matcher': 'x', 'hooks': [foreign, _ours_hook()]}]}}
    st = _Settings(monkeypatch, doc)
    assert hooks.uninstall_worklog_hook(cfgdir='synthetic-cfg') is True
    assert st.doc['hooks']['Stop'] == [{'matcher': 'x', 'hooks': [foreign]}]


def _feed(monkeypatch, tmp_path, event):
    cwd = str(tmp_path)
    enc = encode_component(os.path.abspath(cwd))
    monkeypatch.setattr(config, 'load_settings',
                        lambda: {'project_defaults': {enc: {'worklog': True}}})
    tp = tmp_path / 't.jsonl'
    tp.write_text('', encoding='utf-8')
    seen = []
    monkeypatch.setattr(worklog, 'capture_session', lambda *a: seen.append(a))
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(
        {'hook_event_name': event, 'cwd': cwd, 'session_id': 's1', 'transcript_path': str(tp)})))
    return seen, str(tp)


def test_stop_does_not_capture(monkeypatch, tmp_path, capsys):
    # the installer's own decision (hooks.py _WORKLOG_EVENTS): Stop re-streams the
    # transcript every turn, so the hook must not capture on it
    seen, _tp = _feed(monkeypatch, tmp_path, 'Stop')
    assert wh.main() == 0
    assert seen == []
    assert capsys.readouterr().out == ''


def test_session_end_captures_exactly_once(monkeypatch, tmp_path, capsys):
    seen, tp = _feed(monkeypatch, tmp_path, 'SessionEnd')
    assert wh.main() == 0
    assert seen == [(str(tmp_path), 's1', tp)]
    assert capsys.readouterr().out == ''


def test_session_start_still_injects_the_digest(monkeypatch, tmp_path, capsys):
    cwd = tmp_path / 'proj'
    (cwd / '.archeus' / 'memory').mkdir(parents=True)
    (cwd / '.archeus' / 'memory' / 'worklog.json').write_text('{}', encoding='utf-8')
    enc = encode_component(os.path.abspath(str(cwd)))
    monkeypatch.setattr(config, 'load_settings',
                        lambda: {'project_defaults': {enc: {'worklog': True}}})
    monkeypatch.setattr(worklog, 'render_digest', lambda p: 'Recent work: fixed the parser')
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(
        {'hook_event_name': 'SessionStart', 'cwd': str(cwd)})))
    assert wh.main() == 0
    out = json.loads(capsys.readouterr().out)
    assert out == {'hookSpecificOutput': {
        'hookEventName': 'SessionStart',
        'additionalContext': 'Recent work: fixed the parser'}}


def test_install_uninstall_round_trip_leaves_no_reference(tmp_path):
    cfg = tmp_path / 'claude-config'
    assert hooks.install_worklog_hook(cfgdir=str(cfg)) is True
    assert hooks.uninstall_worklog_hook(cfgdir=str(cfg)) is True
    assert hooks.install_worklog_hook(cfgdir=str(cfg)) is True
    assert hooks.uninstall_worklog_hook(cfgdir=str(cfg)) is True
    text = (cfg / 'settings.json').read_text(encoding='utf-8')
    assert 'worklog_hook.py' not in text
    assert hooks.worklog_hook_installed(cfgdir=str(cfg)) is False
