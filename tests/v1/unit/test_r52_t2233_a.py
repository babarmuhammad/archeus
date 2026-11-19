"""Round 52, card T-2233 (Qwen review): strict xfail probes for the findings that
read as real after the source check. Each one names the finding it pins.

A probe here fails for the stated reason today. A fix flips its probe to a plain
test in the same commit as the fix."""

import pytest

from archeus.core.automation import matcher as M
from archeus.core.domain import entities

from .test_gaps_core_missions_intent import ASKED, Rig, reading

@pytest.fixture
def make():
    return lambda **kw: Rig(**kw)


# F3: the reason of a reading that could not be applied goes into RouteDecision.outcome
# without redact(); the sibling planning worker redacts its reason.
@pytest.mark.xfail(strict=True, reason="F3: the apply failure reason is stored unredacted")
def test_f3_a_reading_that_cannot_be_applied_stores_a_redacted_reason(make, monkeypatch):
    r = make()
    rd = r.open_call()
    secret = '\\'.join(['C:', 'Users', 'Ada', 'work', 'secret.txt'])

    def refuse_to_apply(*args, **kw):
        raise RuntimeError('cannot open ' + secret)
    monkeypatch.setattr(r.conversations, 'apply_intent', refuse_to_apply)
    r.calls.left = [reading(ASKED, rd=rd)]
    r.post('what do we hold about releases?')
    r.pass_once()
    got = r.one(entities.RouteDecision, rd)
    assert got.outcome['state'] == 'failed'
    assert secret not in got.outcome['reason']


# F10: the worker's blank check keeps Cc, the brain's drops it, so a control-only turn
# reaches the model. Owner question: silent skip or a decline reply.
@pytest.mark.xfail(strict=True, reason="F10: a control-only turn reaches the model call")
def test_f10_a_control_only_turn_never_reaches_the_model(make):
    r = make()
    r.calls.left = [reading(ASKED)]
    r.turn('user', '\r\x00')
    r.pass_once()
    assert r.calls.specs == []


# F7 (rationale part): matches() stores the raw payload value in the run's rationale,
# where a placeholder value is capped at MAX_VALUE. Owner question: the rationale shape.
@pytest.mark.xfail(strict=True, reason="F7: the rationale stores the raw payload value, uncapped")
def test_f7_a_rationale_value_is_capped_like_a_substituted_value():
    fired, why = M.matches({'type': 'e', 'where': {'p': {'glob': '*'}}}, 'e',
                           {'p': 'x' * 5000})
    assert fired
    assert len(why['where']['p']['value']) <= M.MAX_VALUE
