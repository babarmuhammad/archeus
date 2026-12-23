"""P22: the TUI keeps archived sessions apart, offers to archive or restore one,
and shows the first page of its transcript."""
from archeus.cli._api import endpoints

from .test_acceptance import _StubApp


def _session(id_, **kw):
    return dict({'id': id_, 'harness_id': 'claude_code', 'mode': 'manual', 'state': 'CLOSED'}, **kw)


def _app(route, **extra):
    app = _StubApp(dict({
        endpoints.list_sessions(): {'sessions': [
            _session('ses_kept', title='Named one'),
            _session('ses_old', archived_at='2026-12-23T00:00:00Z')]},
        endpoints.attention_items(): {'items': [], 'count': 0}, endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'scopes': ['observe', 'control'], 'capabilities': {}}}},
        **extra))
    app.go(route)
    app.frame()
    return app


def _text(app):
    return '\n'.join(x['text'] for x in app._doc.lines)


def test_an_archived_session_is_listed_apart_and_a_name_replaces_the_id():
    text = _text(_app({'view': 'control', 'section': 'sessions'}))
    assert 'Named one' in text and 'ses_kept' not in text
    assert text.index('Named one') < text.index('Archived') < text.index('ses_old')


def test_the_transcript_tab_shows_the_messages_and_an_archived_session_offers_restore():
    app = _app({'view': 'object', 'kind': 'session', 'id': 'ses_old', 'tab': 'transcript'}, **{
        endpoints.get_session('ses_old'): _session('ses_old', archived_at='2026-12-23T00:00:00Z'),
        endpoints.session_transcript('ses_old'): {
            'status': 'ok', 'offset': 0, 'next_offset': 1, 'total': 2, 'omitted': 0,
            'messages': [{'role': 'user', 'text': 'hello\x1b[2J there', 'cut': False}]}})
    text = _text(app)
    assert 'hello' in text and '\x1b[2J' not in text and 'web app shows the rest' in text
    labels = [a['label'] for a in app._doc.acts]
    assert 'Restore to the list' in labels, text
