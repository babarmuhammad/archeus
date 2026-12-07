"""T-2538 F2: a narrowing card asked in the same message as a prefer must carry the
prefer in its body and the final `since`, so the card is confirmable as written."""

from archeus.core.domain import entities

from v1.integration.test_directives import _prefs, _rig
from v1.integration.test_intent import make  # noqa: F401 (fixture)
from v1.integration.test_t151_narrowing import _card_of, _running

MSG = "don't use A, use B for M"


def test_a_forbid_and_prefer_in_one_message_gives_a_card_matching_the_final_state(make):  # noqa: F811
    rg, acc = _rig(make, ('Start M', {'kind': 'new_work', 'title': 'M', 'objective': 'o'}),
                   (MSG, {'kind': 'continue_work', 'target': 'm1', 'resource_directive': {
                       'scope': 'mission', 'forbid': {'accounts': ['A']},
                       'prefer': {'accounts': ['B']}}}))
    rg.say('Start M')
    (m,) = rg.all(entities.Mission)
    _running(rg, m.id, acc['A'])
    reply, _ = rg.say(MSG)
    card = _card_of(reply)
    assert card['command']['body']['forbidden_accounts'] == [acc['A']]
    assert card['command']['body']['preferred_accounts'] == [acc['B']]
    assert card['based_on'] == _prefs(rg, m.id)['since']
