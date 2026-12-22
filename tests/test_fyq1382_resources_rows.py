"""fyq1382 (triage r67 T-2697 F3/F5/F6, T-2700 F2/F4): a failed homes read is retried for the
next account of the batch; a probe detail that is not a str gets the fixed reason; an own
call's why_not is scrubbed with the bound homes; a free-text note is cut to 300 characters;
an own default home in a model note is scrubbed (pin)."""
import os
from types import SimpleNamespace

from archeus.core import ports
from archeus.core.application import calls, resources as R
from archeus.core.homes import Homes
from v1.conftest import archeus_home  # noqa: F401
from v1.integration.conftest import db  # noqa: F401
from v1.integration.test_routing import Rig
from v1.integration.test_t144_leak_sweep import HomeCaller

HOME = 'D:/srv/accounts/q' if os.name == 'nt' else '/srv/accounts/q'


class _Adapter:
    id = 'h'

    def capabilities(self, ref=None):
        return SimpleNamespace(models=[], models_note=f'login under {HOME}', usage_measures=[])


def test_a_failed_homes_read_is_retried_for_the_next_account(monkeypatch):
    state = {'reads': 0}

    def flaky_homes(conn, live):
        state['reads'] += 1
        if state['reads'] == 1:
            raise RuntimeError('database is locked')
        return Homes([HOME], shorts=lambda _: None, platform='win32', path_flavour='windows')

    monkeypatch.setattr(R, 'bound_homes', flaky_homes)
    accounts = [{'id': 'a1', 'ref': 'a1', 'home_ref': None, 'harness': 'h'},
                {'id': 'a2', 'ref': 'a2', 'home_ref': None, 'harness': 'h'}]

    R._account_offers(accounts, [_Adapter()], [{'id': 'h', 'installed': True}], conn=object())

    assert HOME not in accounts[1]['models_note']


def test_a_non_str_probe_detail_gets_the_fixed_reason():
    tx = SimpleNamespace(conn=None, live=(None, []))

    assert R._probe_reason(tx, {'ok': False, 'detail': 5}) == 'the adapter probed the login'
    assert R._probe_reason(tx, {'ok': False, 'detail': ''}) == 'the adapter probed the login'


def test_a_long_note_is_cut_to_the_note_length():
    assert len(R._note_text('x' * 5000, None, (None, []))) <= 300


class _WhyBoom(HomeCaller):
    def why_not(self, ref=None):
        return f'blocked under {HOME}'


def test_an_own_call_why_not_is_scrubbed_with_the_bound_homes(db):
    r = Rig(db)
    caller = _WhyBoom(HOME, harness_id='whybang')
    r.do(calls.decide_provider_terms, who=r.user, harness_id=caller.id, headless='permitted')
    with db.read() as conn:
        _req, snap, _ = R.call_snapshot(
            conn, callers=[caller], feed=r.feed, preference=ports.OwnCallPreference(),
            purpose='brain', schema=None, project_id=None, min_tier=None)
    mine = [a for a in snap['accounts'] if a['harness'] == caller.id]
    assert mine and mine[0]['why_not'] and HOME not in mine[0]['why_not']


class _NoteHome(HomeCaller):
    def capabilities(self, ref=None):
        if ref is None:
            return super().capabilities(ref)
        return SimpleNamespace(models=['m1'], models_note=f'login under {HOME}', usage_measures=[])


def test_an_own_default_home_in_a_model_note_is_scrubbed(db):
    r = Rig(db)
    caller = _NoteHome(HOME, harness_id='notehome')
    r.do(calls.decide_provider_terms, who=r.user, harness_id=caller.id, headless='permitted')
    with db.read() as conn:
        _req, snap, _ = R.call_snapshot(
            conn, callers=[caller], feed=r.feed, preference=ports.OwnCallPreference(),
            purpose='brain', schema=None, project_id=None, min_tier=None)
    mine = [a for a in snap['accounts'] if a['harness'] == caller.id]
    assert mine and HOME not in mine[0]['models_note']
