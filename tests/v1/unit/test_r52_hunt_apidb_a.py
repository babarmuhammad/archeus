"""fyq191 hunt probes for archeus/api (routes, schemas, server body parsing).

POST /v1/missions/{id}/resources: the handler reads `expected_version` and the
command checks it, but the request schema refuses the field, so a client cannot
ask for the optimistic-concurrency check on this route. Pure validator and body
parser calls, no server.
"""

import json

import pytest

from archeus.api import routes, schemas, server


def test_a_mission_resources_schema_accepts_expected_version():
    schemas.validate({'idempotency_key': 'key-1', 'expected_version': 2},
                     schemas.MISSION_RESOURCES)


def test_a_resources_post_keeps_expected_version_through_the_body_parser():
    route, _params = routes.match('POST', '/v1/missions/msn_1/resources')
    raw = json.dumps({'idempotency_key': 'key-1', 'expected_version': 2}).encode('utf-8')
    body = server.Handler._body(None, route, raw)
    assert body.get('expected_version') == 2
