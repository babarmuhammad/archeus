"""T-2098: the gaps the existing graph and public probes leave open in
archeus/core/application/graph.py and archeus/core/application/public.py.

Covered elsewhere and not repeated here: the label, parent and endpoint shapes,
the cap and hidden counts, the dependency mapping entry (test_gaps_core_application_graph),
the authored tuple and deep copy, non-string payload keys, and the path-key
denial (test_gaps_core_application_public). What is probed here:

- public.py system_value: a registered home written as a dict KEY is emitted
  raw (public.py:16), and an authored value is deep-copied recursively
  (public.py:14), so a persisted body nested past the interpreter's limit
  breaks a read that the module promises is depth-safe (public.py:8).
- graph.py: a non-iterable or string `depends_on` in a persisted task body
  crashes the neighbourhood (graph.py:160-164) or matches characters of a
  string as task keys, and a non-iterable `fallback_from` or `candidates` on a
  route decision crashes its node (graph.py:285-286).

Platform-neutral: homes are spelled in one fixed flavour with
path_flavour='windows', every assertion is on in-memory values, nothing reads
the environment, the network or a process. The database is the per-test
ARCHEUS_HOME of tests/v1/conftest.py, written through the writer command.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import graph as G
from archeus.core.application import public
from archeus.core.domain import entities as E, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
from archeus.infra.db import Database

WS = ids.GLOBAL_WORKSPACE
HOME = 'C:/Gaps/Public-Homes'
KEY = 'h:' + HOME.lower()


def _homes():
    return Homes([HOME], [('h', KEY, HOME)], shorts=lambda _: None, path_flavour='windows')


@pytest.fixture
def homes():
    return _homes()


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


@pytest.fixture
def actor():
    return Ref('user_device', ids.new_id('principal'))


def envelope(type_, payload):
    return {'seq': 7, 'id': 'ev', 'type': type_, 'at': 'then',
            'actor': {'kind': 'user_device', 'id': 'prn_x'}, 'cause_chain': [],
            'subject': {'kind': 'mission', 'id': 'mis_x'},
            'scope': {'workspace': 'w', 'project': None}, 'visibility': 'user',
            'payload': payload}


def nest(depth, leaf):
    node = leaf
    for _ in range(depth):
        node = [node]
    return node


def unnest(node, depth):
    for _ in range(depth):
        node = node[0]
    return node


def put(db, actor, *entities_):
    def run(tx, **_):
        for x in entities_:
            tx.insert(x, actor=actor)
        tx.append(new_event('mission.updated', Ref('mission', ids.new_id('mission')), actor,
                            payload={}, workspace=WS))
    db.writer.execute(run, {})


def held(db, kind, entity):
    with db.read() as conn:
        return G.held_edges(conn, kind, entity)


def a_project():
    return E.Project(id=ids.new_id('project'), workspace_id=WS, name='Atlas', state='ACTIVE',
                     root_paths=())


def a_mission(project_id):
    return E.Mission(id=ids.new_id('mission'), workspace_id=WS, objective='an objective',
                     state='CREATED', title='Ship the graph', project_id=project_id)


def a_plan(mission_id):
    return E.Plan(id=ids.new_id('plan'), mission_id=mission_id, plan_version=1, state='APPROVED')


def a_task(plan_id, mission_id, key, **over):
    return E.Task(id=ids.new_id('task'), plan_id=plan_id, mission_id=mission_id, key=key,
                  title='Task ' + key, kind='code_change', **over)


def a_route_decision(**over):
    over.setdefault('subject', Ref('task', ids.new_id('task')))
    over.setdefault('purpose', 'planner')
    over.setdefault('decided_by', 'router')
    return E.RouteDecision(id=ids.new_id('route_decision'), **over)


# --- public.py: what the projection lets through ---------------------------------

def test_a_home_path_under_a_nested_key_is_projected_while_a_nested_value_is(homes):
    # the scalar arm already scrubs values at depth; this pins that a nested dict
    # value is projected too, so the key-side defect below is the only gap.
    got = public.public_event(envelope('x.unknown', {'a': {'b': 'x ' + HOME}}), homes)
    assert got['payload'] == {'a': {'b': 'x its home'}}


def test_a_deep_non_authored_payload_projects_without_the_interpreter_limit(homes):
    # public.py:10-20 is an explicit stack: nesting depth is not bounded by the
    # recursion limit, as the comment at public.py:8 promises.
    got = public.public_event(envelope('x.unknown', {'p': nest(5000, HOME)}), homes)
    assert unnest(got['payload']['p'], 5000) == 'its home'


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/application/public.py:16 dict.fromkeys(v) copies a dict's keys raw, so a "
    "registered home written as a key reaches the public view unscrubbed (the key is never "
    "passed to scrub_text; homes.py:221 public_value does the same)"))
def test_a_registered_home_written_as_a_key_is_scrubbed_like_a_value(homes):
    got = public.public_event(envelope('x.unknown', {HOME + '/notes': 'v'}), homes)['payload']
    assert all(HOME not in k and KEY not in k for k in got)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/application/public.py:14 deepcopy(v) recurses per level, so an authored "
    "value nested 600 levels deep raises RecursionError (the probe depth; a shallower stored "
    "value can hit it too), against the depth-safe promise at public.py:8"))
def test_a_deep_authored_value_is_copied_without_the_interpreter_limit(homes):
    got = public.public_event(envelope('mission.created', {'title': nest(600, 'x')}), homes)
    assert unnest(got['payload']['title'], 600) == 'x'


# --- graph.py: a persisted body whose list fields hold the wrong type ------------

@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/application/graph.py:162 `for k in e.depends_on` iterates a string "
    "character by character, so the task 't1' holds an edge to the task keyed 't' that it "
    "never named (a dependency field of the wrong type is read as keys)"))
def test_a_task_whose_dependencies_are_a_string_names_no_other_task(db, actor):
    prj = a_project()
    mid = a_mission(prj.id)
    plan = a_plan(mid.id)
    t1 = a_task(plan.id, mid.id, 't1', depends_on='t')
    t = a_task(plan.id, mid.id, 't')
    put(db, actor, prj, mid, plan, t1, t)
    deps = [e for e in held(db, 'task', t1) if e['field'] == 'Task.depends_on']
    assert deps == []


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/application/graph.py:285 `list(attrs['fallback_from'] or ())` raises "
    "TypeError on a persisted non-iterable value, so the route decision's node cannot be "
    "drawn and the graph view fails"))
def test_a_route_decision_whose_fallback_is_not_a_list_still_has_a_node():
    row = SimpleNamespace(entity=a_route_decision(fallback_from=5))
    n = G.node_of('route_decision', row)
    assert n['kind'] == 'route_decision' and n['attrs']['fallback_from'] == []


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/application/graph.py:286-287 `for c in (e.candidates or ())` raises "
    "TypeError on a persisted non-iterable value, so the route decision's node cannot be "
    "drawn and the graph view fails"))
def test_a_route_decision_whose_candidates_are_not_a_list_still_has_a_node():
    row = SimpleNamespace(entity=a_route_decision(candidates=True))
    n = G.node_of('route_decision', row)
    assert n['kind'] == 'route_decision' and n['attrs']['eliminated'] == 0


def test_a_route_decision_with_no_fallback_or_candidates_still_has_a_node():
    row = SimpleNamespace(entity=a_route_decision())
    n = G.node_of('route_decision', row)
    assert n['attrs']['fallback_from'] == [] and n['attrs']['eliminated'] == 0
