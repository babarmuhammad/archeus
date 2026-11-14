"""T-1562: the uncovered branches of `archeus/cli/tui/present.py` lines 261-318
inclusive (`edge_rows`, `INVENTORY_STATUS`, `INVENTORY_TYPE`, `inventory_lines`) at
tip caa4071b, re-located at a872d1f7. No source file is edited.

Ten candidates, the edge filter (which relations a person sees) first, then the
inventory flags, then the item rows:

1. 265-267 edge_rows: structural edges are skipped. Closest: test_gaps_cli_tui_present.py
   (explain_state, status_line only). Proposed: test_edge_rows_skips_structural.
2. 268-270 edge_rows: an edge touching neither end is skipped; holder is e['from'] == of.
   Proposed: test_edge_rows_only_incident_edges.
3. 271-272 edge_rows: 'to' is e['to'] when holder, e['from'] otherwise; rel from
   edge_words with holder and e.get('rel'). Proposed: test_edge_rows_direction_and_rel.
4. 273-276 edge_rows: tier and inactive keys added only when truthy. Proposed:
   test_edge_rows_optional_flags.
5. 296-297 inventory_lines: None or empty gives the single 'not recorded' row. Proposed:
   test_inventory_lines_not_recorded.
6. 298-299 inventory_lines: an 'unavailable' value short-circuits to one row. Proposed:
   test_inventory_lines_unavailable_short_circuit.
7. 304-306 inventory_lines: settings sources and MCP rows; names joined, empty gives
   'none'; MCP row says 'only the opted in: '. Proposed: test_inventory_lines_flag_rows.
8. 307-308 inventory_lines: skills row 'disabled' when disable_slash_commands, else
   'enabled: a skill is opted in'. Proposed: test_inventory_lines_skills_row.
9. 309-312 inventory_lines: plugin row keeps only dirs with a path (the filter runs before
   d['name']); observed row 'yes' or the PV-19 text. The producer (harnesses/sources.py:332-337)
   always sets name, so no defect. Proposed: test_inventory_lines_plugin_and_observed.
10. 313-317 inventory_lines: item label and value fall back to the raw type and status;
    truncated adds the 'More' row. Proposed: test_inventory_lines_item_fallbacks_and_truncation.

Pure dict-in, list-out. No seams, no terminal, no subprocess, no network, no config dir.
"""

from archeus.cli.tui import present as P

INHERITED = ['Inherited settings', 'not recorded for this execution']


def test_edge_rows_skips_structural():
    edges = [{'from': {'kind': 'mission', 'id': 'm1'}, 'to': {'kind': 'project', 'id': 'p1'},
              'field': 'missions.project_id', 'structural': True}]
    assert P.edge_rows(edges, {'kind': 'mission', 'id': 'm1'}) == []


def test_edge_rows_only_incident_edges():
    of = {'kind': 'mission', 'id': 'm1'}
    other = ({'from': {'kind': 'plan', 'id': 'pl1'}, 'to': {'kind': 'task', 'id': 't1'},
              'field': 'tasks.plan_id'})
    rows = P.edge_rows([other], of)
    assert rows == []


def test_edge_rows_direction_and_rel():
    of = {'kind': 'plan', 'id': 'pl1'}
    out_edge = {'from': of, 'to': {'kind': 'mission', 'id': 'm1'}, 'field': 'plans.mission_id'}
    in_edge = {'from': {'kind': 'task', 'id': 't1'}, 'to': of, 'field': 'tasks.plan_id'}
    assert P.edge_rows([out_edge], of) == [
        {'rel': 'of mission', 'to': {'kind': 'mission', 'id': 'm1'}, 'field': 'plans.mission_id'}]
    assert P.edge_rows([in_edge], of) == [
        {'rel': 'task', 'to': {'kind': 'task', 'id': 't1'}, 'field': 'tasks.plan_id'}]


def test_edge_rows_relations_field_and_unknown_field():
    of = {'kind': 'plan', 'id': 'pl1'}
    rel_out = {'from': of, 'to': {'kind': 'plan', 'id': 'pl2'},
               'field': 'relations.supersedes', 'rel': 'blocks'}
    rel_in = {'from': {'kind': 'plan', 'id': 'pl2'}, 'to': of,
              'field': 'relations.supersedes', 'rel': 'blocks'}
    unknown = {'from': of, 'to': {'kind': 'x', 'id': 'x1'}, 'field': 'x.unknown'}
    rows = P.edge_rows([rel_out, rel_in, unknown], of)
    assert [r['rel'] for r in rows] == ['blocks', 'blocks (from)', 'x.unknown']


def test_edge_rows_optional_flags():
    of = {'kind': 'plan', 'id': 'pl1'}
    to = {'kind': 'task', 'id': 't1'}
    flagged = {'from': of, 'to': to, 'field': 'tasks.plan_id', 'tier': 'DIRECT',
               'inactive': True}
    plain = {'from': of, 'to': to, 'field': 'tasks.plan_id', 'tier': '', 'inactive': False}
    flagged_row, plain_row = P.edge_rows([flagged, plain], of)
    assert flagged_row == {'rel': 'in plan', 'to': to, 'field': 'tasks.plan_id',
                           'tier': 'DIRECT', 'inactive': True}
    assert plain_row == {'rel': 'in plan', 'to': to, 'field': 'tasks.plan_id'}


def test_inventory_lines_not_recorded():
    assert P.inventory_lines(None) == [INHERITED]
    assert P.inventory_lines({}) == [INHERITED]


def test_inventory_lines_unavailable_short_circuit():
    inv = {'unavailable': 'the record could not be read', 'flags': {'disable_slash_commands': True},
           'items': [{'type': 'hook', 'source': 's', 'name': 'n', 'status': 'excluded'}]}
    assert P.inventory_lines(inv) == [['Inherited settings', 'the record could not be read']]


def test_inventory_lines_flag_rows():
    inv = {'observed': True, 'items': [], 'flags': {
        'setting_sources': ['user', 'project'], 'mcp_servers': [{'name': 'a'}, {'name': 'b'}]}}
    assert P.inventory_lines(inv)[:2] == [
        ['Settings sources loaded', 'user, project'],
        ['MCP servers', 'only the opted in: a, b']]
    empty = {'observed': False, 'items': [], 'flags': {}}
    assert P.inventory_lines(empty)[:2] == [
        ['Settings sources loaded', 'none'],
        ['MCP servers', 'only the opted in: none']]


def test_inventory_lines_skills_row():
    off = {'items': [], 'flags': {'disable_slash_commands': True}}
    on = {'items': [], 'flags': {'disable_slash_commands': False}}
    assert P.inventory_lines(off)[2] == ['Skills', 'disabled']
    assert P.inventory_lines(on)[2] == ['Skills', 'enabled: a skill is opted in']


def test_inventory_lines_plugin_and_observed():
    inv = {'observed': True, 'items': [], 'flags': {'plugin_dirs': [
        {'name': 'p1', 'path': '/plugins/p1'}, {'path': None}, {'name': 'p3', 'path': ''}]}}
    rows = P.inventory_lines(inv)
    assert rows[3] == ['Plugins for this session', 'p1']
    assert rows[4] == ['Observed on a real run', 'yes']
    predicted = P.inventory_lines({'items': [], 'flags': {}})
    assert predicted[4] == ['Observed on a real run',
                            'no: predicted before the spawn, by the rule PV-19 observed']


def test_inventory_lines_item_fallbacks_and_truncation():
    inv = {'observed': False, 'truncated': True, 'flags': {}, 'items': [
        {'type': 'hook', 'source': 'project', 'name': 'h1', 'status': 'opted_in'},
        {'type': 'widget', 'source': 'user', 'name': 'w1', 'status': 'mystery'}]}
    rows = P.inventory_lines(inv)
    assert rows[5:] == [
        ['hook (project)', 'h1: opted in'],
        ['widget (user)', 'w1: mystery'],
        ['More', 'the record was cut; not every item is listed'],
    ]
