"""fyq1341 (triage-qwen-r65-1340 T-2675 F1): the success-lane adapter note is scrubbed like the
error lane. T-2679 F1 and T-2682 F4 are by design (fyq1313 pins, owner Q122)."""

from types import SimpleNamespace

from archeus.core.application import resources as R


def test_a_success_lane_models_note_is_scrubbed_like_the_error_lane():
    caps = SimpleNamespace(models=[], models_note='config read from C:/Users/alice/.claude',
                           usage_measures=set())
    adapter = SimpleNamespace(id='h', capabilities=lambda ref: caps)
    accounts = [{'harness': 'h', 'id': 'a1', 'ref': None, 'home_ref': None}]
    R._account_offers(accounts, [adapter], [{'id': 'h', 'installed': True}])
    assert 'alice' not in accounts[0]['models_note']
