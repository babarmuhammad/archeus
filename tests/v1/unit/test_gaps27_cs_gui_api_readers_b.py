"""T-2014: gap probes for the read-only and listing handlers of claude_sessions/gui_api.py
at worktree pv20-fyf1.

Source lines leaned on: gui_api.py:127-137 (call(), PARAM_CHECKS, _REQUEST_PARAMS),
996-1000 (api_transcript), 1096-1098 (api_tags_get), 1115-1125 (api_usage_daily),
1233-1236 (api_search_index), 1832-1834 (api_agent_read), 2100-2102 (api_skill_read),
2199-2203 (api_mcp_detail), 2225 (api_mcp_add, the '--' fence), 3044-3051 (api_loop_md_get),
3146-3152 (api_system_prompt_get), 2858-2871 (api_claude_md_get); stats.py:537-541
(usage_by_day); transcripts.py:21-60 (iter_json); transcript.py:68-85 (page);
mcp.py:260-281 (mcp_cli); store.py:60-79 (is_encoded, project_folder); gui.py:675-690
(_api maps BadRequest and ValueError to 400, anything else to 500).

Faked: the config root and home (tmp_path via monkeypatch), the session store lookup
(one tmp transcript), the usage corpus (an empty list), the Claude executable and
proc.run (a recorder that starts nothing), account_env. Nothing spawns a process,
opens a socket or reads the real home. Direct calls skip call()'s cfgdir check where
the case needs a tmp config root; call() is used wherever the wire-level rule is the
thing under test.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from claude_sessions import config as _c  # noqa: E402
from claude_sessions import gui_api, mcp, proc, transcripts  # noqa: E402
from claude_sessions import transcript as _transcript  # noqa: E402

FAKE_KEY = 'sk-ant-api03-' + 'x' * 40


class _Run:
    def __init__(self, stdout=''):
        self.returncode = 0
        self.stdout = stdout
        self.stderr = ''


@pytest.fixture
def root(tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    monkeypatch.setattr(_c, 'config_dir', str(cfg))
    monkeypatch.setattr(_c, 'settings_file', str(cfg / 'archeus.json'))
    monkeypatch.setattr(gui_api, '_entries', lambda hid='': [])
    return cfg


# ── api_usage_daily: the days window ────────────────────────────

def test_usage_daily_non_numeric_days_is_a_value_error_the_gui_maps_to_400(root):
    with pytest.raises(ValueError):
        gui_api.api_usage_daily({'days': 'abc'}, None)


@pytest.mark.parametrize('days', ['0', '-3'])
def test_usage_daily_zero_or_negative_days_returns_no_rows(root, days):
    assert gui_api.api_usage_daily({'days': days}, None) == {'days': []}


@pytest.mark.xfail(strict=True, reason="archeus/claude_sessions/gui_api.py:1120 days=int(...) is "
                   "unbounded, and stats.py:541 timedelta(days=days-1) then raises OverflowError "
                   "(not a ValueError), which gui.py:_api turns into a 500")
def test_usage_daily_huge_days_is_refused_not_an_overflow(root):
    with pytest.raises((gui_api.BadRequest, ValueError)):
        gui_api.call(gui_api.api_usage_daily, {'days': '3000000'}, None)


# ── api_transcript: paging window ───────────────────────────────

def test_transcript_limit_is_capped_and_a_negative_offset_is_floored(root, monkeypatch):
    seen = {}

    def fake_page(path, offset, limit):
        seen.update(offset=offset, limit=limit)
        return {'messages': [], 'offset': offset, 'next_offset': offset, 'more': False}

    monkeypatch.setattr(gui_api._store, 'session_file', lambda cfg, enc, sid: str(root / 'x.jsonl'))
    monkeypatch.setattr(_transcript, 'page', fake_page)
    gui_api.api_transcript({'enc': 'proj-a', 'sid': 's1', 'limit': '99999999999',
                            'offset': '-5'}, None)
    assert seen == {'offset': 0, 'limit': gui_api._TRANSCRIPT_PAGE}


def test_transcript_non_numeric_offset_is_a_value_error_not_a_crash(root, monkeypatch):
    monkeypatch.setattr(gui_api._store, 'session_file', lambda cfg, enc, sid: str(root / 'x.jsonl'))
    with pytest.raises(ValueError):
        gui_api.api_transcript({'enc': 'proj-a', 'sid': 's1', 'offset': '1e3'}, None)


# ── transcript reader: BOM ──────────────────────────────────────

def test_iter_json_drops_a_utf8_bom_on_the_first_line(tmp_path):
    p = tmp_path / 's.jsonl'
    p.write_bytes('﻿{"type": "user"}\n{"type": "assistant"}\n'.encode('utf-8'))
    assert list(transcripts.iter_json(str(p))) == [{'type': 'user'}, {'type': 'assistant'}]


# ── api_loop_md_get and api_system_prompt_get: BOM on file reads ─

def test_loop_md_get_user_scope_reads_the_named_file(root):
    (root / 'loop.md').write_text('check the build\n', encoding='utf-8')
    out = gui_api.api_loop_md_get({'scope': 'user', 'cfgdir': str(root)}, None)
    assert out == {'text': 'check the build\n', 'file': str(root / 'loop.md'), 'exists': True}


def test_loop_md_get_project_scope_with_no_directory_is_bad_request(root):
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_loop_md_get, {'scope': 'project', 'path': ''}, None)


@pytest.mark.xfail(strict=True, reason="archeus/claude_sessions/gui_api.py:3047 reads loop.md as "
                   "'utf-8', not 'utf-8-sig', so a BOM comes back as U+FEFF in the text; "
                   "agents.py:40 and skills.py:108 already read with utf-8-sig")
def test_loop_md_get_does_not_return_a_bom(root):
    (root / 'loop.md').write_bytes('﻿check the build'.encode('utf-8'))
    out = gui_api.api_loop_md_get({'scope': 'user', 'cfgdir': str(root)}, None)
    assert out['text'] == 'check the build'


@pytest.mark.xfail(strict=True, reason="archeus/claude_sessions/gui_api.py:3150 reads "
                   "system-prompt.txt as 'utf-8', not 'utf-8-sig', so a BOM comes back as U+FEFF")
def test_system_prompt_get_does_not_return_a_bom(root):
    enc = 'proj-a'
    folder = root / 'projects' / enc
    folder.mkdir(parents=True)
    (folder / 'system-prompt.txt').write_bytes('﻿be terse'.encode('utf-8'))
    out = gui_api.api_system_prompt_get({'enc': enc, 'cfgdir': str(root)}, None)
    assert out['text'] == 'be terse'


# ── file readers that take a path off the wire ──────────────────

@pytest.mark.xfail(strict=True, reason="archeus/claude_sessions/gui_api.py:1833 api_agent_read "
                   "hands q['file'] straight to agents.parse_agent with no containment check; "
                   "api_agent_delete at gui_api.py:1865 refuses the same paths via _managed_path_ok")
def test_agent_read_refuses_a_file_outside_the_managed_folders(root, tmp_path):
    secret = tmp_path / 'loot' / 'notes.md'
    secret.parent.mkdir()
    secret.write_text('---\nname: x\n---\nTOKEN_LIVES_HERE\n', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_agent_read, {'file': str(secret)}, None)


@pytest.mark.xfail(strict=True, reason="archeus/claude_sessions/gui_api.py:2101 api_skill_read "
                   "hands q['dir'] to skills.parse_skill (reads <dir>/SKILL.md) with no containment "
                   "check, unlike the managed-path guard on the skill delete handler")
def test_skill_read_refuses_a_skill_dir_outside_the_managed_folders(root, tmp_path):
    d = tmp_path / 'loot'
    d.mkdir()
    (d / 'SKILL.md').write_text('---\nname: x\n---\nTOKEN_LIVES_HERE\n', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_skill_read, {'dir': str(d)}, None)


# ── api_mcp_detail: argv and output ─────────────────────────────

@pytest.fixture
def mcp_recorder(monkeypatch):
    calls = []

    def fake_run(argv, env=None, timeout=None):
        calls.append(list(argv))
        return _Run(stdout='')

    monkeypatch.setattr(mcp, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(_c, 'account_env', lambda cfgdir=None: {})
    monkeypatch.setattr(proc, 'run', fake_run)
    return calls


def test_mcp_detail_runs_get_with_the_name_as_its_last_argv(mcp_recorder):
    gui_api.api_mcp_detail({'name': 'github'}, None)
    assert mcp_recorder[-1][-2:] == ['get', 'github']


@pytest.mark.xfail(strict=True, reason="archeus/claude_sessions/gui_api.py:2200 api_mcp_detail "
                   "passes q['name'] as argv with no '--' fence, so an option-shaped name reaches "
                   "`claude mcp get` as a flag; api_mcp_add at gui_api.py:2225 fences its argv with '--'")
def test_mcp_detail_fences_an_option_shaped_name(mcp_recorder):
    gui_api.api_mcp_detail({'name': '--help'}, None)
    argv = mcp_recorder[-1]
    assert argv[argv.index('--help') - 1] == '--'


@pytest.mark.xfail(strict=True, reason="archeus/claude_sessions/gui_api.py:2203 api_mcp_detail "
                   "returns the raw `claude mcp get` output unredacted; events.py:100-114 runs "
                   "the same kind of text through archeus.core.redact.redact before it is stored")
def test_mcp_detail_masks_a_key_the_cli_prints(mcp_recorder, monkeypatch):
    monkeypatch.setattr(proc, 'run', lambda argv, env=None, timeout=None:
                        _Run(stdout='Environment: ANTHROPIC_API_KEY=%s\n' % FAKE_KEY))
    out = gui_api.api_mcp_detail({'name': 'github'}, None)
    assert FAKE_KEY not in out['text']
