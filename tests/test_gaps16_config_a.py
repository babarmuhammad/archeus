from claude_sessions import config
from claude_sessions import models as _m


ROSTER = [{'id': 'claude-sonnet-5-1', 'label': 'sonnet-5-1'},
          {'id': 'claude-opus-5-5', 'label': 'opus-5-5'},
          {'id': 'claude-opus-5-0', 'label': 'opus-5-0'}]


def _roster(monkeypatch, rows):
    monkeypatch.setattr(_m, 'roster', lambda: rows)


def test_current_model_family_resolve_and_passthrough(monkeypatch):
    _roster(monkeypatch, ROSTER)

    assert config.current_model('claude-opus-5') == 'claude-opus-5-5'
    assert config.current_model('claude-haiku-9') == 'claude-haiku-9'
    assert config.current_model('') == ''
    assert config.current_model(None) is None


def test_current_model_floor_when_roster_empty(monkeypatch):
    _roster(monkeypatch, [])

    assert config.current_model('claude-opus-4-5') == 'claude-opus-5'


def test_current_model_empty_family_guard(monkeypatch):
    _roster(monkeypatch, ROSTER)

    assert config.current_model('123') == '123'


def test_launch_presets_resolves_only_model_keys(monkeypatch):
    _roster(monkeypatch, ROSTER)
    presets = [('A', 'desc a', {'model': 'claude-opus-4-5', 'effort': 'high',
                                'subagent_model': 'claude-sonnet-4-5',
                                'other': 'claude-opus-4-5'}),
               ('B', 'desc b', {'model': 'claude-sonnet-5', 'subagent_model': ''})]
    monkeypatch.setattr(config, 'LAUNCH_PRESETS', presets)
    before = [dict(f) for _n, _d, f in presets]

    out = config.launch_presets()

    assert out[0][2] == {'model': 'claude-opus-5-5', 'effort': 'high',
                         'subagent_model': 'claude-sonnet-5-1',
                         'other': 'claude-opus-4-5'}
    assert out[1][2] == {'model': 'claude-sonnet-5-1', 'subagent_model': ''}
    assert [dict(f) for _n, _d, f in presets] == before


def test_launch_presets_shape_and_order(monkeypatch):
    _roster(monkeypatch, [])
    presets = [('First', 'd1', {'model': 'claude-opus-5'}),
               ('Second', 'd2', {'effort': 'low'})]
    monkeypatch.setattr(config, 'LAUNCH_PRESETS', presets)

    out = config.launch_presets()

    assert [(n, d) for n, d, _f in out] == [('First', 'd1'), ('Second', 'd2')]
    assert all(isinstance(t, tuple) and len(t) == 3 for t in out)
    assert out[1][2] == {'effort': 'low'}


def test_model_label_listed_unlisted_empty(monkeypatch):
    _roster(monkeypatch, [])

    assert config.model_label('claude-sonnet-5') == 'sonnet-5'
    assert config.model_label('claude-haiku-9-9') == 'haiku-9-9'
    assert config.model_label('') == 'default'
    assert config.model_label(None) == 'default'


def test_model_label_extra_without_prefix(monkeypatch):
    _roster(monkeypatch, [])

    assert config.model_label('custom-x') == 'custom-x'


def test_model_price_in_first_substring_wins(monkeypatch):
    monkeypatch.setattr(config, 'COST_PER_MTOK',
                        {'opus-5': {'in': 5.0}, 'opus': {'in': 9.0}})

    assert config._model_price_in('claude-opus-5-x') == 5.0
    assert config._model_price_in('claude-opus-4') == 9.0
    assert config._model_price_in('claude-zzz') is None
    assert config._model_price_in('') is None
    assert config._model_price_in(None) is None


def test_cost_bar_tier_boundaries(monkeypatch):
    expect = [(1.0, '$'), (1.5, '$$'), (3.0, '$$'), (3.5, '$$$'),
              (5.0, '$$$'), (5.5, '$$$$$')]
    for price, bar in expect:
        monkeypatch.setattr(config, 'COST_PER_MTOK', {'x': {'in': price}})
        assert config.cost_bar('claude-x') == bar
    monkeypatch.setattr(config, 'COST_PER_MTOK', {})
    assert config.cost_bar('claude-x') == ''


def test_cost_bar_tiers_produced_set(monkeypatch):
    seen = set()
    for price in [0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 50.0]:
        monkeypatch.setattr(config, 'COST_PER_MTOK', {'x': {'in': price}})
        seen.add(config.cost_bar('claude-x'))

    assert seen == {'$', '$$', '$$$', '$$$$$'}
