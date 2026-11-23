"""fyq206 probes (Q377): POST /v1/accounts/{id}/state and POST /v1/provider-terms/{id}
take an optional `expected_version`, and the handler passes it to the command.

Schema and handler calls only, no server. Each probe states the correct behaviour
and is strict xfail until the route accepts the field.
"""
import contextlib
import json
import types

import pytest

from archeus.api import routes, schemas, server
from archeus.core.domain import entities


class _Req:
    def __init__(self, body, params):
        self.body = body
        self.params = params
        self.calls = []
        self.api = types.SimpleNamespace(
            db=types.SimpleNamespace(read=lambda: contextlib.nullcontext(None)),
            resources=types.SimpleNamespace(probe=lambda *a: None))

    def run(self, fn, kw):
        self.calls.append(kw)
        return {}


@pytest.fixture
def account(monkeypatch):
    monkeypatch.setattr(routes.queries, 'get_account',
                        lambda conn, account_id: {'harness_id': 'h', 'home_ref': None})


@pytest.mark.xfail(strict=True, reason="the ACCOUNT_STATE schema refuses expected_version as not a known field")
def test_fyq206_account_state_schema_accepts_expected_version():
    schemas.validate({'enabled': False, 'idempotency_key': 'key-1', 'expected_version': 2},
                     schemas.ACCOUNT_STATE)


@pytest.mark.xfail(strict=True, reason="the PROVIDER_TERMS schema refuses expected_version as not a known field")
def test_fyq206_provider_terms_schema_accepts_expected_version():
    schemas.validate({'headless': entities.TERMS[0], 'idempotency_key': 'key-1',
                      'expected_version': 2}, schemas.PROVIDER_TERMS)


@pytest.mark.xfail(strict=True, reason="set_account_state does not pass expected_version to resources.set_account_enabled, so a stale version is never checked")
def test_fyq206_account_state_handler_passes_expected_version(account):
    req = _Req({'enabled': False, 'expected_version': 2}, {'id': 'acc_1'})
    routes.set_account_state(req)
    assert req.calls[0].get('expected_version') == 2


@pytest.mark.xfail(strict=True, reason="decide_provider_terms does not pass expected_version to own_calls.decide_provider_terms, so a stale version is never checked")
def test_fyq206_provider_terms_handler_passes_expected_version():
    req = _Req({'headless': entities.TERMS[0], 'expected_version': 2}, {'id': 'h'})
    routes.decide_provider_terms(req)
    assert req.calls[0].get('expected_version') == 2
