"""GET /v1/models: the catalogue and the offers, separate (ADR-0036 §7), each offer
with the first rung it fails, built from what is already held: no network, no
process, no credential read."""

import json
import os
import subprocess
import time
import urllib.request

import pytest

from archeus.core import engine, ports, runtime
from archeus.harnesses.calls import tool_name
from archeus.harnesses.fake import FakeCaller, FakeHarness
from claude_sessions import config, pi, quota, usage
from v1.judge.http import TempCore


def _core(home, **caller):
    return TempCore(home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[FakeHarness()],
        callers=[FakeCaller(**caller)])).start()


@pytest.fixture
def core(archeus_home):
    tc = _core(archeus_home)
    yield tc
    tc.stop(kill=True)


def _account(tc, harness='fake', label='Work', home=None):
    body = {'harness_id': harness, 'label': label, 'auth_kind': 'api_key',
            'idempotency_key': 'acc-%s-%f' % (label, time.time())}
    if home:
        body['home_ref'] = home
    r = tc.http('POST', '/v1/accounts', body=body)
    assert r.status == 200, r.body
    return r.json()


def _models(tc):
    r = tc.http('GET', '/v1/models')
    assert r.status == 200, r.body
    return r.json()


def _offers(tc, account_id):
    return [o for o in _models(tc)['offers'] if o['account_id'] == account_id]


def test_catalogue_and_offers_are_separate_and_no_account_offers_nothing(core):
    got = _models(core)
    assert [c['id'] for c in got['catalogue'] if c['harness_id'] == 'fake'] == ['fake-model']
    assert got['offers'] == []
    assert any('No account is added' in n for t in got['tools'] if t['harness_id'] == 'fake'
               for n in t['notes'])
    assert {'harness_id': 'fake', 'installed': True} == {
        k: v for k, v in next(t for t in got['tools'] if t['harness_id'] == 'fake').items()
        if k in ('harness_id', 'installed')}


def test_a_tool_is_named_for_a_person_and_one_archeus_cannot_run_asks_for_no_account(core):
    tools = {t['harness_id']: t for t in _models(core)['tools']}
    assert tools['codex']['name'] == 'Codex'
    assert tools['codex']['notes'] == [
        'Archeus cannot run work with Codex yet; its models are listed for reference.']
    assert tool_name('claude_code') == 'Claude Code'


def test_an_account_that_can_run_is_available_and_unproven(core):
    acc = _account(core)
    [offer] = _offers(core, acc['id'])
    assert (offer['model_id'], offer['state'], offer['served_at'], offer['account_label']) == (
        'fake-model', 'AVAILABLE', None, 'Work')


def test_a_disabled_account_is_disabled(core):
    acc = _account(core)
    r = core.http('POST', '/v1/accounts/%s/state' % acc['id'],
                  body={'enabled': False, 'idempotency_key': 'off-1'})
    assert r.status == 200, r.body
    [offer] = _offers(core, acc['id'])
    assert offer['state'] == 'DISABLED' and offer['reason']


def test_a_login_that_was_not_found_needs_sign_in(archeus_home):
    tc = _core(archeus_home, id='other', auth_ok=False)    # 'fake' is probed on the executor first
    try:
        acc = _account(tc, harness='other')
        [offer] = _offers(tc, acc['id'])
        assert offer['state'] == 'AUTH_REQUIRED' and offer['reason']
    finally:
        tc.stop(kill=True)


def test_a_tool_that_is_not_installed_is_unsupported(archeus_home):
    tc = _core(archeus_home, id='other', installed=False)
    try:
        acc = _account(tc, harness='other')
        [offer] = _offers(tc, acc['id'])
        assert offer['state'] == 'HARNESS_UNSUPPORTED' and 'not installed' in offer['reason']
    finally:
        tc.stop(kill=True)


def test_without_a_cache_the_bundled_table_answers_and_says_so(archeus_home, tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'config_dir', str(tmp_path / 'empty'))
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[FakeHarness()])).start()
    try:
        rows = [c for c in _models(tc)['catalogue'] if c['harness_id'] == 'claude_code']
        assert {r['id'] for r in rows} == set(filter(None, config.MODELS))
        assert {(r['source'], r['observed_at']) for r in rows} == {('bundled', None)}
    finally:
        tc.stop(kill=True)


def test_the_read_starts_nothing_reads_no_login_and_names_no_home(archeus_home, tmp_path,
                                                                   monkeypatch):
    home = tmp_path / 'private-login-home'
    home.mkdir()
    (home / 'auth.json').write_text(json.dumps({'key': 'sk-not-to-be-shown'}), encoding='utf-8')
    shim = tmp_path / 'pi-shim'
    shim.write_text('', encoding='utf-8')
    from claude_sessions import harnesses
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: str(shim))
    monkeypatch.setattr(harnesses, 'home_dir', lambda hid=None, *a: str(home))
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[FakeHarness()])).start()
    try:
        _account(tc, harness='pi', label='Home rig', home=str(home))

        def refuse(*a, **k):
            raise AssertionError('GET /v1/models did something it must not')
        with monkeypatch.context() as m:
            m.setattr(subprocess, 'Popen', refuse)
            m.setattr(usage, '_creds', refuse)
            m.setattr(usage, '_read_token', refuse)
            m.setattr(quota, 'reason', refuse)
            m.setattr(pi, '_list_models', refuse)
            # the test's own client is urllib too: only Core's catalogue fetch is barred
            from claude_sessions import models
            m.setattr(models, 'fetch', refuse)
            r = tc.http('GET', '/v1/models')
        assert r.status == 200, r.body
        body = r.body.decode() if isinstance(r.body, bytes) else str(r.body)
        for secret in ('private-login-home', 'sk-not-to-be-shown'):
            assert secret not in body
        got = r.json()
        assert [o for o in got['offers'] if o['harness_id'] == 'pi'] == []
        assert any('not yet asked' in n for t in got['tools'] if t['harness_id'] == 'pi'
                   for n in t['notes'])
        # once discovery has run (the router's own snapshot does), its answer is offered
        monkeypatch.setattr(pi, '_list_models', lambda exe, h: (True, [('self', 'qwen')], ''))
        pi.configured(str(home))
        got = tc.http('GET', '/v1/models').json()
        assert [o['model_id'] for o in got['offers'] if o['harness_id'] == 'pi'] == ['self/qwen']
        assert any('no mission runs on it' in n for t in got['tools'] if t['harness_id'] == 'pi'
                   for n in t['notes'])
    finally:
        tc.stop(kill=True)
