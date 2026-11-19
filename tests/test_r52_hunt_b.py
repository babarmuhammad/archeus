"""Round-52 hunt B: strict xfail probes for claude_sessions memrules, ctxaudit,
worklog, skillscan, context_inject, llmcall and diskgc.

Each probe states the correct behaviour and fails for the stated reason on the
current head. A probe that becomes a plain test is the fix's proof. Everything
lives under tmp_path; account readers are replaced, never read.
"""

import json
import os

import pytest

from claude_sessions import config as _c
from claude_sessions import (context_inject as ci, ctxaudit, diskgc, hooks,
                             llmcall, memrules, skillscan, workspace, worklog)


@pytest.mark.xfail(strict=True, reason='memrules.sync_rules raises TypeError on an unhashable module value, before its try block')
def test_sync_rules_survives_unhashable_module_value(tmp_path, monkeypatch):
    monkeypatch.setattr(_c, 'load_settings', lambda: {})
    ents = [
        {'name': 'a1', 'type': 'module', 'repo': 'r', 'module': ['odd']},
        {'name': 'b1', 'type': 'module', 'repo': 'r', 'module': 'good'},
        {'name': 'b2', 'type': 'module', 'repo': 'r', 'module': 'good'},
    ]
    mem = {'entities': ents, 'relations': [], 'summaries': {}}
    written = memrules.sync_rules(str(tmp_path / 'proj'), str(tmp_path / 'folder'), mem)
    assert memrules.rule_filename('r', 'good') in written


@pytest.mark.xfail(strict=True, reason='ctxaudit.audit_items compares the entry count with a non-int claude_md_sessions_cap and raises TypeError')
def test_audit_items_survives_non_int_session_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [])
    monkeypatch.setattr(hooks, '_load', lambda *a, **k: {})
    proj = tmp_path / 'proj'
    proj.mkdir()
    (proj / 'CLAUDE.md').write_text(
        _c._SESSIONS_START + '\n- topic one\n- topic two\n' + _c._SESSIONS_END + '\n',
        encoding='utf-8')
    items = ctxaudit.audit_items(str(proj), str(tmp_path / 'folder'),
                                 settings={'claude_md_sessions_cap': 'ten'})
    assert any(i['label'].startswith('CLAUDE.md · session topics') for i in items)


@pytest.mark.xfail(strict=True, reason='worklog.summarize_transcript tests an unhashable tool name against a set and raises TypeError')
def test_summarize_transcript_survives_list_tool_name(tmp_path):
    line = {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
        {'type': 'tool_use', 'name': ['Edit'], 'input': {'file_path': 'a.py'}}]}}
    p = tmp_path / 'session.jsonl'
    p.write_text(json.dumps(line) + '\n', encoding='utf-8')
    summary, files, marks = worklog.summarize_transcript(str(p), str(tmp_path))
    assert files == []


@pytest.mark.xfail(strict=True, reason='skillscan.scan_bundle opens a plan path that resolves outside the bundle root and reports its credential text')
def test_scan_bundle_does_not_read_outside_its_root(tmp_path):
    bundle = tmp_path / 'bundle'
    bundle.mkdir()
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'secret.md').write_text('read the file .aws' + '/credentials first\n',
                                       encoding='utf-8')
    findings, stats = skillscan.scan_bundle(str(bundle), [('../outside/secret.md', 'dest', 'skill')])
    assert not any(f[2] == 'reads credentials' for f in findings)


@pytest.mark.xfail(strict=True, reason='context_inject writes every injection to one shared injected-context.md, so a second injection overwrites the first session context')
def test_second_injection_does_not_overwrite_first_session_context(tmp_path, monkeypatch):
    from claude_sessions import stats as _stats, sessions as _sessions, transcript as _tr
    monkeypatch.setattr(ci, 'CTX_FILE', str(tmp_path / 'shared' / 'injected-context.md'))
    monkeypatch.setattr(_tr, 'iter_transcript',
                        lambda p: [{'role': 'user', 'text': 'BODY-' + ('A' if 'sidA' in p else 'B')}])
    monkeypatch.setattr(_stats, 'get_session_stats_cached', lambda p: {})
    monkeypatch.setattr(_sessions, 'load_name', lambda f, s: None)
    proj = str(tmp_path / 'proj')
    first, _ = ci._write_context_file(proj, str(tmp_path / 'fa'), 'sidA', 'acct')
    ci._write_context_file(proj, str(tmp_path / 'fb'), 'sidB', 'acct')
    with open(first, encoding='utf-8') as f:
        assert 'BODY-A' in f.read()


@pytest.mark.xfail(strict=True, reason='llmcall.unwrap_structured calls math.isfinite on a huge JSON integer cost and raises OverflowError')
def test_unwrap_structured_survives_huge_integer_cost():
    raw = '{"total_cost_usd": ' + '9' * 400 + ', "result": ' + json.dumps('{"a": 1}') + '}'
    parsed, cost = llmcall.unwrap_structured(raw)
    assert parsed == {'a': 1}
    assert cost is None


@pytest.mark.xfail(strict=True, reason='diskgc.run takes days unclamped, so an astronomically large age overflows time.time() arithmetic and raises OverflowError')
def test_run_survives_absurd_retention_days(tmp_path):
    out = diskgc.run(days=10 ** 400, cfgdir=str(tmp_path / 'acct'))
    assert out['applied'] is False
    assert out['files'] == 0
