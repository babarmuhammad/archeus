"""Gap tests for background job start (gui_api.api_job_start).

The refusals first (unknown kind, empty agent name), then the enc and folder
rules, then the job bodies each kind hands to start_job. start_job is replaced
by a recorder, so no thread starts and no Claude call is made.
"""
import pytest

from claude_sessions import agents, gui_api, hooks, lessons, mcp, memory, memrules
from harness import Sandbox


@pytest.fixture
def started(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    calls = []

    def record(label, fn, inputs=None):
        calls.append((label, fn, inputs))
        return 'jid'
    monkeypatch.setattr(gui_api, 'start_job', record)
    monkeypatch.setattr(gui_api, '_folder', lambda cfgdir, enc: 'F:%s:%s' % (cfgdir, enc))
    monkeypatch.setattr(gui_api, 'known_repo_dir', lambda raw: raw)
    return calls


def test_job_start_unknown_kind_refused(started):
    with pytest.raises(gui_api.BadRequest, match="unknown job kind 'nope'"):
        gui_api.api_job_start(None, {'kind': 'nope'})
    assert started == []


@pytest.mark.parametrize('name', ['', '   ', None])
def test_job_start_agent_name_required(started, name):
    with pytest.raises(gui_api.BadRequest, match='name is required'):
        gui_api.api_job_start(None, {'kind': 'agent_ai', 'name': name})
    assert started == []


def test_job_start_agent_scope_mapping(started, monkeypatch):
    """Only scope 'project' means project; anything else is user. An empty path
    is passed as None, and the name is stripped."""
    seen = []
    monkeypatch.setattr(agents, 'generate_agent_ai',
                        lambda *a, **k: seen.append(a) or 'AGENT')

    gui_api.api_job_start(None, {'kind': 'agent_ai', 'name': ' helper ',
                                 'description': 'does x', 'scope': 'project',
                                 'path': '', 'category': 'ops'})
    gui_api.api_job_start(None, {'kind': 'agent_ai', 'name': 'other',
                                 'scope': 'everything', 'path': '/proj/x'})
    assert started[0][0] == 'Generating agent helper'
    started[0][1]()
    started[1][1]()

    assert seen == [('helper', 'does x', 'project', None, 'ops'),
                    ('other', '', 'user', '/proj/x', '')]


def test_job_start_folder_only_when_enc(started, monkeypatch):
    """The project folder is resolved only when the request names an enc."""
    folders = []
    monkeypatch.setattr(gui_api, '_folder',
                        lambda cfgdir, enc: folders.append((cfgdir, enc)) or 'FOLDER')

    gui_api.api_job_start(None, {'kind': 'memory_build', 'path': '/p/x'})
    assert folders == []

    gui_api.api_job_start(None, {'kind': 'memory_build', 'path': '/p/x',
                                 'enc': 'Ex', 'cfgdir': 'C'})
    assert folders == [('C', 'Ex')]
    assert [s[0] for s in started] == ['Building memory', 'Building memory']


def test_job_start_bad_enc_refused_before_handler(started):
    """gui_api.call checks enc before the handler runs, so a malformed enc is a
    400 and no job is recorded."""
    with pytest.raises(gui_api.BadRequest, match='invalid enc'):
        gui_api.call(gui_api.api_job_start, None,
                     {'kind': 'memory_build', 'path': '/p/x', 'enc': 'bad/enc'})
    assert started == []


def test_job_start_work_scan_missing_enc_is_400(started):
    """A missing enc on work_scan surfaces through gui_api.call as a 400, not as
    a bare KeyError: call() maps 'enc' to BadRequest."""
    with pytest.raises(gui_api.BadRequest, match='missing parameter: enc'):
        gui_api.call(gui_api.api_job_start, None,
                     {'kind': 'work_scan', 'path': '/p/x'})
    assert started == []


def test_job_start_memory_kinds(started, monkeypatch):
    """memory_ask passes the question through unchanged, even an empty one."""
    asked = []
    monkeypatch.setattr(memory, 'ask_memory',
                        lambda path, folder, q: asked.append((path, folder, q)) or 'ANSWER')

    gui_api.api_job_start(None, {'kind': 'memory_ask', 'path': '/p/x',
                                 'enc': 'Ex', 'cfgdir': 'C', 'question': ''})

    assert started[0][0] == 'Asking memory'
    assert started[0][1]() == 'ANSWER'
    assert asked == [('/p/x', 'F:C:Ex', '')]


def test_job_start_lessons_scan_result(started, monkeypatch):
    monkeypatch.setattr(memory, 'load_memory', lambda p, f: {'mem': p})
    monkeypatch.setattr(lessons, 'pending_sids',
                        lambda folder, mem: ['s1'] if mem == {'mem': '/p/x'} else [])
    monkeypatch.setattr(lessons, 'scan_sessions',
                        lambda path, folder, pend: (2, 5) if pend == ['s1'] else (0, 0))

    gui_api.api_job_start(None, {'kind': 'lessons_scan', 'path': '/p/x', 'enc': 'Ex'})

    assert started[0][0] == 'Learning from sessions'
    assert started[0][1]() == {'added': 2, 'scanned': 5}


def test_job_start_rules_sync_count(started, monkeypatch):
    monkeypatch.setattr(memory, 'load_memory', lambda p, f: {})
    monkeypatch.setattr(memrules, 'sync_rules', lambda p, f, mem: ['a.md', 'b.md'])

    gui_api.api_job_start(None, {'kind': 'rules_sync', 'path': '/p/x', 'enc': 'Ex'})

    assert started[0][0] == 'Rebuilding rules'
    assert started[0][1]() == {'written': 2}


def test_job_start_mcp_analyze_empty_output(started, monkeypatch):
    """An empty analysis is a RuntimeError in the job; a real one is written and
    its doc returned with the result."""
    docs = {'github': ''}
    monkeypatch.setattr(mcp, 'analyze_mcp_tools', lambda name: docs[name])
    written = []
    monkeypatch.setattr(mcp, 'update_global_claude_md_mcp',
                        lambda name, doc, cfgdir=None:
                        written.append((name, doc, cfgdir)) or 'G')

    gui_api.api_job_start(None, {'kind': 'mcp_analyze', 'name': 'github', 'cfgdir': 'C'})

    assert started[0][0] == 'Analyzing MCP github'
    with pytest.raises(RuntimeError, match='No output from Claude'):
        started[0][1]()
    assert written == []

    docs['github'] = '# tools'
    assert started[0][1]() == {'written': 'G', 'doc': '# tools'}
    assert written == [('github', '# tools', 'C')]


def test_job_start_hook_ai_defaults(started, monkeypatch):
    """With no cfgdir the hook generator gets None, and the description is
    queued as the job's one input."""
    seen = []
    monkeypatch.setattr(hooks, '_ai_hook', lambda cfgdir=None: seen.append(cfgdir) or 'HOOK')

    gui_api.api_job_start(None, {'kind': 'hook_ai', 'description': 'log tool calls'})

    assert started[0][0] == 'Generating hook'
    assert started[0][2] == ['log tool calls']
    assert started[0][1]() == 'HOOK'
    assert seen == [None]
