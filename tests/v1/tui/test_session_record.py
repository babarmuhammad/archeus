"""P22: the TUI keeps archived sessions apart, offers to archive or restore one,
and shows the first page of its transcript."""
import os
import time

from archeus.cli._api import endpoints
from archeus.core import engine, ports, runtime
from archeus.harnesses.sessions import FakeSessions

from v1.integration.test_execution_http import _post
from v1.integration.test_sessions_http import _register
from v1.judge.http import TempCore
from v1.judge.support import JudgeTerminal, session_adapters

from .conftest import app_on, plain, press, spy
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


def test_delete_asks_first_names_the_session_and_a_deleted_one_offers_nothing():
    app = _app({'view': 'object', 'kind': 'session', 'id': 'ses_old'}, **{
        endpoints.get_session('ses_old'): _session('ses_old', title='Login bug', version=3)})
    act = next(a for a in app._doc.acts if a['label'] == 'Delete')
    assert act['scope'] == 'admin' and 'Login bug' in act['confirm'] \
        and 'cannot be undone' in act['confirm']
    gone = _app({'view': 'object', 'kind': 'session', 'id': 'ses_old'}, **{
        endpoints.get_session('ses_old'): _session('ses_old', deleted_at='2026-12-23T00:00:00Z')})
    assert gone._doc.acts == [] and 'was deleted' in _text(gone)


def test_delete_through_the_confirmation_takes_the_session_off_the_list(archeus_home, tmp_path):
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), sessions=session_adapters(),
        terminal=JudgeTerminal(archeus_home))).start()
    try:
        s = _register(tc, tmp_path)
        provider = FakeSessions('fake_a').path(s['provider_session_ref'])
        assert _post(tc, '/v1/sessions/%s/close' % s['id']).status == 200
        app = app_on(tc)
        app.go({'view': 'object', 'kind': 'session', 'id': s['id']})
        app.frame()
        said = spy(app)
        press(app, 'D')
        assert app.mode['kind'] == 'confirm' and s['id'] in app.mode['act']['confirm']
        assert 'subagents and tool results are removed too' in app.mode['act']['confirm']
        assert 'Close its terminal first.' in app.mode['act']['confirm']
        press(app, 'n')
        assert not said.posts and os.path.isfile(provider)
        tc.core.sessions.clock = lambda: time.time() + 600
        press(app, 'D', 'y')
        assert not os.path.exists(provider) and 'was deleted' in plain(app)
        app.go({'view': 'control', 'section': 'sessions'})
        assert s['id'] not in plain(app) and 'No session is known' in plain(app)
    finally:
        tc.stop(kill=True)
