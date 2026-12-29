"""A hand-edited failover_models string is one model at every reader (T-1836)."""

import pytest

from claude_sessions import config as _c
from claude_sessions import failover
from claude_sessions import ui


@pytest.fixture(autouse=True)
def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))


def _prof(**over):
    prof = {'id': 'p1', 'name': 'Prof', 'port': 20130, 'api_key': 'k',
            'base_url': 'http://upstream', 'model': 'm', 'failover_models': 'fallback'}
    prof.update(over)
    return prof


def test_provider_env_routes_through_proxy_for_a_string_value():
    env = _c.provider_env(_prof())
    assert env['ANTHROPIC_BASE_URL'] == 'http://127.0.0.1:20130'


def test_candidates_treat_a_string_as_one_model():
    assert failover.candidates('main', {'failover_models': 'fallback'}) == ['main', 'fallback']


def test_enabled_treats_a_string_as_one_model():
    assert failover.enabled({'failover_models': 'fallback'}) is True
    assert failover.enabled({'failover_models': '  '}) is False


def test_failover_label_counts_a_string_as_one_model():
    s = {'providers': [_prof()], 'provider_active': 'p1'}
    assert ui._failover_label(s).startswith('1 fallback on :20130')


def test_failover_menu_lists_a_string_as_one_model(monkeypatch):
    s = {'providers': [_prof()], 'provider_active': 'p1'}
    shown = []
    monkeypatch.setattr(ui, 'load_settings', lambda: s)
    monkeypatch.setattr(ui, 'menu', lambda items, title, **kw: shown.append(items) or 'back')
    monkeypatch.setattr(failover, 'is_ready', lambda prof, timeout=2: False)
    ui._failover_menu()
    assert shown[0][0][0].startswith('Fallback models :  fallback')
