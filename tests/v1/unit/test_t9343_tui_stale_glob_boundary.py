"""T-3259: the invalidation-rule compiler lets a trailing `**` match a sibling
path that merely starts with the rule's prefix.

sync.py:170-176 compiles a trailing `**` to the unbounded `.*` with no
separator in it, so the compiled rule swallows the path boundary: against the
real table (_tables.py:463-484 — the rules used below are `RULES['mission']`
and `RULES['execution']`) a single `mission` frame marks stale every read
whose path begins with `/v1/missions`, `/v1/status`, `/v1/search` or
`/v1/world/graph`, including paths no rule ever named. The SPA's twin at
clients/app/src/data/invalidation.ts:14-27 is the same code with the same
hole. Both sides of tests/v1/tui/test_parity.py agree on this over-match,
which is why no existing pin sees it.

The contract is the docstrings on both sides: a frame "says which reads to
repeat" and "a subject kind with no rule makes nothing stale"
(sync.py:181-184); "a view can be late, never wrong" plus the grammar "a
trailing `**` [is] any rest (query included)" — any rest *of the path*, i.e.
from the next separator on, not any rest of a prefix.

Probes: 1 and 2 are the RED pair (strict xfail; they pass only once both
compilers anchor `**` to a separator). 3, 4 and 5 are GREEN today and pin
the boundary a fix must not widen or narrow: `**` may still match nothing
and everything below a separator (3), an unruled kind still stales nothing
(4), and `*` still never crosses a separator (5).

Rig copied from tests/v1/unit/test_gaps_cli_tui_sync.py:1-40 (the module's
own frame() helper pattern, re-declared here, not imported). Pure functions
over dicts: no database, no process, no network, no timer, no TUI app object.
"""

import pytest

from archeus.cli.tui import sync as S


def frame(kind, sid=None):
    subject = {'kind': kind} if sid is None else {'kind': kind, 'id': sid}
    return {'event': 'x.y', 'data': {'subject': subject}}


# The sibling-prefix paths probe 1 expects to be False (True today).
SIBLING_PATHS = ['/v1/missions-summary', '/v1/missionsummary',
                 '/v1/statusbar', '/v1/searchlight?q=1']

# The paths probe 3 expects to stay True (bare `**` target, descendants,
# and query-string forms), for the mission frame and the execution frame.
KEPT_STALE_PATHS = ['/v1/missions', '/v1/missions/msn_1',
                    '/v1/missions/msn_1/plan?x=1',
                    '/v1/missions/msn_1/timeline?after=3',
                    '/v1/world/graph', '/v1/world/graph/branches',
                    '/v1/status', '/v1/status?wait=1', '/v1/digest',
                    '/v1/executions/ex_1', '/v1/executions/ex_1/logs']


# ── probes 1-2: the RED pair (xfail until the one-line-per-side fix lands) ──

@pytest.mark.xfail(strict=True, reason="sync.py:172-173: '**' compiles to '.*' "
                   "with no separator, so a mission frame stales sibling paths "
                   "like '/v1/missions-summary'; the twin defect is "
                   "clients/app/src/data/invalidation.ts:18-21")
def test_a_double_star_rule_stops_at_a_path_boundary():
    """RED (probe 1). '/v1/missions**' is the rule for mission reads and their
    descendants, not for every path whose characters start with the literal
    '/v1/missions': '/v1/missions-summary' is a sibling collection, not a
    mission read. Today each of these is True — the `.*` tail swallows the
    '-' / 'u' / 'b' / 'l' boundary character — and every True is a re-read of
    an endpoint the table was written to keep out of the invalidation loop."""
    stale = S.stale_by(frame('mission', 'msn_1'))
    assert stale('/v1/missions-summary') is False
    assert stale('/v1/missionsummary') is False
    assert stale('/v1/statusbar') is False
    assert stale('/v1/searchlight?q=1') is False


@pytest.mark.xfail(strict=True, reason="sync.py:172-173: after '{id}' the same "
                   "'.*' tail lets 'ex_1' match ids like 'ex_1X' or 'ex_1x'; "
                   "the twin defect is clients/app/src/data/invalidation.ts:18-21")
def test_a_double_star_after_an_id_also_stops_at_a_boundary():
    """RED (probe 2). RULES['execution'] carries '/v1/executions/{id}**', so
    today re.escape('ex_1') + '.*' matches paths belonging to a *different*
    execution whose id merely starts with this one. This probe is the one that
    also constrains `{id}`: a fix that only anchors the case where the base
    ends with a separator dies here, because the base here ends in the id."""
    stale = S.stale_by(frame('execution', 'ex_1'))
    assert stale('/v1/executions/ex_1X/logs') is False
    assert stale('/v1/executions/ex_1x') is False


# ── probes 3-5: GREEN today, the boundary the paired fix must not shift ──────

def test_a_descendant_and_the_bare_path_are_still_stale():
    """GREEN (probe 3). The over-match is the bug; the reach is the contract.
    A `**` still matches nothing (the bare path '/v1/missions', '/v1/status',
    '/v1/world/graph' are stale), a descendant two segments deep, a descendant
    carrying a query, and after '{id}' both the bare id path and a descendant.
    A fix that turns `**` into 'exactly one more segment' (a second `*`) dies
    on '/v1/missions/msn_1/plan?x=1' and '/v1/executions/ex_1/logs' here."""
    mission = S.stale_by(frame('mission', 'msn_1'))
    assert mission('/v1/missions') is True                    # `**` matches nothing
    assert mission('/v1/missions/msn_1') is True
    assert mission('/v1/missions/msn_1/plan?x=1') is True     # two deep + query
    assert mission('/v1/missions/msn_1/timeline?after=3') is True
    assert mission('/v1/world/graph') is True
    assert mission('/v1/world/graph/branches') is True
    assert mission('/v1/status') is True
    assert mission('/v1/status?wait=1') is True               # query-only rest
    assert mission('/v1/digest') is True                      # exact rule, no `**`
    execution = S.stale_by(frame('execution', 'ex_1'))
    assert execution('/v1/executions/ex_1') is True           # bare id path
    assert execution('/v1/executions/ex_1/logs') is True      # below a separator


def test_a_frame_of_an_unruled_kind_stales_nothing_at_all():
    """GREEN (probe 4). sync.py:181-190: 'a subject kind with no rule makes
    nothing stale' — the fix must not widen this boundary into consulting a
    default rule set. An absent kind, a missing/non-dict data, subject or
    kind, and a non-string kind all make the whole path list of probes 1
    and 3 False, for every rule the well-formed frames above did use."""
    broken = [frame('no_such_kind', 'x'),
              {'event': 'x.y'},
              {'event': 'x.y', 'data': None},
              {'event': 'x.y', 'data': []},
              {'event': 'x.y', 'data': {'subject': 'mission'}},
              {'event': 'x.y', 'data': {'subject': {}}},
              {'event': 'x.y', 'data': {'subject': {'id': 'msn_1'}}},
              {'event': 'x.y', 'data': {'subject': {'kind': 7, 'id': 'msn_1'}}}]
    paths = SIBLING_PATHS + KEPT_STALE_PATHS
    for f in broken:
        stale = S.stale_by(f)
        for path in paths:
            assert stale(path) is False, (f, path)


def test_a_single_star_still_never_crosses_a_separator():
    """GREEN (probe 5), the neighbour of the fix. 'review' owns both a `*`
    rule ('/v1/missions/*/reviews') and a `**` rule ('/v1/missions/*/timeline**')
    but no '/v1/missions**' rule, so the False cases below can only fail if a
    shared tail helper loosens `*` across a separator or lets it start with the
    query character."""
    stale = S.stale_by(frame('review', 'rev_1'))
    assert stale('/v1/missions/msn_7/reviews') is True
    assert stale('/v1/missions/msn_7/reviews?sort=1') is True
    assert stale('/v1/missions/a/b/reviews') is False         # `*` stops at '/'
    assert stale('/v1/missions//reviews') is False            # `*` needs one char
    assert stale('/v1/missions/?/reviews') is False           # not a wildcard char
    assert stale('/v1/missions/msn_7/timeline') is True       # `**` after `*`, empty
    assert stale('/v1/missions/msn_7/timeline/v2?x') is True
