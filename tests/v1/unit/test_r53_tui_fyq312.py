"""Round 53 TUI decisions (branch pv20-fyq312): the Relations view names each neighbour
from the graph read it already made (p17 §7: no per-row requests), and the Now view
skips a digest group that has no usable ref, counts it and says so (owner 199)."""
import logging
import sys

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui import screens as SC
from v1.unit.test_gaps_cli_tui_screens import make_app, open_rows, render

FOCUS = 'mission:m0'


def _node(kind, id_, label):
    return {'kind': kind, 'id': id_, 'label': label, 'parent': None}


def _edge(to_id, field='parent_mission_id'):
    return {'from': {'kind': 'mission', 'id': 'm0'}, 'to': {'kind': 'mission', 'id': to_id},
            'field': field, 'tier': 'AUTHORITATIVE'}


def test_relations_names_each_neighbour_from_the_graph_read_with_no_extra_request():
    n = 5
    graph = {'focus': FOCUS, 'truncated': False, 'hidden': [],
             'nodes': [_node('mission', 'm0', 'Focus')]
                      + [_node('mission', 'm%d' % i, 'Neighbour %d' % i) for i in range(1, n + 1)],
             'edges': [_edge('m%d' % i) for i in range(1, n + 1)]}
    app, core = make_app({endpoints.world_graph(focus=FOCUS, depth=1, limit=1000): graph})
    doc = render(app, SC.relations, 'mission', 'm0')
    assert core.gets.count(endpoints.world_graph(focus=FOCUS, depth=1, limit=1000)) == 1
    assert not [p for p in core.gets if p.startswith('/v1/missions/')], 'no per-neighbour GET'
    text = '\n'.join(ln['text'] for ln in doc.lines)
    assert all('Neighbour %d' % i in text for i in range(1, n + 1))


def test_relations_falls_back_to_the_plain_id_when_the_response_has_no_label_for_it():
    graph = {'focus': FOCUS, 'truncated': False, 'hidden': [], 'nodes': [],
             'edges': [_edge('m9')]}
    app, core = make_app({endpoints.world_graph(focus=FOCUS, depth=1, limit=1000): graph})
    doc = render(app, SC.relations, 'mission', 'm0')
    assert core.gets.count(endpoints.world_graph(focus=FOCUS, depth=1, limit=1000)) == 1
    assert not [p for p in core.gets if p.startswith('/v1/missions/')], 'no per-neighbour GET'
    assert any('m9' in ln['text'] for ln in doc.lines)


def test_now_skips_a_digest_group_without_ref_counts_it_and_logs_it(caplog):
    digest = {'count': 2, 'up_to_seq': 7, 'groups': [
        {'headline': 'completed'},
        {'headline': 'completed', 'ref': {'kind': 'mission', 'id': 'm1'}, 'count': 1}]}
    app, _core = make_app({endpoints.list_missions(): {'missions': []},
                           endpoints.attention_items(): {'count': 0, 'items': []},
                           endpoints.digest(): digest})
    with caplog.at_level(logging.WARNING):
        doc = render(app, SC.now)
    text = '\n'.join(ln['text'] for ln in doc.lines)
    assert len(open_rows(doc, 'mission')) == 1
    assert '1 rows could not be shown' in text
    assert any('digest groups skipped' in r.getMessage() for r in caplog.records)


class _FakeSignals:
    """The signal module's two names and the handler table, with no real signal sent."""
    SIGTERM, SIG_DFL = 15, 0

    def __init__(self):
        self.table = {}

    def signal(self, num, handler):
        previous = self.table.get(num)
        self.table[num] = handler
        return previous


def test_sigterm_in_the_tui_exits_through_cleanup_and_the_old_handler_comes_back(monkeypatch):
    monkeypatch.setattr(sys, 'platform', 'linux')
    sig = _FakeSignals()
    prior = object()
    sig.table[sig.SIGTERM] = prior
    with A._sigterm_quits(sig):
        installed = sig.table[sig.SIGTERM]
        assert installed is not prior
    assert sig.table[sig.SIGTERM] is prior
    with pytest.raises(SystemExit) as e:
        installed(sig.SIGTERM, None)
    assert e.value.code == 128 + sig.SIGTERM


def test_windows_keeps_its_signal_handling_unchanged(monkeypatch):
    monkeypatch.setattr(sys, 'platform', 'win32')
    sig = _FakeSignals()
    with A._sigterm_quits(sig):
        assert sig.table == {}
    assert sig.table == {}
