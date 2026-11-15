"""T-2061: follow-ups from the Qwen T-1930 review (F1-F3, F6-F9, F11).

Each test here fails on the pre-fix source. F5 and F10 and the F4 items were already
fixed in the tree (no test). F7's corrupt-file repair is kept as a strict xfail because
tests/v1/unit/test_gaps27_cs_sessions_a.py:145 pins the refusal.
"""

import json
import os
import subprocess
import time

import pytest

from claude_sessions import config, diskgc, events, llmcall, mcp, quota, recall, sessions, worklog

FAKE_OAT = 'sk-ant-oat01-' + 'Q' * 40
FAKE_GH = 'ghp_' + 'Z' * 36
DAY = 86400


class FakeProc:
    def __init__(self, rc=0, stdout=''):
        self.pid = 4242
        self.returncode = rc
        self._stdout = stdout

    def poll(self):
        return self.returncode

    def communicate(self, input=None, timeout=None):
        return (self._stdout, None)


@pytest.fixture
def no_events(monkeypatch):
    recorded = []
    monkeypatch.setattr(events, 'record', lambda *a, **k: recorded.append((a, k)) or True)
    return recorded


def _acct(tmp_path):
    acct = tmp_path / 'acct'
    (acct / 'projects' / 'D--x').mkdir(parents=True)
    return acct


def _aged(path, days):
    path.write_bytes(b'x')
    t = time.time() - days * DAY
    os.utime(path, (t, t))
    return path


# ── F1: a reference file quarantined during the sweep protects nothing ──
# Owner question: tests/test_gaps6_claude_sessions_diskgc_b.py:171 pins the opposite
# (a corrupt tags.json is treated as empty and the sibling transcript is removed).

@pytest.mark.xfail(strict=True, reason=(
    'F1 owner question: a corrupt reference file quarantined during the sweep is treated '
    'as empty, so its sessions lose protection (diskgc.py:91-95, 103-106); pinned the '
    'other way by tests/test_gaps6_claude_sessions_diskgc_b.py:171'))
@pytest.mark.parametrize('ref', ['tags.json', 'last-session.json'])
def test_a_reference_file_quarantined_during_the_sweep_keeps_its_transcripts(
        tmp_path, monkeypatch, no_events, ref):
    acct = _acct(tmp_path)
    if ref == 'tags.json':
        path = acct / 'projects' / 'D--x' / ref
        path.write_text('{"aaaa": ["keep"]', encoding='utf-8')
    else:
        path = acct / 'projects' / ref
        path.write_text('{"D--x": {"session_id": "aaaa"}', encoding='utf-8')
    keep = _aged(acct / 'projects' / 'D--x' / 'aaaa.jsonl', 400)
    diskgc.run(days=30, apply=True, cfgdir=str(acct))
    assert keep.exists()
    assert not path.exists()


# ── F2: an overflowing port (1e400 parses to inf) is skipped, not raised ──

@pytest.mark.parametrize('port', [float('inf'), float('-inf')])
def test_an_overflowing_stored_port_does_not_break_the_allocator(port):
    s = {'providers': [{'id': 'a', 'port': port}]}
    assert config.free_profile_port(s) == config.PROFILE_PORT_BASE
    assert config.gateway_port_of({'port': port}) == config.PROFILE_PORT_BASE + 1


# ── F3: a boolean retention setting is not read as one day ──

@pytest.mark.parametrize('value', ['true', 'false'])
def test_a_boolean_cleanup_period_falls_back_to_the_default(tmp_path, value):
    acct = tmp_path / 'acct'
    acct.mkdir()
    (acct / 'settings.json').write_text('{"cleanupPeriodDays": %s}' % value, encoding='utf-8')
    assert diskgc.policy_days(str(acct)) == diskgc.DEFAULT_DAYS


# ── F6: an MCP name that is not a plain name is refused before sentinels ──

@pytest.mark.parametrize('name', ['a<!-- MCP:b', 'a<!--b'])
def test_an_mcp_name_with_markup_is_refused_before_the_file_is_touched(tmp_path, monkeypatch, name):
    md = tmp_path / 'CLAUDE.md'
    monkeypatch.setattr(config, 'global_claude_md_for', lambda cfgdir=None: str(md))
    assert mcp.update_global_claude_md_mcp(name, 'DOC') is False
    assert not md.exists()


# ── F7: a tags.json that cannot be read is not reported as "not a dict" ──

def test_save_tags_on_a_locked_tags_file_reports_unreadable_not_refused(tmp_path, monkeypatch):
    folder = tmp_path / 'proj'
    folder.mkdir()
    path = folder / 'tags.json'
    path.write_text('{"aaaa": ["keep"]}', encoding='utf-8')
    real_open = open

    def locked(file, *a, **k):
        if os.path.abspath(os.fspath(file)) == os.path.abspath(str(path)):
            raise PermissionError('locked')
        return real_open(file, *a, **k)

    monkeypatch.setattr('builtins.open', locked)
    assert sessions.save_tags(str(folder), {'aaaa': ['new']}) is None
    monkeypatch.setattr('builtins.open', real_open)
    assert json.loads(path.read_text(encoding='utf-8')) == {'aaaa': ['keep']}


@pytest.mark.xfail(strict=True, reason=(
    'F7 owner question: a corrupt tags.json is refused, not quarantined and repaired; '
    'pinned by tests/v1/unit/test_gaps27_cs_sessions_a.py:145'))
def test_save_tags_repairs_a_corrupt_tags_file(tmp_path):
    folder = tmp_path / 'proj'
    folder.mkdir()
    (folder / 'tags.json').write_text('{broken', encoding='utf-8')
    assert sessions.save_tags(str(folder), {'abc': ['x']}) is True
    assert json.loads((folder / 'tags.json').read_text(encoding='utf-8')) == {'abc': ['x']}


# ── F8: a dropped worklog episode is recorded as an event ──

def test_add_entry_records_an_event_when_the_episode_is_not_saved(tmp_path, monkeypatch, no_events):
    monkeypatch.setattr(worklog, 'worklog_path', lambda p: str(tmp_path / 'worklog.json'))
    monkeypatch.setattr(worklog, 'save_worklog', lambda p, e: False)
    worklog.add_entry(str(tmp_path), {'session_id': 's1', 'summary': 'lost'})
    assert [a[0] for a, _ in no_events] == ['worklog']


# ── F9: the non-lesson line is redacted, and a non-string source file does not raise ──

def test_a_secret_in_a_module_name_is_redacted_and_a_bad_source_file_does_not_raise():
    entity = {'type': 'concept', 'name': 'Svc', 'module': FAKE_GH, 'summary': 'does things',
              'source_files': [{'p': 1}, 'a.py']}
    text = recall.render_context([(1.0, entity)], {}, 500)[0]
    assert FAKE_GH not in text
    assert 'Svc' in text


# ── F11: a failed run does not hand its raw output to the caller ──

def test_a_failed_run_does_not_return_its_raw_envelope_but_quota_still_gets_it(monkeypatch, no_events):
    noted = []
    envelope = json.dumps({'result': 'auth failed for ' + FAKE_OAT, 'is_error': True})
    monkeypatch.setattr(subprocess, 'Popen', lambda cmd, **kw: FakeProc(rc=1, stdout=envelope))
    monkeypatch.setattr(quota, 'note_failure', lambda cmd, env, stdout: noted.append(stdout))
    res = llmcall.run_headless(['claude'], 'hi')
    assert res.returncode == 1
    assert FAKE_OAT not in res.stdout
    assert noted and FAKE_OAT in noted[0]
