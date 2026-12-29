"""fyq672: the memory graph's cost bookkeeping, fed by a graph file that a project can ship.

2465 F3: `charge` appended to a `cost_history` that the migration never checked, so a
graph.json with an object there raised TypeError on the first booking.
2465 F4: `refresh_memory` booked the figure an earlier call on the same thread left
unclaimed (a review or hook call never charges), so the first unit of a build paid for it.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import Sandbox

from claude_sessions import memory


def _mkfile(base, rel, content='x = 1\n'):
    p = os.path.join(base, rel.replace('/', os.sep))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write(content)


def test_charge_replaces_a_cost_history_that_is_not_a_list():
    mem = {'cost_usd_total': 0.0, 'cost_history': {'0': 0.1}}
    memory.charge(mem, 0.5)
    assert mem['cost_history'] == [0.5]
    assert mem['cost_usd_total'] == 0.5


def test_refresh_does_not_book_a_figure_left_by_an_earlier_call(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    _mkfile(actual, 'mod1/a.py')

    def no_call_extract(corpus, cwd, unit='', progress=''):
        return {'summary': 's', 'entities': [{'name': 'E', 'type': 'module', 'summary': 's'}],
                'relations': []}
    monkeypatch.setattr(memory, '_extract', no_call_extract)
    memory._tls.last_call_cost = 0.5     # a review call on this thread that never charged
    try:
        mem = memory.refresh_memory(actual, folder, 'alpha')
    finally:
        memory._tls.last_call_cost = None
    assert mem['cost_usd_total'] == 0.0
