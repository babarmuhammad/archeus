"""The TUI never shows or keeps a step-up PIN (F4): the prompt masks it and
App.keys does not hold it. The approval detail shows the full action_hash
that the decision echoes (F1 residual, p17 §5)."""

from archeus.cli._api import endpoints
from archeus.cli.tui import screens as SC

from .conftest import plain
from .test_acceptance import _StubApp

AID = 'apr_1'
HASH = ''.join('0123456789abcdef'[i % 16] for i in range(64))


def _pin_act(run):
    return SC.Act('A', 'Approve', 'approve', run, ident='approve:' + AID,
                  fields=[('step_up', 'This client’s PIN (step-up)', True)])


def test_the_prompt_masks_a_step_up_pin_it_is_typing():
    app = _StubApp({endpoints.sync(): {'client': {'scopes': ['approve']}}})
    app.mode = {'kind': 'prompt', 'act': _pin_act(lambda k, v: {}), 'values': {}, 'i': 0,
                'buf': '1234'}
    text = plain(app)
    assert '1234' not in text
    assert '•••• ' in text or '••••' in text


def test_after_execute_app_keys_holds_no_step_up_value():
    sent = []
    app = _StubApp({endpoints.sync(): {'client': {'scopes': ['approve']}}})
    act = _pin_act(lambda k, v: sent.append(v) or {})
    app.execute(act, {'step_up': '1234'})
    assert sent == [{'step_up': '1234'}]
    assert '1234' not in repr(app.keys)
    assert all('step_up' not in values for values, _key in app.keys.values())


def test_the_approval_detail_shows_the_full_action_hash():
    app = _StubApp({
        endpoints.get_approval(AID): {'id': AID, 'kind': 'plan', 'state': 'PENDING',
                                      'eligible': True, 'version': 1, 'action_hash': HASH,
                                      'expires_at': 'never', 'presented': {}},
        endpoints.sync(): {'client': {'scopes': ['approve'], 'capabilities': {}}}})
    app.open('approval', AID, 'detail')
    app.frame()
    assert HASH in plain(app)


def test_a_retry_after_network_loss_reuses_the_key_for_the_same_non_secret_values():
    from archeus.cli.tui import client as C
    keys_sent = []

    def run(key, values):
        keys_sent.append(key)
        raise C.CoreError(0, 'network')
    app = _StubApp({endpoints.sync(): {'client': {'scopes': ['approve']}}})
    act = SC.Act('A', 'Approve', 'approve', run, ident='approve:' + AID,
                 fields=[('note', 'Note', False)])
    app.execute(act, {'note': 'same', 'step_up': '1234'})
    app.execute(act, {'note': 'same', 'step_up': '5678'})
    assert len(keys_sent) == 2 and keys_sent[0] == keys_sent[1]
