"""T-9350 F1 and F3: the scripted fake harness reads its own process and its own queues."""

from archeus.harnesses import base, fake
from archeus.harnesses.fake import FakeCaller


def test_a_resumed_process_with_no_started_event_has_no_events_of_its_own():
    assert fake._this_process([{'type': 'exit', 'code': 0}]) == []


def test_an_empty_queue_for_a_purpose_is_no_reply_not_the_wildcard():
    caller = FakeCaller(replies={'classify': [], '*': [{'parsed': {'ok': 1}}]})
    spec = base.CallSpec(route_decision_id='r', purpose='classify', prompt='x', workdir='.',
                         account=caller.default_account(), schema={})
    assert caller.call(spec).error == 'failed'
