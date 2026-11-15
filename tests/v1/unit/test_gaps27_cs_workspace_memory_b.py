"""T-2043 - round-2 probes for claude_sessions/workspace.py, memhub.py, search.py,
repos.py and memory.py: wrong-type and malformed records, non-finite and huge numbers,
control characters reaching the TUI, the scan-lock and trust-flag readers, and one
quadratic parser. Round-1 pins live in test_gaps27_cs_workspace_a.py,
test_gaps27_memhub_a.py, test_gaps27_cs_search_repos_a.py,
test_gaps27_cs_memory_a.py and test_workspace_config_trust.py; nothing here repeats them.

Strict xfails (file:line at the worktree tip):
 1. repos.py:69          a NUL in a repo path raises ValueError out of _gitdir
 2. repos.py:254         a 400-digit int stamp in the cache makes every save raise OverflowError
 3. memory.py:210        a scan lock with a non-numeric or huge 'updated' raises in
                         acquire_scan_lock / scan_lock_status
 4. memory.py:907        a NaN or inf call cost makes the lifetime total NaN or inf for good
 5. memory.py:907        a string cost_usd_total in a graph raises TypeError in charge
 6. memory.py:1766       a non-string module summary raises in build_digest_micro
 7. memory.py:1756       a list as an entity's repo raises TypeError in build_digest_micro
 8. memory.py:1798       a module edge with no source raises KeyError in build_digest_micro
 9. memory.py:810        a hand-written "false" auto_memory turns background spend on
10. memory.py:810        a non-dict project entry raises AttributeError in auto_enabled
11. memhub.py:125        a string last_cost_usd raises ValueError while the hub screen draws
12. memhub.py:104        a control sequence in the project name reaches the hub frame raw
13. search.py:59         a C1 control character typed into the query reaches the frame raw
14. workspace.py:274     _CLAIM_RE is quadratic in a run of "digits," (20000 pairs: 4.9 s)

Passing pins: a NUL path resolves to no repo, a huge stamp reads as stale, a non-object
scan lock is reclaimed, a live lock reports its progress, auto_enabled reads real booleans,
and compute_status tolerates wrong-type sub-blocks of a manifest.

Seams: config.load_settings and config.config_dir, memory._pid_alive, memhub._state,
ui.wait_event, render.render_frame, search.build_search_index and workspace._gather_live
are faked; every file lives under tmp_path. No process, no network, no real config.
"""

import json
import math
import os
import time

import pytest

from claude_sessions import config, memhub, memory, render, repos, search, ui, workspace


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    root = tmp_path / 'cfg'
    root.mkdir()
    monkeypatch.setattr(config, 'config_dir', str(root))
    return root


def make_repo(path):
    (path / '.git').mkdir(parents=True)
    (path / '.git' / 'HEAD').write_text('ref: refs/heads/main\n', encoding='utf-8')
    return path


# ── repos ────────────────────────────────────────────────────

def test_owner_of_a_nul_path_with_no_repo_above_is_empty(tmp_path):
    assert repos.owner_of(str(tmp_path / 'nogit' / 'x\x00y')) == ''


@pytest.mark.xfail(strict=True, reason="repos.py:69 _gitdir opens a path that holds a NUL and "
                   "catches only OSError, so ValueError escapes head_branch")
def test_head_branch_of_a_nul_path_is_empty_not_an_error(tmp_path):
    repo = make_repo(tmp_path / 'r')

    assert repos.head_branch(str(repo) + '\x00') == ''


@pytest.mark.xfail(strict=True, reason="repos.py:254 subtracts the cached stamp from "
                   "time.time() with no guard, so a 400-digit int 'at' raises OverflowError "
                   "in every save")
def test_a_hand_edited_huge_stamp_does_not_break_saving(tmp_path, cfg):
    repo = make_repo(tmp_path / 'repo')
    (cfg / 'archeus-repostate.json').write_text(json.dumps({'repos': {
        '/other': {'at': 10 ** 400, 'dirty': 0, 'ahead': 0, 'behind': 0, 'head': ''}}}),
        encoding='utf-8')

    repos.remember({str(repo): {'dirty': 1, 'ahead': 0, 'behind': 0, 'head': 'x'}})


def test_a_huge_stamp_reads_as_stale_without_error(tmp_path, cfg):
    repo = make_repo(tmp_path / 'repo')
    key = os.path.normcase(os.path.abspath(str(repo)))
    (cfg / 'archeus-repostate.json').write_text(json.dumps({'repos': {
        key: {'at': 10 ** 400, 'dirty': 5, 'ahead': 0, 'behind': 0, 'head': 'x', 'idx': 0}}}),
        encoding='utf-8')

    st = repos.state(str(repo), refresh=False)

    assert st['stale'] is True


# ── memory: scan lock, cost, digest, trust flag ─────────────

@pytest.fixture
def proj(tmp_path, monkeypatch):
    p = tmp_path / 'proj'
    (p / memory.MEM_SUBDIR).mkdir(parents=True)
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: True)
    return str(p)


def _write_lock(proj, data):
    path = os.path.join(proj, memory.MEM_SUBDIR, memory.SCAN_LOCK)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(data if isinstance(data, str) else json.dumps(data))


def test_a_scan_lock_that_is_not_an_object_is_reclaimed(proj):
    _write_lock(proj, [1, 2])

    assert memory.acquire_scan_lock(proj) is True


def test_a_live_scan_lock_reports_its_progress(proj):
    _write_lock(proj, {'pid': 1, 'updated': time.time(), 'progress': 'half done'})

    assert memory.scan_lock_status(proj) == 'half done'


@pytest.mark.xfail(strict=True, reason="memory.py:210 subtracts the lock's 'updated' from "
                   "time.time() outside any guard; a string, null or huge int raises out of "
                   "acquire_scan_lock and scan_lock_status")
@pytest.mark.parametrize('updated', ['soon', None, 10 ** 400])
def test_a_scan_lock_with_a_malformed_stamp_is_refused_or_reclaimed_not_raised(proj, updated):
    _write_lock(proj, {'pid': 1, 'updated': updated, 'progress': ''})

    memory.acquire_scan_lock(proj)
    memory.scan_lock_status(proj)


@pytest.mark.xfail(strict=True, reason="memory.py:907 adds the call's cost unchecked, so a NaN "
                   "or inf total_cost_usd from the envelope (llmcall.py:222) poisons the "
                   "lifetime total for good")
@pytest.mark.parametrize('cost', [float('nan'), float('inf')])
def test_a_non_finite_call_cost_does_not_poison_the_lifetime_total(monkeypatch, cost):
    monkeypatch.setattr(memory, 'last_call_cost', cost)
    mem = memory._empty()

    memory.charge(mem)

    assert math.isfinite(mem['cost_usd_total'])


@pytest.mark.xfail(strict=True, reason="memory.py:907 does (mem.get('cost_usd_total') or 0) + c, "
                   "so a string total in a hand-edited graph raises TypeError")
def test_a_string_lifetime_total_does_not_break_charge(monkeypatch):
    monkeypatch.setattr(memory, 'last_call_cost', 0.5)

    memory.charge({'cost_usd_total': '3.5'})


def _graph(**over):
    g = {'schema_version': 3, 'entities': [
        {'id': 'entity:r:m:A', 'name': 'A', 'type': 'concept', 'summary': '', 'repo': 'r',
         'module': 'm', 'valid': True, 'hits': 1, 'rank': 0}],
        'relations': [], 'summaries': {}, 'repo_summaries': {}, 'module_edges': []}
    g.update(over)
    return g


@pytest.mark.xfail(strict=True, reason="memory.py:1766 calls .strip() on a module "
                   "summary from the graph without a type check, so an int raises AttributeError")
def test_a_non_string_summary_does_not_break_the_digest():
    assert isinstance(memory.build_digest_micro(_graph(summaries={'r/m': 5})), str)


@pytest.mark.xfail(strict=True, reason="memory.py:1798 indexes e['source'] for any edge with a "
                   "weight, so an edge without one raises KeyError")
def test_an_edge_without_a_source_does_not_break_the_digest():
    assert isinstance(memory.build_digest_micro(_graph(module_edges=[{'weight': 3}])), str)


@pytest.mark.xfail(strict=True, reason="memory.py:1756 uses the entity's repo as a dict key, so "
                   "a list raises TypeError: unhashable")
def test_a_list_as_an_entity_repo_does_not_break_the_digest():
    graph = _graph()
    graph['entities'][0]['repo'] = ['r']

    assert isinstance(memory.build_digest_micro(graph), str)


@pytest.fixture
def settings(monkeypatch):
    s = {'project_defaults': {}}
    monkeypatch.setattr(config, 'load_settings', lambda: s)
    return s


def test_auto_enabled_reads_real_booleans(settings, tmp_path):
    settings['project_defaults'] = {'enc': {'auto_memory': True}}
    assert memory.auto_enabled(str(tmp_path), 'enc') is True

    settings['project_defaults'] = {'enc': {'auto_memory': False}}
    assert memory.auto_enabled(str(tmp_path), 'enc') is False

    settings['project_defaults'] = {}
    assert memory.auto_enabled(str(tmp_path), 'enc') is False


@pytest.mark.xfail(strict=True, reason="memory.py:810 applies bool() to the stored flag, so a "
                   "hand-written \"false\" schedules background spend; set_auto_memory refuses "
                   "non-bools (memhub.py:298) but this reader does not")
def test_a_string_auto_memory_false_does_not_schedule_spend(settings, tmp_path):
    settings['project_defaults'] = {'enc': {'auto_memory': 'false'}}

    assert memory.auto_enabled(str(tmp_path), 'enc') is False


@pytest.mark.xfail(strict=True, reason="memory.py:810 takes any truthy project entry, so a "
                   "string entry raises AttributeError at proj.get")
def test_a_non_dict_project_entry_is_read_as_no_opinion(settings, tmp_path):
    settings['project_defaults'] = {'enc': 'yes'}

    assert memory.auto_enabled(str(tmp_path), 'enc') is False


# ── memhub hub screen ────────────────────────────────────────

@pytest.fixture
def hub(monkeypatch):
    frames = []
    monkeypatch.setattr(ui, 'wait_event', lambda: ('esc',))
    monkeypatch.setattr(render, 'render_frame', lambda lines: frames.append(list(lines)))
    monkeypatch.setattr(render, 'frame_height', lambda: 40)

    def run(project_name='proj', **over):
        st = {'mem': {}, 'entities': [], 'lessons': [], 'pending': [], 'hook_on': False,
              'rules_on': True, 'auto_on': False, 'settings': {}, 'enc': 'e',
              'est': {'digest_tokens': 0, 'rules': []}}
        st.update(over)
        monkeypatch.setattr(memhub, '_state', lambda p, f: st)
        memhub.hub_screen('/p', None, project_name)
        return frames
    return run


@pytest.mark.xfail(strict=True, reason="memhub.py:125-126 formats last_cost_usd with :.3f, so a "
                   "string from a hand-edited graph raises ValueError while the hub draws")
def test_a_string_last_cost_does_not_break_the_hub_screen(hub):
    hub(mem={'last_cost_usd': 'abc'})


@pytest.mark.xfail(strict=True, reason="memhub.py:104 writes project_name into the header "
                   "without render.clean, so an OSC title sequence in a folder name reaches "
                   "the terminal")
def test_a_control_sequence_in_the_project_name_is_not_drawn_raw(hub):
    frames = hub('Ev\x1b]0;pwned\x07il')

    assert not any('\x1b]' in line for frame in frames for line in frame)


# ── search ───────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="search.py:59 echoes the typed query into the frame "
                   "without render.clean, so a C1 control character (U+009B) reaches the "
                   "terminal")
def test_a_c1_control_typed_into_the_query_is_not_echoed_raw(monkeypatch):
    keys = [('char', '\x9b'), ('esc',), ('esc',)]
    frames = []
    monkeypatch.setattr(ui, 'wait_event', lambda: keys.pop(0))
    monkeypatch.setattr(render, 'render_frame', lambda lines: frames.append(list(lines)))
    monkeypatch.setattr(render, 'frame_height', lambda: 40)
    monkeypatch.setattr(search, 'build_search_index', lambda entries, silent=True: ([], False))

    search.global_search([])

    assert not any('\x9b' in line for frame in frames for line in frame)


# ── workspace ────────────────────────────────────────────────

LIVE = {'repo': {'head_sha': '', 'head_short': '', 'branch': ''}, 'file_hashes': {},
        'claude_md_files': [], 'sessions': {'analyzed_count': 0, 'first_ts': 0,
                                            'last_ts': 0, 'range_days': 0},
        'mcp_live': [], 'mcp_ready': True}


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setattr(workspace, '_gather_live', lambda p, f: LIVE)
    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [])


@pytest.mark.parametrize('key, value', [
    ('repo', 'x'), ('sessions', 'x'), ('file_hashes', []), ('validation', 'x'), ('mcp', 'x'),
])
def test_compute_status_tolerates_a_wrong_type_sub_block(tmp_path, live, key, value):
    m = workspace._empty_manifest()
    m['generated_at'] = '2026-01-01T00:00:00+00:00'
    m['operations'] = {'scaffold': {'last_run': '2026-01-01T00:00:00+00:00',
                                    'sessions_at_gen': 0, 'head_at_gen': ''}}
    m['baseline'] = {'head_at_gen': '', 'readme_hash': '', 'sessions_at_gen': 0,
                     'op': 'scaffold', 'last_run': '2026-01-01T00:00:00+00:00'}
    m[key] = value
    assert workspace.save_manifest(str(tmp_path), m)

    result = workspace.compute_status(str(tmp_path))

    assert isinstance(result[4], bool)


@pytest.mark.xfail(strict=True, reason="workspace.py:274 _CLAIM_RE restarts at every digit that "
                   "follows a comma and scans to the end of the run, so _claims is quadratic: "
                   "20000 pairs take about 5 s, 100000 about 2 min")
def test_claim_parsing_stays_fast_on_a_long_run_of_numbers():
    started = time.perf_counter()

    workspace._claims('1,' * 20000)

    assert time.perf_counter() - started < 1.0
