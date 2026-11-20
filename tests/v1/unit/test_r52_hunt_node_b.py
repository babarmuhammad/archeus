"""fyq194 node hunt: strict xfail probes for three defects in archeus/node.

- registry: a torn tail with no newline glues to the next append, so a live spawn is
  invisible to `LocalNode.unended()` and the no-Core e-stop never kills it.
- schema: `mxc_schema._audit` accepts a non-string `required` entry and a `type` that is
  not a JSON type name; the validator then raises TypeError at check time instead of
  refusing the schema at build time.
- watchdog host: beats are held in `pending` while the watch is STOOD_DOWN and nothing
  drains them (owner question: pinned by test_gaps5_node_watchdog_host_tick.py:232).
"""

import json
import os

import pytest

from archeus.infra import paths
from archeus.node import mxc_heartbeat, mxc_schema, mxc_watchdog as wd
from archeus.node import mxc_watchdog_host as host_mod
from archeus.node.local import LocalNode


@pytest.mark.xfail(strict=True, reason="a torn registry tail with no newline glues to the next "
                   "append, so the appended spawn line is unparseable and missing from unended()")
def test_torn_registry_tail_does_not_hide_the_next_spawn():
    path = paths.processes_registry()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    torn = json.dumps({'op': 'spawn', 'execution_id': 'e1', 'process_seq': 1,
                       'pid': 11, 'create_time': 5}, sort_keys=True)[:-9]
    with open(path, 'w', encoding='utf-8') as f:
        f.write(torn)                         # a crash mid-write: no newline follows
    LocalNode()._registry({'op': 'spawn', 'execution_id': 'e2', 'process_seq': 1,
                           'pid': 22, 'create_time': 6})
    assert 'e2' in [x['execution_id'] for x in LocalNode.unended()]


@pytest.mark.xfail(strict=True, reason="mxc_schema._audit accepts a non-string required entry "
                   "and a non-type-name type, so validator() builds and then raises TypeError")
@pytest.mark.parametrize('schema', [{'required': [['a']]}, {'type': 42},
                                    {'type': ['string', {}]}, {'type': 'widget'}])
def test_schema_audit_refuses_wrong_keyword_types_at_build(schema):
    with pytest.raises(mxc_schema.SchemaError):
        mxc_schema.validator(schema)


class _Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


@pytest.mark.xfail(strict=True, reason="beats are appended to pending while the watch is "
                   "STOOD_DOWN and nothing drains them, so the list grows with each beat")
def test_beats_are_not_held_after_the_watch_stood_down(tmp_path):
    clock = _Clock(100.0)
    channel = mxc_heartbeat.Channel(tmp_path / 'channel')
    host = host_mod.WatchdogHost(
        channel=channel, clock=clock, deadline_s=10.0, core=(900, 9000),
        identity_reader=lambda pid: 9000 if pid == 900 else None,
        terminate=lambda pid, create_time: True, engage_sentinel=lambda: True,
        journals=lambda: {})
    dog = wd.Watchdog(clock=clock, deadline_s=10.0, channel=lambda: [],
                      core_alive=lambda: True, identity_reader=lambda pid: None,
                      kill=lambda name: True)
    dog.stand_down('launch ended')
    host.dog = dog
    for seq in range(1, 51):
        channel.append({'kind': 'beat', 'seq': seq, 'sent_at': 100.0})
    host.tick()
    assert host.pending == []
