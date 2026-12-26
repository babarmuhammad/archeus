"""T-3401: unparented sidechain lanes must stay distinct past the map cap.

`_claude` hands every sidechain line a lane. A line with no parent (or a parent
no one has seen) opens a NEW lane; the old code sized that lane off
`len(lane_of)`, and the cap-enforcing pop holds `len()` steady, so every
unparented sidechain after the cap collapsed onto one lane — two parallel
sub-agents drawn on top of each other. The lane is display-only, but a display
that merges two agents into one is a lie of omission.

Fixture style follows tests/test_flowgraph.py: the shapes Claude Code ACTUALLY
writes (uuid / parentUuid / isSidechain / message.content blocks), written line
by line as JSONL.
"""

import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))))

from claude_sessions import flowgraph


def _write(path, objs):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        for o in objs:
            f.write(json.dumps(o) + '\n')
    return str(path)


def _ts(sec):
    return '2026-09-01T10:00:%02d.000Z' % sec


#: One assistant line of a sidechain that has NO parent anyone has referenced:
#: `parentUuid` absent, `isSidechain` true, and a `uuid` unique to the line so
#: each one is its own lane's seed in `lane_of`.
def _unparented_sidechain(sec, uuid):
    return {'type': 'assistant', 'uuid': uuid, 'isSidechain': True,
            'timestamp': _ts(sec), 'message': {'role': 'assistant',
                                               'content': [{'type': 'text',
                                                             'text': 'subagent '
                                                                     + uuid}]}}


def test_unparented_sidechains_past_the_map_cap_keep_distinct_lanes(tmp_path,
                                                                    monkeypatch):
    """Cap at 2 and feed FIVE unparented sidechains. The pop keeps
    `len(lane_of)` pinned at the cap from the third line on, so the old
    `len(lane_of) % 8 + 1` handed every later sidechain the SAME lane — the
    trigger on record ("new unparented lanes all get 2"). Five parallel
    sub-agents are five lanes, cap or no cap."""
    monkeypatch.setattr(flowgraph, '_MAP_CAP', 2)
    lines = [_unparented_sidechain(k, 's%d' % k) for k in range(5)]
    p = _write(tmp_path / 'lanes.jsonl', lines)

    evs = list(flowgraph.build_events(p))
    assert len(evs) == 5, 'every sidechain line must still produce its event'
    lanes = [e.get('lane', 0) for e in evs]
    assert all(isinstance(l, int) and l > 0 for l in lanes), \
        'a sidechain event carries a positive lane, got %r' % (lanes,)
    assert len(set(lanes)) == 5, \
        'the five unparented sidechains must be five distinct lanes, got %r' % (lanes,)
