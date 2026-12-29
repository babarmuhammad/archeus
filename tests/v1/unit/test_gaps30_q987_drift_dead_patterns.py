"""T-3292: T-9084 finding F3 (.collab/QWEN-REVIEW-T-9084-qwen.md, BACKLOG open item 11).

`drift._edges_finding` (archeus/core/world/drift.py:38-43) answers `satisfied` when the
graph holds nothing the constraint's patterns could have matched. Both callers hand it
only the *violating* pairs, so after a refactor, a directory rename, or a payload whose
`edges` stopped naming the constrained trees, `bad` is empty for the same reason an empty
jury is: nobody was ever looked at. `status == 'satisfied'` with `violation_count == 0`
is exactly what the drift machinery records as "checked and clean", so a forbid/layering
guard whose patterns are dead reports clean forever. The honest answer for a guard that
matched no path is `unchecked`, the status this module already owns when it cannot see
(`graph_truncated`, `prose`).

Probes 1-4 are RED under the strict-xfail markers of the card (they document the defect:
before the fix they xfail, and once the fix lands they XPASS, which strict mode reports as
a failure to be promoted or dropped at review). Probes 5-7 are GREEN controls: a live guard
stays quiet, a live violated guard keeps its reason, the dead-pattern arm is decided BEFORE
the truncation arm (an incomplete graph is no excuse the reviewer would prefer over "this
pattern matched nothing" -- pinned so the next reader sees it was weighed), the untouched
`graph_truncated` and `import(s) break it` reasons keep their exact strings, and a real
`module_exists` probe with `files=[]` keeps answering `violated` (:77-82 untouched).

The helpers are a copy of the sibling tests/v1/unit/test_gaps_core_world_drift.py:29-36
(the sibling is never imported); payloads are plain dicts -- no database, filesystem,
subprocess, thread, socket or sleep. `fnmatchcase` (drift.py:17) stays the contract, so
every assertion here holds identically on Linux and Windows; the other half of F3 (the
OS's case folding) is Windows-observable and stays with the Windows runner.
"""

import pytest

from archeus.core.world import drift


def _c(kind, spec, i=1, v=1, statement='do not look both ways'):
    return {'id': 'kno_%026d' % i, 'version': v, 'statement': statement,
            'constraint': None if kind is None else {'kind': kind, 'spec': spec}}


def _payload(files=(), edges=(), dependencies=(), truncated=False):
    return {'files': list(files), 'edges': [list(e) for e in edges],
            'dependencies': [dict(d) for d in dependencies],
            'truncated': truncated}


# the base graph of the card: one edge out of ui/, one out of db/, nothing under api/
BASE_EDGES = [['ui/a.py', 'api/b.py'], ['db/x.py', 'core/y.py']]


# ── RED: a guard whose patterns match no path is not a guard that passed ─────

@pytest.mark.xfail(strict=True, reason='T-9084 F3: drift.py:38-43 returns satisfied when no'
                                       ' edge matched the to-pattern either - a dead guard'
                                       ' pattern reports checked-and-clean instead of unchecked')
def test_a_dead_to_pattern_reports_unchecked_and_names_the_pattern():
    # some edge starts in ui/, but no edge ENDS anywhere under db/: the forbidden pair
    # can never be seen, so "satisfied" is a claim the graph does not support
    (f,) = drift.evaluate(_payload(edges=BASE_EDGES),
                          [_c('forbid_dependency', {'from': 'ui/**', 'to': 'db/**'})])
    assert f['status'] == 'unchecked', f
    assert 'db/**' in f['reason'], f                    # the reason names the dead pattern
    assert f['violations'] == [] and f['violation_count'] == 0
    assert drift.violated([f]) is False                 # unchecked is not drift


@pytest.mark.xfail(strict=True, reason='T-9084 F3: drift.py:38-43 returns satisfied when no'
                                       ' edge matched the from-pattern either - a dead guard'
                                       ' pattern reports checked-and-clean instead of unchecked')
def test_a_dead_from_pattern_reports_unchecked_and_names_the_pattern():
    # the from-pattern matches no path at all: the guard was never wired to this graph
    (f,) = drift.evaluate(_payload(edges=BASE_EDGES),
                          [_c('forbid_dependency', {'from': 'nope/**', 'to': 'core/**'})])
    assert f['status'] == 'unchecked', f
    assert 'nope/**' in f['reason'], f
    assert f['violations'] == [] and f['violation_count'] == 0
    assert drift.violated([f]) is False


@pytest.mark.xfail(strict=True, reason='T-9084 F3: drift.py:38-43 returns satisfied for a'
                                       ' require_layering whose layers name no path - the'
                                       ' layering guard can silently pass forever')
def test_a_layering_guard_over_an_unrelated_graph_reports_unchecked():
    # the exact scenario of the review: the trees the layers name were renamed, the
    # graph names only tools/ and core/, and the constraint prints `satisfied`
    (f,) = drift.evaluate(_payload(edges=[['tools/gen.py', 'core/engine.py'],
                                          ['core/engine.py', 'tools/util.py']]),
                          [_c('require_layering', {'layers': ['ui/**', 'api/**']})])
    assert f['status'] == 'unchecked', f
    assert 'ui/**' in f['reason'], f                     # names a pattern it never matched
    assert f['violations'] == [] and f['violation_count'] == 0
    assert drift.violated([f]) is False


@pytest.mark.xfail(strict=True, reason='T-9084 F3: drift.py:38-43 returns satisfied for both'
                                       ' edge kinds on an empty graph - nothing was checked,'
                                       ' which is not the same as clean')
def test_an_empty_repository_is_nothing_checked_and_never_clean():
    (fb, ly) = drift.evaluate(_payload(edges=[]), [
        _c('forbid_dependency', {'from': 'ui/**', 'to': 'core/**'}, 1),
        _c('require_layering', {'layers': ['ui/**', 'core/**']}, 2)])
    for f in (fb, ly):
        assert f['status'] == 'unchecked', f             # an empty graph is not clean
        assert f['status'] != 'satisfied', f
        assert f['violations'] == [] and f['violation_count'] == 0
    assert drift.violated([fb, ly]) is False


# ── GREEN: what must not move ───────────────────────────────────────────────

def test_a_live_guard_still_answers_satisfied_and_stays_quiet():
    # ui/a.py is in the from-pattern, core/y.py is in the to-pattern, and no edge pairs
    # them violatingly: patterns alive, so the dead-pattern arm must NOT fire
    # (the mutation guard against a `matched` computed too strict)
    (f,) = drift.evaluate(_payload(edges=BASE_EDGES),
                          [_c('forbid_dependency', {'from': 'ui/**', 'to': 'core/**'})])
    assert (f['status'], f['reason'], f['violations'], f['violation_count']) == (
        'satisfied', None, [], 0)
    # the sibling's mixed case (:186-194): layers with some edges inside them and one
    # edge nowhere -- alive, therefore satisfied, and this card must not touch it
    (g,) = drift.evaluate(_payload(edges=[['ui/a.py', 'api/b.py'],
                                           ['api/b.py', 'api/c.py'],
                                           ['scripts/x.py', 'core/y.py']]),
                          [_c('require_layering', {'layers': ['ui/**', 'api/**', 'core/**']})])
    assert (g['status'], g['reason'], g['violations'], g['violation_count']) == (
        'satisfied', None, [], 0)


def test_a_live_violated_guard_is_untouched_by_the_dead_pattern_arm():
    (f,) = drift.evaluate(_payload(edges=BASE_EDGES + [['ui/a.py', 'core/y.py']]),
                          [_c('forbid_dependency', {'from': 'ui/**', 'to': 'core/**'})])
    assert f['status'] == 'violated'
    assert f['reason'] == '1 import(s) break it'          # the pinned wording, unchanged
    assert f['violations'] == [['ui/a.py', 'core/y.py']]
    assert f['violation_count'] == 1
    assert drift.violated([f]) is True


@pytest.mark.xfail(strict=True, reason='OWNER: comment at this test calls dead-pattern-before-truncation a pinned review choice; the T-9084 F3 fix reverses it, owner to decide')
def test_dead_patterns_outrank_truncation_and_module_exists_stays_violated():
    # pinned choice, weighed at review: a dead pattern is reported as a dead pattern even
    # when the graph was cut short -- the incomplete graph is no better excuse here
    (f,) = drift.evaluate(_payload(edges=BASE_EDGES, truncated=True),
                          [_c('forbid_dependency', {'from': 'nope/**', 'to': 'db/**'})])
    assert f['status'] == 'unchecked', f
    assert 'pattern matched no path' in f['reason'], f
    assert 'nope/**' in f['reason'] and 'db/**' in f['reason'], f
    # a truncated graph with ALIVE patterns keeps the untouched arm and its exact reason
    # (ui/a.py is in the from-pattern, core/y.py in the to-pattern, and no edge pairs them)
    (g,) = drift.evaluate(_payload(edges=BASE_EDGES, truncated=True),
                          [_c('forbid_dependency', {'from': 'ui/**', 'to': 'core/**'})])
    assert (g['status'], g['reason']) == ('unchecked', 'graph_truncated'), g
    # module_exists (:77-82) is not touched: an empty world stays a violation, not a pass
    (m,) = drift.evaluate(_payload(files=[], truncated=False),
                          [_c('module_exists', {'path': 'app/db/*.py'})])
    assert (m['status'], m['reason']) == ('violated', 'no file matches app/db/*.py'), m
