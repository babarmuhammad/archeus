"""T-1789: gap probes for `archeus/harnesses/base.py` branches no other test pins.

Each probe names the source line it leans on. Branches already pinned by
`test_gaps_harnesses_base.py`, `test_gaps14_harnesses_base_a.py`,
`test_broker_execution.py` and `test_pv20_isolated_env.py` are not repeated here.

P01 base.py:218-221   `prompted` keeps the task as a prefix and names the schema with sorted keys
P02 base.py:840-848   `read_stream(max_events=n)` gives the first n events and the offset after them
P03 base.py:840       `read_stream(max_events=0)` consumes nothing and returns the offset it was given
P04 base.py:840, 645  a trailing partial line is held back by a capped read and read once complete
P05 base.py:607-616   `drop_mcp_config` removes a temp copy named the way `config.write_atomic` names it,
                      and leaves siblings that only look similar
P06 base.py:131-133   STRICT XFAIL: a bool is accepted as a broker port (`isinstance(True, int)`)

Fakes only: no probe starts a process. The process seams (`base.proc.spawn_detached`,
`base.proc.process_create_time`, `base.proc.kill_tree`) are replaced by failing stand-ins,
and `tests/v1/conftest.py` points ARCHEUS_HOME at a temp directory for every test.

The strict xfail (P06) is a real source defect, checked as the brief asks: the source path
(`BrokerLaunch.__post_init__` -> `BrokerLaunch.env`, which formats the port with `%d`) was
read end to end, the only tests of the port check (`test_broker_execution.py:333-338` and
`test_gaps_harnesses_base.py` BA21) never pass a bool, and no test pins a bool as valid.
"""

import os

import pytest

from archeus.core.domain import ids
from archeus.harnesses import base


@pytest.fixture(autouse=True)
def _no_real_process(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError('a real detached process was started')
    monkeypatch.setattr(base.proc, 'spawn_detached', boom)
    monkeypatch.setattr(base.proc, 'process_create_time', boom)
    monkeypatch.setattr(base.proc, 'kill_tree', boom)


def test_P01_prompted_keeps_the_task_then_names_the_schema_with_sorted_keys():
    schema = {'type': 'object', 'required': ['b'], 'properties': {'b': {'type': 'string'}}}
    text = base.prompted('TASK-SENTINEL', schema)
    head, _, tail = text.partition('\n\nAnswer with ONLY one JSON object')
    assert head == 'TASK-SENTINEL'
    assert tail.startswith(', no prose and no code fence, matching this JSON Schema:\n')
    assert tail.endswith('\n' + '{"properties": {"b": {"type": "string"}}, '
                             '"required": ["b"], "type": "object"}')
    assert '```' not in text


def _stream(tmp_path, body):
    path = tmp_path / 'stream.jsonl'
    path.write_bytes(body)
    return str(path)


def _lines(n_values):
    return b''.join(b'{"type": "msg", "n": %d}\n' % n for n in n_values)


def test_P02_a_capped_read_gives_the_first_events_and_the_offset_after_them(tmp_path):
    path = _stream(tmp_path, _lines([1, 2, 3, 4]))
    full, end = base.read_stream(path)
    assert [e['n'] for e in full] == [1, 2, 3, 4] and end == os.path.getsize(path)

    first, mid = base.read_stream(path, 0, max_events=2)
    assert [e['n'] for e in first] == [1, 2]
    assert mid == len(_lines([1, 2]))

    rest, last = base.read_stream(path, mid)
    assert [e['n'] for e in rest] == [3, 4]
    assert last == end


def test_P03_a_zero_cap_reads_nothing_and_keeps_the_offset(tmp_path):
    path = _stream(tmp_path, _lines([1, 2]))
    assert base.read_stream(path, 0, max_events=0) == ([], 0)
    assert base.read_stream(path, len(_lines([1])), max_events=0) == ([], len(_lines([1])))


def test_P04_a_capped_read_holds_back_a_partial_line_until_it_is_complete(tmp_path):
    complete = _lines([1, 2])
    path = _stream(tmp_path, complete + b'{"type": "msg", "n": 3')
    events, offset = base.read_stream(path, 0, max_events=5)
    assert [e['n'] for e in events] == [1, 2]
    assert offset == len(complete)

    with open(path, 'ab') as f:
        f.write(b'}\n')
    more, end = base.read_stream(path, offset, max_events=5)
    assert [e['n'] for e in more] == [3]
    assert end == os.path.getsize(path)


@pytest.mark.parametrize('name', [
    'mcp.json.4242.139872.1a2b3c4d.tmp',
    'mcp.json.7.tmp',
])
def test_P05_drop_mcp_config_takes_a_write_atomic_temp_copy_and_keeps_similar_names(name):
    paths = base.ExecPaths(ids.new_id('execution'))
    os.makedirs(os.path.dirname(paths.mcp), exist_ok=True)
    keep = ['mcp.json.bak', 'mcp.json.1.2.3.4.5.tmp', 'mcp.json.1.2.zz.tmp', 'mcp.jsonX.1.tmp']
    for n in [name] + keep:
        with open(os.path.join(os.path.dirname(paths.mcp), n), 'w', encoding='utf-8') as f:
            f.write('{"k": "v"}')
    base.drop_mcp_config(paths)
    assert sorted(os.listdir(os.path.dirname(paths.mcp))) == sorted(keep)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: archeus/harnesses/base.py:132 accepts a bool as a '
                          'broker port (isinstance(True, int)); BrokerLaunch(True, ...) '
                          'is port 1')
def test_P06_a_bool_is_not_a_broker_port():
    refused = False
    try:
        base.BrokerLaunch(True, 'brk_a')
    except ValueError:
        refused = True
    assert refused
