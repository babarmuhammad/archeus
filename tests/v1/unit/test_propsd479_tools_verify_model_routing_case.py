"""T-3325 · QWEN F9 · verify_model_routing.py is_sonnet5 case-sensitivity fix.

Slice: tools/verify_model_routing.py:28-31 (is_sonnet5)
Use site: :71-74 (check_routing calls is_sonnet5 for sidechain turns)
Print/exit path: :110-122 (main prints violations and exits 1 on FAIL)

The two sibling predicates at :20 and :25 already fold; this predicate is the
only one that does not.

Red probes: test 1 and test 2 are RED before the fix (is_sonnet5 returns False
for mixed/upper-case sonnet-5 ids, routing violations are produced for them).
Green probes: test 3, test 4, test 5 are green both before and after.
"""

from tools import verify_model_routing as V


# ── Probe 1: agent turns on sonnet-5 of ANY case are not violations ─────────

def test_an_agent_turn_on_sonnet_5_is_not_a_violation_whatever_the_case():
    for model in (
        'claude-sonnet-5',
        'Claude-Sonnet-5',
        'CLAUDE-SONNET-5',
        'Claude-Sonnet-5-BETA',
        'claude-Sonnet-5-2026-02-01',
    ):
        r = V.check_routing([{'model': model, 'sidechain': True, 'uuid': 'u-' + model}])
        assert r['agent_violations'] == [], (
            'model %r wrongly counted as agent violation' % model
        )
        assert r['main_violations'] == []


# ── Probe 2: is_sonnet5 folds case exactly like is_anthropic_model ──────────

def test_is_sonnet5_folds_case_exactly_like_is_anthropic_model():
    # Truthy rows
    for model in (
        'claude-sonnet-5',
        'Claude-Sonnet-5',
        'CLAUDE-SONNET-5',
        'claude-sonnet-5-1',
        'Claude-Sonnet-5-2026-02-01',
    ):
        assert V.is_sonnet5(model) is True, 'expected True for %r' % model

    # Falsy rows — the fix widens the comparison, never the set
    for model in (
        'claude-sonnet-4-5',
        'Claude-Opus-5',
        'sonnet-5',
        'sonnet',
        'claude-sonnet-5x',
        '',
        None,
    ):
        assert V.is_sonnet5(model) is False, 'expected False for %r' % model


# ── Probe 3: printed evidence keeps the text the transcript wrote ───────────

def test_the_printed_evidence_keeps_the_text_the_transcript_wrote():
    r = V.check_routing([{'model': 'Claude-Sonnet-5', 'sidechain': True, 'uuid': 'u'}])
    assert r['agent_models'] == ['Claude-Sonnet-5']


# ── Probe 4: main-turn rule is unchanged and is the standard being matched ───

def test_the_main_turn_rule_is_unchanged_and_is_the_standard_being_matched():
    # provider model on main turn is fine
    r = V.check_routing([{'model': 'omniroute-2026', 'sidechain': False, 'uuid': 'm'}])
    assert r['main_violations'] == []

    # Claude model on main turn is a violation
    r = V.check_routing([{'model': 'Claude-Opus-5', 'sidechain': False, 'uuid': 'm2'}])
    assert len(r['main_violations']) == 1

    # Upper-case Claude model on main turn is also a violation (fold already works here)
    r = V.check_routing([{'model': 'CLAUDE-OPUS-5', 'sidechain': False, 'uuid': 'm3'}])
    assert len(r['main_violations']) == 1


# ── Probe 5: unreported turns are never judged (gate control) ────────────────

def test_no_turn_that_is_not_reported_is_judged_at_all():
    # Two SYNTHETIC shapes at :4 and :59-62 must give zero violations
    r = V.check_routing([{'model': None, 'sidechain': True, 'uuid': 'u'}])
    assert r['agent_violations'] == []

    r = V.check_routing([{'model': '<synthetic>', 'sidechain': True, 'uuid': 'u2'}])
    assert r['agent_violations'] == []

    # Empty transcript gives the empty shape
    r = V.check_routing([])
    assert r == {
        'main_models': [],
        'agent_models': [],
        'main_violations': [],
        'agent_violations': [],
    }
