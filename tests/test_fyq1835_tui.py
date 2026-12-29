"""fyq1835: when Core asks this client's PIN, the terminal asks for it and sends the same
command again with it (the words of the pairing warning say what asks)."""
import pytest

from archeus.cli.tui import present, screens as SC
from archeus.cli.tui.client import CoreError

from test_fyq1453_tui_pairing import base_answers, make_app


def _refusal(reason):
    return CoreError(422, 'guard_failed', {'reason': reason})


def _press(app, core, reason, **act):
    """A command Core refuses until it has the PIN."""
    bodies, drafts = [], []

    def post(path, body):
        bodies.append(dict(body))
        if body.get('step_up') != '482913':
            raise _refusal(reason)
        return {}
    core.post = post

    def run(key, v):
        drafts.append(dict(v))
        return app.core.post('/v1/policies/profile', {'idempotency_key': key})
    app.execute(SC.Act('S', 'Use standard', 'admin', run, **act), {})
    return bodies, drafts


def _type(app, text):
    for c in text:
        app.handle(('char', c))
    app.handle(('enter',))


def test_the_pin_is_asked_sent_with_the_retry_and_kept_nowhere():
    app, core = make_app(base_answers())
    bodies, drafts = _press(app, core, 'this needs a valid step-up proof: this device’s PIN')
    assert app.mode['kind'] == 'prompt' and app.mode['act']['fields'][0][0] == 'step_up'
    _type(app, '111111')
    assert app.mode['kind'] == 'prompt', 'a wrong PIN is asked again'
    _type(app, '482913')
    assert app.mode is None
    assert [b.get('step_up') for b in bodies] == [None, '111111', '482913']
    assert drafts == [{}, {}, {}], 'a form never sees the PIN'
    assert '482913' not in repr(app.keys) and app.core is core


def test_a_client_without_a_pin_is_not_asked_for_one():
    app, core = make_app(base_answers())
    bodies, _ = _press(app, core, 'this device was paired without a PIN')
    assert app.mode is None and len(bodies) == 1


def test_a_card_with_its_own_pin_field_is_not_asked_twice():
    app, core = make_app(base_answers())
    _press(app, core, 'this needs a valid step-up proof',
           fields=[('step_up', 'PIN', True)])
    assert app.mode is None


def test_the_warning_says_what_asks_the_pin():
    for said in ('has to choose a PIN when it pairs', 'ask for that PIN', 'spending limit',
                 'automation', 'not a tool’s account folder'):
        assert said in present.ADMIN_WARNING, said


@pytest.mark.parametrize('left,wait', [(840, '14 minutes'), (45, '1 minute')])
def test_a_locked_pin_is_said_with_the_wait_and_the_way_out(left, wait):
    from archeus.cli.tui import sync
    said = sync.explain({'status': 429, 'code': 'step_up_locked',
                         'detail': {'retry_after_s': left}})
    assert said == ('This client’s PIN is locked after too many wrong tries. Try again in %s, '
                    'or do this on the computer running Archeus.' % wait)
