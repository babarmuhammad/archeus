"""fyq782 (T-9354 F1): Esc on the session-agents picker must return None, the caller's
"leave the saved selection alone" signal, never the selection it was cancelled from."""
from claude_sessions import agents


def test_esc_on_the_picker_returns_none_not_the_selection(monkeypatch):
    monkeypatch.setattr(agents, 'list_categories', lambda: ['01-core'])
    monkeypatch.setattr(agents, 'list_library_agents', lambda cat: ['rev'])
    monkeypatch.setattr(agents, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(agents, 'menu', lambda items, title: None)
    assert agents.select_session_agents('proj', ['01-core/rev']) is None


def test_esc_after_clear_all_still_returns_none(monkeypatch):
    picks = iter(['__clear__', None])
    monkeypatch.setattr(agents, 'list_categories', lambda: ['01-core'])
    monkeypatch.setattr(agents, 'list_library_agents', lambda cat: ['rev'])
    monkeypatch.setattr(agents, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(agents, 'menu', lambda items, title: next(picks))
    assert agents.select_session_agents('proj', ['01-core/rev']) is None
