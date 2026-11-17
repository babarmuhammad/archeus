"""claude_sessions/gui_api.py `api_prompt_history`: the `limit` query parameter, where an
explicit 0 must reach the reader as 0 (clientstate.prompt_history slices out[:limit]), and only
an absent limit takes the default. The reader is replaced by a recorder; no store, no network."""

from claude_sessions import clientstate, gui_api


def _record(monkeypatch):
    seen = {}

    def fake(query='', limit=200, cfgdir=None):
        seen['limit'] = limit
        return []
    monkeypatch.setattr(clientstate, 'prompt_history', fake)
    return seen


def test_an_absent_limit_takes_the_default_of_two_hundred(monkeypatch):
    seen = _record(monkeypatch)
    gui_api.api_prompt_history({}, {})
    assert seen['limit'] == 200


def test_an_explicit_limit_is_passed_through(monkeypatch):
    seen = _record(monkeypatch)
    gui_api.api_prompt_history({'limit': '17'}, {})
    assert seen['limit'] == 17


def test_an_explicit_zero_limit_reaches_the_reader_as_zero(monkeypatch):
    # gui_api.py:2011 `int(q.get('limit') or 200)`: a query value is text, so "0" is truthy and
    # is kept; the `or` default only applies to an absent or empty value
    seen = _record(monkeypatch)
    gui_api.api_prompt_history({'limit': '0'}, {})
    assert seen['limit'] == 0
