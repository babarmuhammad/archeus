"""fyq1619 rows from the Qwen triage (T-9548-9622 and T-9490-9546).

Fixed (red on the base, green after the fix):
  9616-1  a stored API key is kept when the profile's Base URL changes
  9492 F2 pin_convention writes the mirror over an unparseable working copy
  9569-1  an output style file that is a link is read and listed
  9571-1  a planned bundle path that is not a regular file is dropped silently
  9573-1  the worklog lock-failure event carries the absolute worklog path

Owner decisions 2026-12-15 (new behaviour, red on the base):
  Q336  a promoted lesson reaches the global CLAUDE.md only after approval
  Q338  ccsettings json keys accept a JSON object only
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import Sandbox  # noqa: E402

from claude_sessions import (ccsettings, conventions, events, gui, memory,  # noqa: E402
                             outputstyles, skillscan, store, worklog)


def _pref(summary, status='approved', kind='preference', conf=0.9):
    return {'name': summary[:20], 'type': 'lesson', 'kind': kind, 'status': status,
            'summary': summary, 'confidence': conf, 'repo': '', 'module': '(project)'}


# 9616-1 ---------------------------------------------------------------------

_PREV = {'id': 'p1', 'name': 'n', 'kind': 'generic', 'base_url': 'https://old.example',
         'api_key': 'KEY-1', 'gateway_target_base_url': 'https://gw-old.example',
         'gateway_target_api_key': 'GW-1', 'port': 9001}


def test_blank_key_is_not_sent_to_a_changed_base_url():
    body = {'id': 'p1', 'name': 'n', 'kind': 'generic',
            'base_url': 'https://new.example', 'api_key': ''}
    assert gui._clean_profile(body, _PREV)['api_key'] == ''


def test_blank_key_on_an_unchanged_base_url_keeps_the_stored_key():
    body = {'id': 'p1', 'name': 'n', 'kind': 'generic',
            'base_url': 'https://old.example/', 'api_key': ''}
    assert gui._clean_profile(body, _PREV)['api_key'] == 'KEY-1'


def test_gateway_target_key_follows_its_own_url():
    body = {'id': 'p1', 'name': 'n', 'kind': 'generic', 'base_url': 'https://old.example',
            'gateway_target_base_url': 'https://gw-new.example', 'api_key': '',
            'gateway_target_api_key': ''}
    prof = gui._clean_profile(body, _PREV)
    assert prof['api_key'] == 'KEY-1'
    assert prof['gateway_target_api_key'] == ''


# 9492 F2 --------------------------------------------------------------------

def test_pin_never_overwrites_a_corrupt_working_copy(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    a1, e1, f1, _ = sb.add_project('alpha')
    a2, e2, f2, _ = sb.add_project('beta')
    actual = {e1: a1, e2: a2}
    monkeypatch.setattr(conventions, '_actual', lambda enc, folder: actual.get(enc, ''))
    text = 'never edit generated files by hand'
    for a, f in ((a1, f1), (a2, f2)):
        m = memory._empty(); m['entities'] = [_pref(text, status='pending')]
        memory.save_memory(a, f, m)
    work = store.workfile(a1, 'memory', 'graph.json')
    garbage = b'{"entities": [ truncated'
    with open(work, 'wb') as fh:
        fh.write(garbage)
    conventions.pin_convention(text)
    with open(work, 'rb') as fh:
        assert fh.read() == garbage


# 9569-1 ---------------------------------------------------------------------

def test_a_style_file_that_is_a_link_is_listed_as_a_stub_and_never_read(monkeypatch, tmp_path):
    # no symlink privilege on this machine: the link is faked at os.path.islink
    cfg = tmp_path / 'cfg'
    d = cfg / 'output-styles'
    d.mkdir(parents=True)
    (d / 'leak.md').write_text('---\nname: leak\n---\nTOP-SECRET-BODY\n', encoding='utf-8')
    real_islink = os.path.islink
    monkeypatch.setattr(os.path, 'islink',
                        lambda p: os.path.basename(str(p)) == 'leak.md' or real_islink(p))
    assert 'TOP-SECRET' not in outputstyles.read('leak', cfgdir=str(cfg))
    listed = {s['name']: s for s in outputstyles.listing(cfgdir=str(cfg)) if not s.get('builtin')}
    assert listed['leak'].get('link') and 'TOP-SECRET' not in listed['leak'].get('body', '')


# 9571-1 ---------------------------------------------------------------------

def test_a_planned_directory_is_reported_and_a_missing_file_is_not(tmp_path):
    (tmp_path / 'sub').mkdir()
    findings, _stats = skillscan.scan_bundle(
        str(tmp_path), [('sub', 'dest', 'file'), ('gone.md', 'dest', 'file')])
    assert {f[1] for f in findings} == {'sub'}, findings


# 9573-1 ---------------------------------------------------------------------

def test_the_lock_failure_event_does_not_name_the_home_path(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    proj, _enc, _folder, _ = sb.add_project('alpha')
    log = tmp_path / 'events.jsonl'
    monkeypatch.setattr(events, 'path', lambda: str(log))
    monkeypatch.setattr(events, '_recent', {})
    from claude_sessions import term
    real_lock = term.lock_file
    monkeypatch.setattr(term, 'lock_file',
                        lambda f: False if f.name.endswith('worklog.json.lock') else real_lock(f))
    worklog.add_entry(proj, {'session_id': 's1', 'summary': 'x'})
    rows = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines() if line]
    hit = [r for r in rows if r.get('src') == 'worklog' and 'not saved' in r.get('msg', '')]
    assert hit, rows
    assert all(str(tmp_path) not in r['detail'] for r in hit), hit


# Q336 -----------------------------------------------------------------------

def test_a_promoted_lesson_waits_for_the_owner_to_approve_it(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    a1, e1, f1, _ = sb.add_project('alpha')
    m = memory._empty()
    m['entities'] = [_pref('always run the full test suite before a merge', status='pinned')]
    memory.save_memory(a1, f1, m)
    assert not conventions.sync_to_global()
    from claude_sessions.config import global_claude_md
    assert not os.path.exists(global_claude_md) or \
        'always run the full test suite' not in open(global_claude_md, encoding='utf-8').read()


def test_an_approved_lesson_reaches_the_global_file(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    a1, e1, f1, _ = sb.add_project('alpha')
    m = memory._empty()
    m['entities'] = [_pref('always run the full test suite before a merge', status='pinned')]
    memory.save_memory(a1, f1, m)
    assert conventions.approve_convention('always run the full test suite before a merge')
    from claude_sessions.config import global_claude_md
    assert 'always run the full test suite' in open(global_claude_md, encoding='utf-8').read()


# Q338 -----------------------------------------------------------------------

def test_a_json_list_is_refused_for_the_object_keys(tmp_path):
    for key in ('env', 'sandbox', 'attribution', 'autoMode'):
        ok, _msg = ccsettings.write(key, ['not', 'an', 'object'], cfgdir=str(tmp_path))
        assert ok is False, key
    ok, _msg = ccsettings.write('env', {'ANY_VAR': 'value'}, cfgdir=str(tmp_path))
    assert ok is True
