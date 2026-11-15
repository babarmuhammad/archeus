"""T-2147 · wrong-typed and hostile request bodies on POST routes (P20 probe card, round 47).

Probes, each with its file:line and status (FIXED / pass / xfail = open defect):

  routes.py:433   preview_context compares a string limit_tokens with `< 1` (TypeError).
                  Reachable only in-process: server._body runs CONTEXT_PREVIEW first
                  (schemas.py:1075) and refuses it with a 400. xfail.
  routes.py:510   import_meeting: a path that is not a file is refused by read_notes
                  with a ValueError whose text repeats the request path (ingest.py:28);
                  translate() returns that text in the 400 body. A secret-shaped path
                  reaches the response. xfail.
  pass            routes.py:503-507 record_feedback with promote.text = null (schemas.py:1106-1109
                  allows it; knowledge.py:229-237 then passes None on). The writer either
                  refuses with ValueError (400) or stores a str; never a 500 in the probe.
  pass            schemas.py:1075-1083: a boolean limit_tokens is refused (shapes.py:37-38).
  pass            shapes.py:71-72: a NaN inside an open object is refused (_text).
  pass            schemas.py:1075-1083: a 2**70 integer is refused by the 64-bit check (shapes.py:45).
  pass            schemas.py:1075-1083: a float in an integer field (10.0) is refused.
  pass            schemas.py:1075-1083: a string where the open selector object belongs is refused.
  pass            routes.py:824-833: a decision and a confirmation together answer ValueError,
                  which translate() maps to 400 (no run is called).
  pass            routes.py:421 ack_digest: an integer up_to_seq is forwarded as is.
  pass            entities.py:519-543 check_constraint refuses a require_layering with one layer.

Grepped first: test_gaps27_api_routes_a.py (preview zero/negative limit, unexpected
exception, digest ack without a key), test_gaps3_api_routes_b.py (preview null-dropping),
test_gaps27_app_knowledge_a.py (feedback scopes), test_gaps27_core_context_planning_b.py
(the 64-bit limit), test_api_errors.py (translate table). Those are not repeated here.

In-process only: the handlers, schemas.validate and the real writer over the test's own
home (archeus_home, a tmp directory). No socket, no subprocess, no network, no real home.
"""

from types import SimpleNamespace

import pytest

from archeus.api import auth, routes, schemas, server
from archeus.core.application import knowledge as K
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

USER = Ref('user_device', ids.new_id('principal'))
SUBJECT = {'kind': 'mission', 'id': 'mis_1'}
SECRETISH = 'sk-' + 'ant-' + 'x' * 20


class _Conn:
    def __enter__(self):
        return 'conn'

    def __exit__(self, *exc):
        return False


class _Db:
    def read(self):
        return _Conn()


def req(*, body=None, run=None, db=None):
    api = SimpleNamespace(db=db or _Db(), origin=SimpleNamespace(local_host=lambda h: True),
                          resources=None)
    return SimpleNamespace(
        api=api, query={}, params={'id': 'mis_1'}, body=body, headers={}, peer='127.0.0.1',
        principal={'principal_id': 'usr_1', 'device_id': 'dvc_1', 'origin': 'local',
                   'scopes': list(auth.SCOPES)},
        run=run or (lambda fn, kw, **opts: {'kw': kw}), replayed=False, proven=False)


@pytest.fixture(autouse=True)
def _homes(monkeypatch):
    monkeypatch.setattr(routes, '_read_homes', lambda r, conn: {})


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


def _writer_run(db):
    def run(command, kw, **opts):
        return db.writer.execute(command, dict(kw, actor=USER))
    return run


# ── POST /v1/context/preview (routes.py:430-438, schemas.py:1075) ──

@pytest.mark.xfail(strict=True, reason='routes.py:433 limit_tokens compared before its type '
                   'is checked: a string raises TypeError (HTTP refuses first via schemas.py:1082)')
def test_preview_context_answers_a_string_limit_with_a_4xx_not_a_type_error():
    with pytest.raises(routes.Invalid):
        routes.preview_context(req(body={'subject': SUBJECT, 'limit_tokens': '10'}))


def test_the_schema_refuses_a_boolean_token_limit():
    # bool is excluded from 'integer' (shapes.py:37-38): True would pass `< 1` as False
    with pytest.raises(schemas.Invalid):
        schemas.validate({'subject': SUBJECT, 'limit_tokens': True}, schemas.CONTEXT_PREVIEW)


def test_the_schema_refuses_a_token_limit_past_the_64_bit_range():
    with pytest.raises(schemas.Invalid):
        schemas.validate({'subject': SUBJECT, 'limit_tokens': 2 ** 70}, schemas.CONTEXT_PREVIEW)


def test_the_schema_refuses_a_float_where_an_integer_belongs():
    with pytest.raises(schemas.Invalid):
        schemas.validate({'subject': SUBJECT, 'limit_tokens': 10.0}, schemas.CONTEXT_PREVIEW)


def test_the_schema_refuses_a_nan_inside_an_open_selector():
    # FORGET's selector is an open object: shapes._text checks nested floats
    body = {'selector': {'ids': [float('nan')]}, 'idempotency_key': 'k'}
    with pytest.raises(schemas.Invalid):
        schemas.validate(body, schemas.FORGET)


def test_the_schema_refuses_a_string_where_a_selector_object_belongs():
    with pytest.raises(schemas.Invalid):
        schemas.validate({'selector': 'ids', 'idempotency_key': 'k'}, schemas.FORGET)


# ── POST /v1/missions/{id}/... and /v1/digest/ack ──

def test_digest_ack_forwards_an_integer_sequence_unchanged():
    got = routes.ack_digest(req(body={'up_to_seq': 7}))
    assert got[1]['kw'] == {'up_to_seq': 7}


def test_digest_ack_schema_refuses_a_bool_sequence():
    with pytest.raises(schemas.Invalid):
        schemas.validate({'up_to_seq': True}, schemas.ACK)


def test_a_message_with_both_a_decision_and_a_confirmation_is_a_400_before_any_run():
    body = {'text': 'ok', 'idempotency_key': 'k',
            'decision': {'approval_id': 'apr_1', 'action_hash': 'h'},
            'confirm': {'message_id': 'msg_1'}}
    with pytest.raises(ValueError, match='not both'):
        routes.post_message(req(body=body, run=lambda *a, **k: pytest.fail('ran')))


# ── POST /v1/knowledge/*, /v1/meetings/import, /v1/feedback ──

@pytest.mark.xfail(strict=True, reason='ingest.py:28 repeats the request path in its ValueError; '
                   'routes.py:510-516 and server.translate pass it into the 400 body, so a '
                   'secret-shaped value in a path is echoed')
def test_a_refused_meeting_path_does_not_echo_its_text_into_the_error_body(tmp_path):
    path = str(tmp_path / (SECRETISH + '.md'))          # a missing file: read_notes refuses it
    with pytest.raises(ValueError) as e:
        routes.import_meeting(req(body={'path': path, 'idempotency_key': 'k',
                                        'held_at': '2026-01-02'}))
    _, _, detail, _ = server.translate(e.value)
    assert SECRETISH not in str(detail)


def test_a_meeting_path_that_is_a_directory_is_a_400_not_an_os_error(tmp_path):
    with pytest.raises(ValueError, match='not a file'):
        routes.import_meeting(req(body={'path': str(tmp_path), 'idempotency_key': 'k',
                                        'held_at': '2026-01-02'}))


def test_feedback_with_a_null_promoted_text_is_recorded_or_refused_cleanly(db):
    # knowledge.py:229-237: promote.get('text', '') returns None for an explicit null.
    # Passes if the writer accepts it or refuses with a ValueError (a 400); a TypeError,
    # OverflowError or sqlite error would be a 500.
    body = {'subject': {'kind': 'message', 'id': 'x_1'}, 'signal': 'correction',
            'promote': {'type': 'LESSON', 'title': 'a lesson', 'text': None},
            'idempotency_key': 'k'}
    try:
        routes.record_feedback(req(body=body, run=_writer_run(db)))
    except ValueError:
        return
    with db.read() as c:
        stored = [r.entity for r in rows.where(c, entities.KnowledgeItem)]
    assert all(isinstance(k.text, str) for k in stored)


# ── declare_constraint (world.py:104-115, entities.py:519-530) ──

def test_a_layering_constraint_with_one_layer_is_refused_as_a_value_error():
    with pytest.raises(ValueError, match='at least two layers'):
        entities.check_constraint({'kind': 'require_layering', 'spec': {'layers': ['a']}})
