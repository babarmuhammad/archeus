"""T-1815: gap probes for claude_sessions/conventions.py at worktree branch pv20-fxr6.

Probes, in order: graph file reading (BOM, CRLF, empty entities, a directory in
place of a file), wrong-typed entity fields, clustering on case and spacing, a
non-Latin rule, stable ordering on equal scores, pinning (rejected lessons,
other kinds, write target), the token budget in build_block, bullet structure
for multi-line summaries, sync over an undecodable or BOM or CRLF global file,
idempotence, and the project scan (gui failure, two accounts, working-copy-only
projects, failed path lookup, stray entries in the projects root).

Already pinned elsewhere, not repeated: _load_graph non-object and missing files
and the None confidence fold (tests/test_gaps9_conventions_a.py,
tests/test_gaps21_conventions_a.py), promotion gates and score
(tests/test_gaps9_conventions_a.py), the MAX_CONVENTIONS cap and CLUSTER_OVERLAP
edge (tests/test_gaps21_conventions_a.py), block replacement and reversed markers
(tests/test_gaps6_claude_sessions_conventions.py), pin touch counts and save
failure (tests/test_conventions.py, tests/test_gaps6_claude_sessions_conventions.py).

Strict xfails (each checked by reading the source path end to end and by checking
that no test pins the current behaviour on purpose):
  - graph.json with a UTF-8 BOM is skipped          conventions.py:98
  - non-string summary aborts the candidate scan    conventions.py:120
  - string confidence aborts a cluster fold         conventions.py:129
  - identical non-Latin rule never clusters         conventions.py:36 (_same_rule), memory.py:1852 (_tokens)
  - pin_convention pins a rejected lesson           conventions.py:195
  - multi-line summary breaks the bullet block      conventions.py:211
  - undecodable global CLAUDE.md is rewritten       conventions.py:230

Seams: conventions._iter_project_graphs and _actual are replaced where a probe
needs a fixed scan; config.all_config_dirs, config.load_settings, gui.list_projects
and memory.save_memory are faked; every file is written under tmp_path. Nothing
reads the real home or ~/.claude.
"""

import json
import os

import pytest

from claude_sessions import config, conventions

RULE = 'always run the linter before committing anything'
OTHER = 'prefer ripgrep over grep for searching code'
NON_LATIN = 'всегда запускать линтер перед коммитом'


@pytest.fixture(autouse=True)
def thresholds(monkeypatch):
    monkeypatch.setattr(conventions, 'MIN_PROJECTS', 2)
    monkeypatch.setattr(conventions, 'MIN_PROJECTS_UNREVIEWED', 3)


def _lesson(summary, status='approved', kind='preference', conf=0.9):
    d = {'type': 'lesson', 'kind': kind, 'summary': summary, 'confidence': conf}
    if status is not None:
        d['status'] = status
    return d


def _graphs(monkeypatch, per_project):
    graphs = [(k, {'entities': ents}, '/w/' + k, '/f/' + k)
              for k, ents in per_project]
    monkeypatch.setattr(conventions, '_iter_project_graphs', lambda: list(graphs))


def _by_text(rows):
    return {r['text']: r for r in rows}


def _raise(*_a, **_k):
    raise OSError('boom')


def _write_graph(folder, entities):
    p = os.path.join(folder, '.archeus', 'memory', 'graph.json')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as fh:
        json.dump({'entities': entities}, fh)
    return p


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/conventions.py:98 reads graph.json '
                          'as utf-8, so a BOM makes _load_graph return None; '
                          'jsonstore.py:39 reads the same file as utf-8-sig')
def test_graph_with_a_utf8_bom_is_read_like_the_memory_loader(tmp_path):
    """Leans on conventions.py:98 (`open(p, encoding='utf-8')`) against
    jsonstore.py:39 (`encoding='utf-8-sig'`), which load_memory uses for the same
    file. A PowerShell 5.1 `Set-Content -Encoding utf8` rewrite adds the BOM."""
    p = tmp_path / 'graph.json'
    body = json.dumps({'entities': [_lesson(RULE)]}).encode('utf-8')
    p.write_bytes(b'\xef\xbb\xbf' + body)
    assert conventions._load_graph(str(p)) is not None


def test_crlf_graph_loads(tmp_path):
    """conventions.py:98-101: CRLF is ordinary JSON whitespace and loads."""
    p = tmp_path / 'graph.json'
    text = json.dumps({'entities': [_lesson(RULE)]}, indent=2)
    p.write_bytes(text.replace('\n', '\r\n').encode('utf-8'))
    got = conventions._load_graph(str(p))
    assert got and got['entities'][0]['summary'] == RULE


def test_entities_present_but_empty_is_not_a_graph(tmp_path):
    """conventions.py:100: `d.get('entities')` is falsy for [], so the file is None
    and never reaches the candidate scan."""
    p = tmp_path / 'graph.json'
    p.write_text('{"entities": []}', encoding='utf-8')
    assert conventions._load_graph(str(p)) is None


def test_a_directory_where_the_graph_file_should_be_is_none(tmp_path):
    """conventions.py:97-102: open() on a directory raises, and the bare except
    turns it into None rather than aborting the scan."""
    d = tmp_path / 'graph.json'
    d.mkdir()
    assert conventions._load_graph(str(d)) is None


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/conventions.py:120 .strip() on a '
                          'non-string summary aborts the whole candidate scan')
def test_non_string_summary_does_not_abort_the_scan(monkeypatch):
    """conventions.py:120 calls `.strip()` on whatever the entity holds. A numeric
    summary in one project raises AttributeError and takes every other candidate
    down with it. The fail-soft stance in _load_graph (conventions.py:96-102)
    says a bad record should only lose itself."""
    bad = {'type': 'lesson', 'kind': 'preference', 'status': 'approved',
           'summary': 42, 'confidence': 0.9}
    _graphs(monkeypatch, [('p1', [bad, _lesson(RULE)]), ('p2', [_lesson(RULE)])])
    rows = conventions._candidates()
    assert any(r['text'] == RULE and r['projects'] == 2 for r in rows)


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/conventions.py:129 max() of a float '
                          'and a str confidence raises TypeError and aborts the scan')
def test_string_confidence_in_a_cluster_does_not_abort(monkeypatch):
    """conventions.py:129 folds `max(hit[5], e.get('confidence') or 0)`. A string
    confidence on a second cluster member raises TypeError. The None case is
    already fixed (tests/test_gaps21_conventions_a.py), so a string is the same
    hole one type over."""
    _graphs(monkeypatch, [('p1', [_lesson(RULE, conf=0.9)]),
                          ('p2', [_lesson(RULE, conf='high')])])
    assert _by_text(conventions._candidates())[RULE]['projects'] == 2


def test_case_and_spacing_do_not_split_a_rule(monkeypatch):
    """conventions.py:120 and 124-129: _tokens lowercases and splits on
    non-alphanumerics, so the same rule written with other casing and padding is
    one cluster seen in two projects."""
    _graphs(monkeypatch, [
        ('p1', [_lesson('  Always RUN the linter before committing  ')]),
        ('p2', [_lesson('always run the linter before committing')]),
    ])
    rows = conventions._candidates()
    assert len(rows) == 1 and rows[0]['projects'] == 2


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/conventions.py:36 and memory.py:1852 '
                          'identical non-Latin summaries tokenize to the empty set and '
                          'never cluster, so they never reach MIN_PROJECTS')
def test_identical_non_latin_rule_still_clusters(monkeypatch):
    """Two byte-identical summaries in two projects must promote. _tokens keeps
    only [a-z0-9] (memory.py:1852), so this summary tokenizes to the empty set,
    and _same_rule returns False even for identical text (conventions.py:36).
    The result is each copy counted as a separate one-project rule, and the rule
    never reaches MIN_PROJECTS."""
    _graphs(monkeypatch, [('p1', [_lesson(NON_LATIN)]),
                          ('p2', [_lesson(NON_LATIN)])])
    assert any(r['text'] == NON_LATIN for r in conventions.collect_conventions())


def test_equal_scores_keep_first_seen_order(monkeypatch):
    """conventions.py:144: `sort(key=-score)` is stable, so ties come out in the
    order the scan first saw them."""
    _graphs(monkeypatch, [('p1', [_lesson(RULE), _lesson(OTHER)]),
                          ('p2', [_lesson(RULE), _lesson(OTHER)])])
    assert [r['text'] for r in conventions._candidates()] == [RULE, OTHER]


def test_empty_token_sets_never_cluster(monkeypatch):
    """conventions.py:36: the `or 1` guard keeps 0/0 from dividing. Two different
    punctuation-only summaries stay two rules."""
    assert conventions._same_rule(set(), set()) is False
    _graphs(monkeypatch, [('p1', [_lesson('!!!')]), ('p2', [_lesson('???')])])
    assert len(conventions._candidates()) == 2


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/conventions.py:195 pin_convention '
                          'pins a rejected lesson that clusters with the text')
def test_pin_leaves_rejected_lessons_alone(monkeypatch):
    """conventions.py:195 pins any lesson that clusters, with no status filter.
    _candidates (conventions.py:117-119) only counts approved, pinned and pending,
    and the comment at conventions.py:28-29 says pinning pins exactly what the
    clustering counted. A lesson the user rejected therefore gets promoted into
    the global CLAUDE.md."""
    rejected = _lesson(RULE, status='rejected')
    pending = _lesson(RULE, status='pending')
    _graphs(monkeypatch, [('p1', [rejected]), ('p2', [pending])])
    monkeypatch.setattr('claude_sessions.memory.save_memory', lambda *a: True)
    conventions.pin_convention(RULE)
    assert rejected['status'] == 'rejected'


def test_pin_does_not_touch_error_fix_lessons(monkeypatch):
    """conventions.py:192-193: a kind outside _KINDS is skipped, so an error_fix
    lesson with the same wording is left alone and not counted."""
    fix = _lesson(RULE, kind='error_fix')
    pref = _lesson(RULE, status='pending')
    _graphs(monkeypatch, [('p1', [fix]), ('p2', [pref])])
    monkeypatch.setattr('claude_sessions.memory.save_memory', lambda *a: True)
    assert conventions.pin_convention(RULE) == 1
    assert fix['status'] == 'approved' and pref['status'] == 'pinned'


def test_pin_writes_only_to_the_path_the_scan_yielded(monkeypatch, tmp_path):
    """conventions.py:189-200: the write target is the (ppath, folder) pair the
    scan yielded, never a field inside the graph. An entity carrying its own
    'path' must not redirect the write."""
    one = str(tmp_path / 'one')
    evil = str(tmp_path / 'evil')
    g = {'entities': [_lesson(RULE, status='pending'), {'path': evil}]}
    monkeypatch.setattr(conventions, '_iter_project_graphs',
                        lambda: [('k1', g, one, 'f1')])
    calls = []
    monkeypatch.setattr('claude_sessions.memory.save_memory',
                        lambda p, f, gr: calls.append((p, f, gr)) or True)
    assert conventions.pin_convention(RULE) == 1
    assert calls == [(one, 'f1', g)]


def test_build_block_stops_at_the_first_rule_over_budget(monkeypatch):
    """conventions.py:212-213: the loop `break`s at the first overflow, so a short
    rule ranked after a long one is dropped too. It does not skip ahead."""
    monkeypatch.setattr(conventions, 'collect_conventions', lambda: [
        {'text': 'short rule'},
        {'text': 'word ' * 300},
        {'text': 'tiny one'},
    ])
    body = conventions.build_block()
    assert 'short rule' in body
    assert 'tiny one' not in body


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/conventions.py:211 an embedded newline '
                          'in a summary writes a raw line into the global CLAUDE.md block')
def test_multi_line_summary_breaks_the_bullet_block(monkeypatch):
    """conventions.py:211 writes `- {text}` with no line handling, and
    conventions.py:120 only strips the ends of the summary. An embedded newline
    therefore puts a raw line into the CLAUDE.md block, here a markdown heading.
    Every line under the heading should be a bullet."""
    text = 'keep the changelog short\n## Injected heading'
    _graphs(monkeypatch, [('p1', [_lesson(text)]), ('p2', [_lesson(text)])])
    lines = conventions.build_block().splitlines()[1:]
    assert lines and all(line.startswith('- ') for line in lines)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/conventions.py:230 open(errors="ignore") '
                          'never fails, so an undecodable global CLAUDE.md is rewritten '
                          'with its bytes dropped')
def test_sync_over_an_undecodable_global_file_does_not_rewrite_it(
        tmp_path, monkeypatch):
    """conventions.py:230-232 says an unreadable global file is 'not ours to
    replace'. But open(..., errors='ignore') never raises, so a stray Latin-1
    byte is silently dropped and the file is rewritten without it. Either the
    sync refuses, or the original bytes survive."""
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    (cfg / 'CLAUDE.md').write_bytes(b'caf\xe9 rules\n')
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    _graphs(monkeypatch, [('p1', [_lesson(RULE)]), ('p2', [_lesson(RULE)])])
    ok = conventions.sync_to_global(str(cfg))
    raw = (cfg / 'CLAUDE.md').read_bytes()
    assert ok is False or b'\xe9' in raw


def test_sync_is_idempotent(tmp_path, monkeypatch):
    """conventions.py:253-254: a second sync with the same content returns True
    and leaves the bytes alone."""
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    _graphs(monkeypatch, [('p1', [_lesson(RULE)]), ('p2', [_lesson(RULE)])])
    assert conventions.sync_to_global(str(cfg)) is True
    first = (cfg / 'CLAUDE.md').read_bytes()
    assert conventions.sync_to_global(str(cfg)) is True
    assert (cfg / 'CLAUDE.md').read_bytes() == first


def test_sync_appends_below_a_bom_without_losing_it(tmp_path, monkeypatch):
    """conventions.py:230 and 249-250: the global file is read as utf-8 and written
    back as utf-8 (config.py:808), so the BOM survives an append."""
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    (cfg / 'CLAUDE.md').write_bytes(b'\xef\xbb\xbfintro line\n')
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    _graphs(monkeypatch, [('p1', [_lesson(RULE)]), ('p2', [_lesson(RULE)])])
    assert conventions.sync_to_global(str(cfg)) is True
    raw = (cfg / 'CLAUDE.md').read_bytes()
    assert raw.startswith(b'\xef\xbb\xbf') and b'intro line' in raw
    assert RULE.encode('utf-8') in raw


def test_stripping_a_block_keeps_the_prose_above_it(tmp_path, monkeypatch):
    """conventions.py:239-241: with no qualifying rule the block is cut out and the
    prose above it is kept. The read at conventions.py:230 is in text mode, so CRLF
    comes back as LF on rewrite; this probe pins the prose, not the line endings."""
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    marker_start = config._CONV_START
    marker_end = config._CONV_END
    content = ('keep me\r\n' + marker_start + '\nold body\n' + marker_end + '\r\n')
    (cfg / 'CLAUDE.md').write_bytes(content.encode('utf-8'))
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    _graphs(monkeypatch, [])
    assert conventions.sync_to_global(str(cfg)) is True
    raw = (cfg / 'CLAUDE.md').read_bytes()
    assert raw.replace(b'\r\n', b'\n').startswith(b'keep me\n')
    assert marker_start.encode('utf-8') not in raw


def test_a_failing_gui_lookup_still_scans_the_mirror(tmp_path, monkeypatch):
    """conventions.py:57-63: a raise from gui.list_projects is swallowed, and the
    mirror copy under the projects root (64-76) is still read. The path comes from
    the lookup fallback, _actual (conventions.py:87-93)."""
    from claude_sessions import gui
    cfg = tmp_path / 'cfg'
    folder = str(cfg / 'projects' / 'E1')
    _write_graph(folder, [_lesson(RULE)])
    resolved = str(tmp_path / 'resolved')
    monkeypatch.setattr(gui, 'list_projects', _raise)
    monkeypatch.setattr(config, 'all_config_dirs',
                        lambda: [('default', str(cfg))])
    monkeypatch.setattr(conventions, '_actual', lambda enc, fo: resolved)
    got = list(conventions._iter_project_graphs())
    assert [(k, p, f) for k, _g, p, f in got] == [('E1', resolved, folder)]


def test_the_same_project_in_two_accounts_is_yielded_once(tmp_path, monkeypatch):
    """conventions.py:71-76: dedupe by encoded name, first account wins, so one
    project cannot count twice toward MIN_PROJECTS."""
    from claude_sessions import gui
    cfg_a = tmp_path / 'a'
    cfg_b = tmp_path / 'b'
    fa = str(cfg_a / 'projects' / 'E1')
    fb = str(cfg_b / 'projects' / 'E1')
    _write_graph(fa, [_lesson('from account a')])
    _write_graph(fb, [_lesson('from account b')])
    monkeypatch.setattr(gui, 'list_projects', lambda: [])
    monkeypatch.setattr(config, 'all_config_dirs',
                        lambda: [('a', str(cfg_a)), ('b', str(cfg_b))])
    monkeypatch.setattr(conventions, '_actual', lambda enc, fo: '')
    got = list(conventions._iter_project_graphs())
    assert len(got) == 1
    assert got[0][1]['entities'][0]['summary'] == 'from account a'
    assert got[0][3] == fa


def test_working_copy_only_projects_come_back_with_no_folder(tmp_path, monkeypatch):
    """conventions.py:77-84: a project known only from the GUI list, whose graph
    exists just in its working directory, is yielded with an empty folder. A row
    with no path, or with no encoded name, is skipped."""
    from claude_sessions import gui
    ws1 = str(tmp_path / 'ws1')
    _write_graph(ws1, [_lesson(RULE)])
    ws2 = str(tmp_path / 'ws2')
    monkeypatch.setattr(gui, 'list_projects', lambda: [
        {'encoded': 'E1', 'path': ws1},
        {'encoded': 'E2', 'path': ''},
        {'path': ws2},
    ])
    monkeypatch.setattr(config, 'all_config_dirs', lambda: [])
    got = list(conventions._iter_project_graphs())
    assert [(k, p, f) for k, _g, p, f in got] == [('E1', ws1, '')]


def test_failed_path_lookup_gives_an_empty_path(tmp_path, monkeypatch):
    """conventions.py:87-93 (_actual): a failing find_actual_path becomes '' and
    never escapes the scan."""
    from claude_sessions import paths
    monkeypatch.setattr(paths, 'find_actual_path', _raise)
    assert conventions._actual('E1', str(tmp_path)) == ''


def test_stray_entries_in_the_projects_root_are_skipped(tmp_path, monkeypatch):
    """conventions.py:64-76: a plain file inside the projects root, and an account
    with no projects root at all, are both passed over without raising."""
    from claude_sessions import gui
    cfg = tmp_path / 'cfg'
    (cfg / 'projects').mkdir(parents=True)
    (cfg / 'projects' / 'notes.txt').write_text('x', encoding='utf-8')
    _write_graph(str(cfg / 'projects' / 'E1'), [_lesson(RULE)])
    missing = tmp_path / 'missing'
    monkeypatch.setattr(gui, 'list_projects', lambda: [])
    monkeypatch.setattr(config, 'all_config_dirs',
                        lambda: [('default', str(cfg)), ('gone', str(missing))])
    monkeypatch.setattr(conventions, '_actual', lambda enc, fo: '/unused')
    got = list(conventions._iter_project_graphs())
    assert [k for k, *_ in got] == ['E1']

