"""T-2214 Qwen findings F7 and F8. Sources: archeus/core/automation/matcher.py
(validate_template, render) and archeus/core/routing/router.py (route, _breaker),
fed by archeus/core/application/resources.py (_written_resets, replay).

Strict xfails are real defects reproduced on the current tree; see the reason
strings for file:line. Nothing here is a fix.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import resources
from archeus.core.automation import matcher as M
from archeus.core.routing import router as R
from v1.unit.test_routing_units import acct, harness, own, snap, task

ESC = chr(27)
BIDI = chr(0x202E)
MODEL = 'repository.model_added'


@pytest.mark.xfail(strict=True, reason=(
    'defect: automation/matcher.py:172-177 render sub() scrubs only substituted values; '
    'validate_template (matcher.py:113-138) keeps literal control and bidi characters, so '
    'they reach the mission title and objective'))
def test_F7_literal_template_control_characters_do_not_reach_the_mission():
    t = M.validate_template({'title': 'Nightly' + ESC + '[2J', 'objective': 'Check' + BIDI + 'done'})
    out = M.render(t, MODEL, 1, ('repository', 'r1'), {})
    assert ESC not in out['title'] and BIDI not in out['objective']


@pytest.mark.xfail(strict=True, reason=(
    'defect: routing/router.py:526 reads c["_h"]["breaker"]["until"] for an open breaker '
    'without checking the key; route raises KeyError instead of deciding. The current '
    'writer always sets until (application/resources.py:551), so this needs a legacy or '
    'hand-made snapshot'))
def test_F8_an_open_breaker_without_until_is_a_refusal_not_a_crash():
    hs = [harness('a'), harness('b')]
    hs[0]['breaker'] = {'state': 'open', 'error': 'no process'}
    d = R.route(task(), snap(hs, [own('a'), own('b')]))
    assert (d['result'], d['harness_id']) == ('selected', 'b')


@pytest.mark.xfail(strict=True, reason=(
    'defect: routing/router.py:527 w["key"] on a stored reset entry that is a mapping '
    'without key. application/resources.py:679-682 keeps any dict reset as it is, so replay '
    'raises KeyError. The current writer (domain/instants.py ahead) never writes that shape'))
def test_F8_a_stored_reset_entry_without_key_replays_without_crash():
    a = acct('acc_a', 'h', usage=100)
    a['usage']['resets_at'] = {'5h': {'at': '2026-09-26T14:30:00.000Z'}}
    s = snap([harness('h')], [a])
    d = resources.replay(SimpleNamespace(requirements=task(), input_snapshot=s))
    assert d['result'] == 'blocked'
