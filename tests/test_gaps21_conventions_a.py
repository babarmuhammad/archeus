"""T-1673: gap probes for claude_sessions/conventions.py at worktree tip pv20-fxe3.

Probes, in order: the MAX_CONVENTIONS cap, the exact CLUSTER_OVERLAP boundary,
near_misses wording and limit, blank input to pin_convention, a blank global
CLAUDE.md file, and one strict xfail (a first rule over the token budget).

Already pinned, not repeated: _load_graph non-object files (test_gaps9_conventions_a.py
test_an_unreadable_or_entityless_graph_file_is_none), candidate filters and
promotion gates (test_gaps9_conventions_a.py), block replacement and reversed
markers (test_gaps6_claude_sessions_conventions.py), MAX_TOKENS exact bound
(test_gaps6_claude_sessions_conventions.py:175), pin touches and save failure
(test_conventions.py:101, test_gaps6_claude_sessions_conventions.py:192).

Seams: conventions._iter_project_graphs yields synthetic graphs; sync writes a
real file under tmp_path; config.load_settings is faked.
"""

import pytest

from claude_sessions import config, conventions

RULE = 'always run the linter before committing anything'


def _lesson(summary, status='approved', kind='preference', conf=0.9):
    return {'type': 'lesson', 'kind': kind, 'summary': summary,
            'confidence': conf, 'status': status}


def _graphs(monkeypatch, per_project):
    graphs = [(k, {'entities': ents}, '/w/' + k, '/f/' + k) for k, ents in per_project]
    monkeypatch.setattr(conventions, '_iter_project_graphs', lambda: list(graphs))


def test_collect_stops_at_max_conventions_even_when_more_qualify(monkeypatch):
    rules = [f'rule{i} alpha{i} beta{i} gamma{i}'
             for i in range(conventions.MAX_CONVENTIONS + 1)]
    _graphs(monkeypatch, [('p1', [_lesson(r) for r in rules]),
                          ('p2', [_lesson(r) for r in rules])])
    assert len(conventions._candidates()) == conventions.MAX_CONVENTIONS + 1
    got = conventions.collect_conventions()
    assert len(got) == conventions.MAX_CONVENTIONS
    assert len({g['text'] for g in got}) == conventions.MAX_CONVENTIONS


def test_overlap_exactly_at_threshold_does_not_cluster(monkeypatch):
    # Jaccard 3/5 = 0.6 is not above CLUSTER_OVERLAP, so the two rules stay apart
    _graphs(monkeypatch, [('p1', [_lesson('alpha beta gamma delta')]),
                          ('p2', [_lesson('alpha beta gamma epsilon')])])
    assert len(conventions._candidates()) == 2
    # Jaccard 4/6 is above it, so these are one rule seen in two projects
    _graphs(monkeypatch, [('p1', [_lesson('alpha beta gamma delta')]),
                          ('p2', [_lesson('alpha beta gamma delta zeta')])])
    merged = conventions._candidates()
    assert len(merged) == 1 and merged[0]['projects'] == 2


def test_near_misses_name_the_project_count_and_respect_the_limit(monkeypatch):
    per_project = [(f'p{i}', [_lesson(f'solo{i} tok{i} word{i} more{i}', status='pending')])
                   for i in range(10)]
    shared = 'shared one two three'
    per_project += [('q1', [_lesson(shared, status='pending')]),
                    ('q2', [_lesson(shared, status='pending')])]
    _graphs(monkeypatch, per_project)
    near = conventions.near_misses()
    assert len(near) == 8
    assert len(conventions.near_misses(limit=3)) == 3
    assert near[0]['why'] == ('seen in 2 projects — needs 1 more, '
                              'or pin it to promote it now')
    assert near[1]['why'] == ('seen in 1 project — needs 2 more, '
                              'or pin it to promote it now')


def test_pinning_blank_text_touches_no_graph(monkeypatch):
    def boom():
        raise AssertionError('a blank pin walked the project graphs')
    monkeypatch.setattr(conventions, '_iter_project_graphs', boom)
    assert conventions.pin_convention('') == 0
    assert conventions.pin_convention('  \n\t ') == 0
    assert conventions.pin_convention(None) == 0


def test_sync_over_a_blank_global_file_writes_the_block_without_a_leading_gap(
        tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    (cfg / 'CLAUDE.md').write_text('  \n\n', encoding='utf-8')
    monkeypatch.setattr(config, 'load_settings', lambda: {'conventions_to_global': True})
    _graphs(monkeypatch, [('p1', [_lesson(RULE)]), ('p2', [_lesson(RULE)])])
    assert conventions.sync_to_global(str(cfg)) is True
    text = (cfg / 'CLAUDE.md').read_text(encoding='utf-8')
    assert text.startswith(config._CONV_START + '\n')
    assert text.rstrip('\n').endswith(config._CONV_END)
    assert RULE in text


@pytest.mark.xfail(strict=True, reason=(
    "defect: claude_sessions/conventions.py:209-214 build_block keeps only the heading "
    "when the first rule alone exceeds MAX_TOKENS, and sync_to_global (:237-246) then "
    "writes that empty block"))
def test_a_first_rule_over_the_budget_does_not_leave_an_empty_heading(monkeypatch):
    long_rule = 'word ' * 300
    monkeypatch.setattr(conventions, 'collect_conventions', lambda: [
        {'text': long_rule, 'score': 1, 'projects': 2, 'pinned': False}])
    body = conventions.build_block()
    assert body == '' or len(body.splitlines()) > 1
