"""archeus/api/routes.py: every row of the P21 route table (ROUTES) swept with hostile input
over the real HTTP server (TempCore, one per module, on a tmp ARCHEUS_HOME).

Each POST or PUT route gets its schema's required fields filled with a valid default,
then one field at a time carries a hostile value: JSON null, [], "", 0, true, {}, {"x":1},
a 5000-deep list, a 3 MiB string, NUL / lone surrogate / bidi / zero-width text, -1,
2**63, NaN and a boolean in integer fields. Each {id} route also gets wrong-kind, unknown,
NUL, traversal and over-long path values. Each GET gets hostile query values. Long-lived
SSE streams are excluded (they never end).

Asserted for every case: no 5xx; no traceback, the token, the home path or a key shape in
the body; a 4xx answer is the typed error shape; a hostile non-text value is refused
(2xx only for the empty bodies a route accepts); answered within a generous bound; and
/v1/health still answers 200 afterwards.
"""

import json
import re
import time

import pytest

from archeus.api import routes
from archeus.infra import folders
from v1.judge.http import TempCore, request

MB3 = 3 << 20
LIMIT_S = 10
HEALTH_S = 60
STREAMS = ('/v1/events/stream', '/v1/executions/{id}/stream')
EMPTY_CASES = ('null', 'emptyobj')
KEY_SHAPE = re.compile('sk-' + '[A-Za-z0-9_-]{8,}')
PATH_VALUES = {'nope': 'nope', 'wrongkind': 'dvc_' + 'A' * 26, 'nul': '%00',
               'traversal': '%2e%2e%2f%2e%2e', 'long': 'x' * 300}
HOSTILE_TEXT = {'nul': '\x00', 'surrogate': '\ud800', 'bidi': '‮', 'zwsp': '​'}
HOSTILE_INT = {'-1': '-1', '2**63': str(2 ** 63), 'NaN': 'NaN', 'bool': 'true'}
QUERIES = ('limit=-1', 'limit=' + str(2 ** 63), 'limit=NaN', 'after=-1',
           'after=' + str(2 ** 63), 'state=%00', 'cursor=%E2%80%AE', 'limit=1e3')
STATIC = ('/', '/assets/*', '/sw.js', '/manifest.webmanifest')
PATH_FIELDS = {'SessionList': ('sessions', 'cwd'), 'EventPage': ('events', 'payload', 'workdir')}


def _default(prop):
    if prop.get('enum'):
        return prop['enum'][0]
    return {'string': 'nope', 'integer': 1, 'boolean': False, 'array': [],
            'object': {}}.get(prop.get('type'), 'nope')


def _cases(route):
    """[(case id, path, raw body bytes or None)] for one route. Path values replace {id};
    every other case uses the path with 'nope' in it."""
    base_path = route.path.replace('{id}', 'nope')
    out = []
    schema = route.request_schema or {}
    props = schema.get('properties', {})
    required = schema.get('required', [])
    base = {r: _default(props.get(r, {})) for r in required}

    def body_for(extra):
        return json.dumps({**base, **extra}).encode()

    if route.method == 'GET':
        out += [('q:' + q, base_path + '?' + q, None) for q in QUERIES]
        out.append(('bodyless', base_path, None))
    else:
        for name, raw in [('null', b'null'), ('list', b'[]'), ('emptystr', b'""'),
                          ('zero', b'0'), ('true', b'true'), ('emptyobj', b'{}'),
                          ('extra', b'{"x": 1}'), ('deep', b'[' * 5000 + b']' * 5000)]:
            out.append((name, base_path, raw))
        strings = [p for p, s in props.items() if s.get('type') == 'string']
        for p, s in props.items():
            if s.get('type') == 'string':
                if p == strings[0]:
                    out.append(('big:' + p, base_path, body_for({p: 'a' * MB3})))
                for name, value in HOSTILE_TEXT.items():
                    out.append(('%s:%s' % (name, p), base_path, body_for({p: value})))
            if s.get('type') == 'integer':
                for name, raw in HOSTILE_INT.items():
                    parts = ['"%s": %s' % (p, raw)]
                    parts += ['"%s": %s' % (k, json.dumps(v)) for k, v in base.items() if k != p]
                    out.append(('%s:%s' % (name, p), base_path,
                                ('{' + ', '.join(parts) + '}').encode()))
    if '{id}' in route.path:
        for name, value in PATH_VALUES.items():
            out.append(('path:' + name, route.path.replace('{id}', value),
                        None if route.method == 'GET' else body_for({})))
    return out


def _route_rows():
    rows = []
    for r in routes.ROUTES:
        if r.path in STREAMS:
            continue
        for case, path, raw in _cases(r):
            rows.append(pytest.param(r, case, path, raw,
                                     id='%s %s::%s' % (r.method, r.path, case)))
    return rows


@pytest.fixture(scope='module')
def core(tmp_path_factory):
    home = tmp_path_factory.mktemp('fuzz') / 'archeus-home'
    mp = pytest.MonkeyPatch()
    mp.setenv('ARCHEUS_HOME', str(home))
    mp.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    # `GET /v1/folders` with no text names the home folder and the drives: pinned, never the real ones
    for var in ('HOME', 'USERPROFILE'):
        mp.setenv(var, str(home.parent))
    mp.setattr(folders, 'drive_roots', lambda *a: [])
    server = TempCore(home).start()
    yield server
    server.stop()
    mp.undo()


def _without_path_fields(route, status, text):
    """*text* without the path an answer is documented to carry: an execution's work folder,
    which is below Archeus's own home. A refusal carries none."""
    where = PATH_FIELDS.get(route.response_schema)
    if where is None or status >= 400:
        return text
    body = json.loads(text)
    rows, *keys, last = where
    for row in body[rows]:
        for key in keys:
            row = row.get(key) or {}
        row.pop(last, None)
    return json.dumps(body)


def _leaks(text, core):
    plain = text.replace('\\\\', '/')       # JSON doubles a Windows separator
    return ('Traceback' in text or core.home.replace('\\', '/') in plain
            or core.home in text or core.token in text
            or KEY_SHAPE.search(text) is not None)


@pytest.mark.parametrize('route,case,path,raw', _route_rows())
def test_a_hostile_request_is_refused_typed_and_the_server_still_answers(core, route, case,
                                                                         path, raw):
    start = time.monotonic()
    r = request(core.base_url, route.method, path, token=core.token, raw=raw,
                timeout=LIMIT_S)
    elapsed = time.monotonic() - start
    text = r.body.decode('utf-8', 'replace')
    assert r.status < 500, '%d on %s %s (%s)' % (r.status, route.method, path, case)
    # twice: `request` connects again when Windows drops the first connect for the whole limit
    assert elapsed < 2 * LIMIT_S, '%.1fs on %s %s' % (elapsed, route.method, path)
    assert not _leaks(_without_path_fields(route, r.status, text), core), 'leak in the answer to %s %s (%s)' % (route.method, path, case)
    if r.status >= 400 and route.path not in STATIC:
        body = json.loads(text)
        assert isinstance(body, dict) and isinstance(body.get('error'), str)
        assert isinstance(body.get('detail'), dict)
    required = (route.request_schema or {}).get('required', [])
    text_case = case.split(':')[0] in ('nul', 'surrogate', 'bidi', 'zwsp', 'big')
    if route.method != 'GET' and r.status < 300 and not text_case:
        assert case in EMPTY_CASES and not required, (
            'accepted a hostile body with %d: %s %s (%s)' % (r.status, route.method, path, case))
    # the check is that health still answers 200, not how fast: a loaded machine can keep the
    # server busy past the 10 s per-request bound for a moment
    health = request(core.base_url, 'GET', '/v1/health', token=core.token, timeout=HEALTH_S)
    assert health.status == 200, 'health after %s %s (%s): %d' % (route.method, path, case,
                                                                 health.status)
