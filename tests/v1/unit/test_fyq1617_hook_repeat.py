"""fyq1617 (Qwen T-2779 F1, F2): a repeated hook request is judged by its first answer, and the
open call stays open only for the holder of the token.

F1: the already-answered check runs before the state gate, so a repeat while the execution is
AWAITING_APPROVAL still says its first call runs. F2: `call_runs` is granted only after the token
is checked, so a request with a wrong token and an old seq cannot hold an open call."""

from types import SimpleNamespace

from archeus.core.application import executions as X


def _serve(monkeypatch, state, token, seq, hook_seq=1):
    e = SimpleNamespace(id='ex-1', state=state, hook_seq=hook_seq, workdir='w', branch='b',
                        hook_token_hash=X.token_hash('tok'), stop_reason=None, process_seq=1,
                        identity=None)
    monkeypatch.setattr(X.lifecycle, 'load', lambda tx, cls, id_: SimpleNamespace(entity=e))
    monkeypatch.setattr(X, 'binding', lambda conn, e: None)
    monkeypatch.setattr(X, '_current', lambda a: None)
    monkeypatch.setattr(X, '_hook_answer', lambda tx, actor, e, seq, decision, reason, act=None:
                        {'decision': decision, 'reason': reason})
    req = {'tool': 'Read', 'input': {}, 'token': token}
    return X.serve_hook(SimpleNamespace(conn=None), actor=None, policy=None, execution_id='ex-1',
                        seq=seq, request=req, canon=([], False), cwd_ok=True, branch_ok=True,
                        disarmed=False)


def test_a_repeat_while_awaiting_approval_says_its_call_runs(monkeypatch):
    out = _serve(monkeypatch, 'AWAITING_APPROVAL', 'tok', seq=1)
    assert out['decision'] == 'halt' and 'already answered' in out['reason']
    assert out.get('call_runs') is True


def test_a_repeat_with_a_wrong_token_does_not_hold_a_call(monkeypatch):
    out = _serve(monkeypatch, 'RUNNING', 'wrong', seq=1)
    assert out['decision'] == 'halt'
    assert not out.get('call_runs')


def test_a_repeat_with_the_token_in_a_live_state_holds_the_call(monkeypatch):
    out = _serve(monkeypatch, 'RUNNING', 'tok', seq=1)
    assert out.get('call_runs') is True
