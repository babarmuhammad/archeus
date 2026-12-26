"""T-1532: the TypeScript renderer of tools/gen_api_docs.py (lines 125-245).

Each test names the source branch whose removal or inversion it catches. The
route table, schemas and states are plain fakes, so the real archeus package is
never imported and no generated file is read or written.
"""

import importlib.util
import os
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
STREAM = '/v1/events/stream'


@pytest.fixture
def tool():
    spec = importlib.util.spec_from_file_location(
        'gen_api_docs_t1532', os.path.join(ROOT, 'tools', 'gen_api_docs.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _handler(name):
    def fn():
        pass
    fn.__name__ = name
    return fn


def _route(method, path, name, request_schema=None, response='Thing'):
    return types.SimpleNamespace(method=method, path=path, handler=_handler(name),
                                 request_schema=request_schema, response_schema=response)


def _fake_v1(monkeypatch, tool, routes, query=None, types_=None):
    fake_routes = types.SimpleNamespace(ROUTES=routes, QUERY=query or {}, STREAM=STREAM)
    schemas = types.SimpleNamespace(TYPES=types_ or {},
                                    entities=types.SimpleNamespace(TASK_KINDS=['plan']))
    auth = types.SimpleNamespace(SCOPES=['read'])
    engine = types.SimpleNamespace(SETTLED=['done'])
    states = types.SimpleNamespace(states=lambda kind: ['queued', 'done'])
    monkeypatch.setattr(tool, '_v1',
                        lambda: (auth, fake_routes, schemas, engine, states))


def _render(monkeypatch, tool, routes, **kw):
    _fake_v1(monkeypatch, tool, routes, **kw)
    return tool.render_v1_client()


def test_get_with_id_and_no_query_builds_a_path_builder(monkeypatch, tool):
    """Branch gen_api_docs.py:216-217 (the `{id}` split) and the GET api entry
    that calls paths.<camel>(id) (:227-231)."""
    text = _render(monkeypatch, tool, [_route('GET', '/v1/x/{id}', 'get_x', response='X')])
    assert "  getX: (id: string) => '/v1/x/' + seg(id)," in text
    assert "  getX: (send: Send, id: string) =>\n    send<X>('GET', paths.getX(id))," in text


def test_non_get_without_request_schema_sends_no_body(monkeypatch, tool):
    """Branch gen_api_docs.py:232-241 with request_schema None: the call is
    send<Resp>(method, path) and no Request interface is emitted."""
    text = _render(monkeypatch, tool, [_route('POST', '/v1/y', 'do_y', response='Y')])
    assert "  doY: (send: Send) =>\n    send<Y>('POST', '/v1/y')," in text
    assert 'DoYRequest' not in text


def test_stream_route_is_left_out_of_paths_and_api(monkeypatch, tool):
    """Exclusions gen_api_docs.py:221-223 (paths) and :200-202 (api). A GET on any
    other path must still be in paths."""
    text = _render(monkeypatch, tool, [
        _route('GET', STREAM, 'stream_events'),
        _route('GET', '/v1/tasks', 'list_tasks'),
    ])
    assert 'streamEvents' not in text
    assert "  listTasks: () => '/v1/tasks'," in text
    assert "STREAM_PATH = '%s';" % STREAM in text


def test_request_schema_emits_interface_and_body_parameter(monkeypatch, tool):
    """Branch gen_api_docs.py:179-180 and the body argument at :239-241."""
    schema = {'type': 'object', 'properties': {'title': {'type': 'string'}},
              'required': ['title']}
    text = _render(monkeypatch, tool, [
        _route('POST', '/v1/missions', 'create_mission_x', request_schema=schema,
               response='Mission')])
    assert 'export interface CreateMissionXRequest {\n  title: string;\n}' in text
    assert ("  createMissionX: (send: Send, body: CreateMissionXRequest) =>\n"
            "    send<Mission>('POST', '/v1/missions', body),") in text


def test_query_type_keyed_by_route_wins_over_the_bare_name(monkeypatch, tool):
    """Lookup gen_api_docs.py:209-212: (path, name) is tried before the bare name,
    so `state` on /v1/knowledge is KnowledgeItem and on /v1/missions is Mission."""
    text = _render(monkeypatch, tool, [
        _route('GET', '/v1/knowledge', 'list_knowledge', response='KnowledgeList'),
        _route('GET', '/v1/missions', 'list_missions', response='MissionList'),
    ], query={'/v1/knowledge': ['state'], '/v1/missions': ['state']})
    assert "state?: KnowledgeItem['state']" in text
    assert "state?: Mission['state']" in text
    assert ("  listMissions: (query: { state?: Mission['state'] } = {}) => "
            "'/v1/missions' + qs(query),") in text


def test_query_name_with_no_known_type_raises(monkeypatch, tool):
    """Branch gen_api_docs.py:212 with no entry in QUERY_TYPES: a KeyError, not a
    silent `any`."""
    with pytest.raises(KeyError):
        _render(monkeypatch, tool, [_route('GET', '/v1/tasks', 'list_tasks')],
                query={'/v1/tasks': ['zz_unknown']})


@pytest.mark.parametrize('schema, expected', [
    ({'type': 'array', 'items': {'type': 'string', 'enum': ['a', 'b']}}, "Array<'a' | 'b'>"),
    ({'type': 'array', 'items': {'type': 'string'}}, 'string[]'),
    ({'type': 'array', 'items': {'type': 'string', 'nullable': True}}, 'Array<string | null>'),
], ids=['union-item', 'plain-item', 'nullable-item'])
def test_array_wraps_only_a_union_item(tool, schema, expected):
    """Branch gen_api_docs.py:117: an item with `|` renders Array<...>, a plain item X[]."""
    assert tool._ts(schema, '  ') == expected


@pytest.mark.parametrize('schema, expected', [
    ({'type': 'string', 'enum': ['a', 'b']}, "'a' | 'b'"),
    ({'type': 'string'}, 'string'),
    ({'type': 'string', 'nullable': True}, 'string | null'),
    ({'type': 'mystery'}, 'Record<string, unknown>'),
], ids=['enum', 'string', 'nullable', 'no-properties'])
def test_scalar_and_fallback_rendering(tool, schema, expected):
    """Branches gen_api_docs.py:106-122: quoted union for enum, ` | null` for nullable,
    Record<string, unknown> when there are no properties and the type is unknown."""
    assert tool._ts(schema, '') == expected


def test_optional_marks_open_index_and_closing_brace(tool):
    """_ts_object gen_api_docs.py:129-134: a property not in `required` gets `?`,
    `open` appends the index signature at member indent, and the closing brace is
    one level out. The nested object checks the brace again one level deeper."""
    schema = {'type': 'object', 'required': ['id'], 'open': True,
              'properties': {'id': {'type': 'string'}, 'count': {'type': 'integer'}}}
    assert tool._ts_object(schema, '  ') == (
        '{\n  id: string;\n  count?: number;\n  [field: string]: unknown;\n}')
    nested = {'type': 'object', 'required': ['inner'],
              'properties': {'inner': {'type': 'object', 'required': ['a'],
                                       'properties': {'a': {'type': 'boolean'}}}}}
    assert tool._ts_object(nested, '  ') == '{\n  inner: {\n    a: boolean;\n  };\n}'


def test_request_name_and_api_route_filter(tool):
    """_request_name gen_api_docs.py:138-139 and _api_routes gen_api_docs.py:142-143:
    only paths under /v1/ are kept."""
    assert tool._request_name(_route('POST', '/v1/a', 'create_mission_x')) == \
        'CreateMissionXRequest'
    routes = types.SimpleNamespace(ROUTES=[_route('GET', '/v1/a', 'a'),
                                           _route('GET', '/gui/b', 'b')])
    assert [r.path for r in tool._api_routes(routes)] == ['/v1/a']


def test_types_sorted_by_name_with_description_comment(monkeypatch, tool):
    """Branch gen_api_docs.py:173-176: interfaces in sorted name order, and a
    `description` becomes a /** */ line directly above its interface."""
    types_ = {
        'Zeta': {'type': 'object', 'properties': {}},
        'Alpha': {'type': 'object', 'description': 'A thing', 'required': ['k'],
                  'properties': {'k': {'type': 'string'}}},
    }
    text = _render(monkeypatch, tool, [], types_=types_)
    assert text.index('export interface Alpha') < text.index('export interface Zeta')
    assert '/** A thing */\nexport interface Alpha {' in text


def _latest_route(monkeypatch, tool):
    routes = [_route('GET', '/v1/route-decisions', 'list_route_decisions', response='L')]
    query = {'/v1/route-decisions': ('source', 'purpose', 'latest')}
    _fake_v1(monkeypatch, tool, routes, query=query)
    return tool


def test_latest_query_is_a_boolean_flag_in_ts_and_python(monkeypatch, tool):
    """Owner answer 402 (23 Nov): `latest` is a flag. TS takes a boolean and sends
    latest=1 only when true; the Python builder does the same, so absent sends nothing."""
    _latest_route(monkeypatch, tool)
    ts = tool.render_v1_client()
    assert 'latest?: boolean' in ts
    assert "latest: query.latest ? '1' : undefined" in ts
    py = tool.render_v1_py_client()
    assert 'def list_route_decisions(*, source=None, purpose=None, latest=None):' in py
    ns = {}
    exec(py, ns)
    assert ns['endpoints'].list_route_decisions(latest=True) == '/v1/route-decisions?latest=1'
    assert ns['endpoints'].list_route_decisions() == '/v1/route-decisions'
