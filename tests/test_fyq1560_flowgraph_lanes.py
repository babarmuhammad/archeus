"""fyq1560 (triage-qwen-T-2754 rows 1, 2, 4, 5): sidechain lanes and the uuid map cap.

Row 1: the cap eviction runs only when a uuid is inserted, so a burst of uuid-less
sidechain lines no longer evicts a registered uuid.
Rows 2 and 5: a sidechain line is keyed by the `agentId` it carries (Claude Code
writes one on every sidechain line, and the subagent's first lines name a
main-chain parent). One agent is one lane. A line with neither an agentId nor a
known parent has no key and takes a lane each.
Row 3 (the 9th lane wraps with `% 8`) is owner question Q283 and is not pinned here.
"""

import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import flowgraph


def _write(path, objs):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        for o in objs:
            f.write(json.dumps(o) + '\n')
    return str(path)


def _ts(sec):
    return '2026-09-01T10:00:%02d.000Z' % sec


def _side(uid, parent, sec, agent=None):
    o = {'type': 'assistant', 'isSidechain': True, 'timestamp': _ts(sec),
         'message': {'role': 'assistant',
                     'content': [{'type': 'text', 'text': 'subagent'}]}}
    if uid is not None:
        o['uuid'] = uid
    if parent is not None:
        o['parentUuid'] = parent
    if agent is not None:
        o['agentId'] = agent
    return o


def _lanes(path):
    return [e['lane'] for e in flowgraph.build_events(path)
            if e['type'] == 'assistant']


def test_a_burst_of_uuid_less_sidechain_lines_does_not_evict_a_registered_uuid(
        tmp_path, monkeypatch):
    """Cap 3, four registered sidechains (lanes 1..4), then five uuid-less
    sidechains, then a child of the OLDEST registered uuid. The child must keep
    lane 1. Old code popped one entry on the first uuid-less line, so the child
    got a new lane (9 % 8 + 1 = 2)."""
    monkeypatch.setattr(flowgraph, '_MAP_CAP', 3)
    lines = [_side('u%d' % k, None, k) for k in range(4)]
    lines += [_side(None, None, 4 + k) for k in range(5)]
    lines.append(_side(None, 'u0', 9))
    lanes = _lanes(_write(tmp_path / 'burst.jsonl', lines))
    assert lanes[-1] == lanes[0] == 1, \
        'the uuid-less burst must not evict u0; lanes were %r' % (lanes,)


def test_one_agent_whose_lines_name_a_main_chain_parent_keeps_one_lane(
        tmp_path, monkeypatch):
    """Three lines of one subagent, all with parentUuid = a main-chain uuid
    (not a sidechain, so never in the map). Old code gave each line a new lane."""
    lines = [_side('x%d' % k, 'main-1', k, agent='a1') for k in range(3)]
    lanes = _lanes(_write(tmp_path / 'one.jsonl', lines))
    assert len(set(lanes)) == 1, 'one agent, one lane; got %r' % (lanes,)


def test_two_agents_under_one_main_chain_parent_get_two_lanes(tmp_path, monkeypatch):
    lines = [_side('x%d' % k, 'main-1', k, agent=a)
             for k, a in enumerate(['a1', 'a1', 'a2', 'a2'])]
    lanes = _lanes(_write(tmp_path / 'two.jsonl', lines))
    assert len(set(lanes)) == 2, 'two agents, two lanes; got %r' % (lanes,)
    assert lanes[0] == lanes[1] and lanes[2] == lanes[3], \
        'each agent keeps its own lane; got %r' % (lanes,)


def test_uuid_less_lines_of_one_agent_share_one_lane(tmp_path, monkeypatch):
    """Row 5: a uuid-less line is keyed by its agentId, so it does not take a
    lane of its own per line."""
    lines = [_side(None, None, k, agent='a9') for k in range(3)]
    lanes = _lanes(_write(tmp_path / 'noid.jsonl', lines))
    assert len(set(lanes)) == 1, 'uuid-less lines of one agent: one lane; got %r' % (lanes,)


def test_uuid_less_lines_with_no_agent_and_no_parent_take_a_lane_each(
        tmp_path, monkeypatch):
    """Row 5, the pinned rule for lines that carry neither a uuid nor an agentId:
    they have no key, so each one is its own sidechain and takes a new lane."""
    lines = [_side(None, None, k) for k in range(3)]
    lanes = _lanes(_write(tmp_path / 'nokey.jsonl', lines))
    assert len(set(lanes)) == 3, 'no key, so a lane each; got %r' % (lanes,)
