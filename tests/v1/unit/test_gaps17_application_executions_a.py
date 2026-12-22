"""T-1552: gap probes for archeus/core/application/executions.py's approval answer and the
hook decision ladder (914-1007). Every seam is faked. A foreign token spending the
sequence number is intended and pinned by test_hook_mailbox_origin.py P4.
"""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import entities
from archeus.core.execution.command_allowlist import Allowed

TOKEN = 'hook_' + 't' * 43


TX = SimpleNamespace(conn=None)


def _entity(state, hook_seq=5):
    return SimpleNamespace(id='E1', state=state, task_id='T1', hook_seq=hook_seq)


def _action(**kw):
    base = dict(action_class='exec', argv=None, target=None, chip_host=None)
    return SimpleNamespace(**dict(base, **kw))


def _approval(id_, state, kind='action', execution_id='E1'):
    return SimpleNamespace(id=id_, state=state, kind=kind, execution_id=execution_id)


@pytest.fixture
def world(monkeypatch):
    log = []
    e = _entity('AWAITING_APPROVAL')
    monkeypatch.setattr(X.lifecycle, 'load', lambda tx, kind, id_: SimpleNamespace(entity=e))
    monkeypatch.setattr(X.rows, 'where', lambda conn, kind, **eq: [])
    monkeypatch.setattr(X, '_end_payload', lambda e, facts=None: {'ended': e.id})
    monkeypatch.setattr(X, '_after', lambda tx, ended: nullcontext())

    def fire(tx, e_id, trigger, actor, reason, fields=None):
        log.append(('fire', trigger, reason, fields))
        return e
    monkeypatch.setattr(X, '_fire', fire)
    monkeypatch.setattr(X, '_ledger', lambda tx, actor, e, usage, total=False: log.append('ledger'))
    monkeypatch.setattr(X, '_finish', lambda tx, actor, e, facts, session_actor=None: (
        log.append('finish'), e)[1])
    monkeypatch.setattr(X, '_event', lambda tx, type_, e, actor, payload, mission=None: (
        log.append(('event', type_)), type_)[1])
    monkeypatch.setattr(X, '_respond', lambda tx, actor, e, why, **kw: (
        log.append(('respond', why)), {'answer': why})[1])
    return SimpleNamespace(log=log, e=e, tx=TX, monkeypatch=monkeypatch)


def _approvals(monkeypatch, items):
    monkeypatch.setattr(X.rows, 'where', lambda conn, kind, **eq: [
        SimpleNamespace(entity=a) for a in items])


@pytest.mark.parametrize('state', ['RUNNING', 'ENDED_OK'])
def test_approval_answered_noop_when_not_awaiting(world, state):
    """executions.py:919-920: an execution not AWAITING_APPROVAL is returned as it is and
    nothing is written, fired or answered."""
    world.e.state = state
    assert X.approval_answered(world.tx, actor=None, execution_id='E1') == {
        'execution_id': 'E1', 'state': state}
    assert world.log == []


def test_approval_answered_waits_while_undecided(world):
    """executions.py:921-923: no action approval gives approval None; a PENDING or APPROVED
    one leaves the execution waiting and reports that state."""
    assert X.approval_answered(world.tx, actor=None, execution_id='E1') == {
        'execution_id': 'E1', 'state': 'AWAITING_APPROVAL', 'approval': None}
    _approvals(world.monkeypatch, [_approval('A1', 'PENDING')])
    assert X.approval_answered(world.tx, actor=None, execution_id='E1')['approval'] == 'PENDING'
    _approvals(world.monkeypatch, [_approval('A1', 'APPROVED')])
    assert X.approval_answered(world.tx, actor=None, execution_id='E1')['approval'] == 'APPROVED'
    assert world.log == []


@pytest.mark.parametrize('state', ['REJECTED', 'EXPIRED', 'SUPERSEDED'])
def test_approval_answered_ends_on_rejection(world, state):
    """executions.py:924-931: the four-step end (fire, ledger, finish, execution.ended) and
    the answer text, with the exit fields set and both token hashes cleared."""
    _approvals(world.monkeypatch, [_approval('A1', state)])
    got = X.approval_answered(world.tx, actor=None, execution_id='E1')
    assert got == {'answer': 'execution E1: approval %s' % state.lower()}
    assert [step if isinstance(step, str) else step[0] for step in world.log] == [
        'fire', 'ledger', 'finish', 'event', 'respond']
    fire = world.log[0]
    assert fire[1] == 'rejected' and fire[2] == 'approval A1 %s' % state.lower()
    assert fire[3]['exit_reason'] == 'rejected' and fire[3]['charged'] is True
    assert fire[3]['hook_token_hash'] is None and fire[3]['broker_token_hash'] is None
    assert world.log[3] == ('event', 'execution.ended')


def test_approval_lookup_last_action_only(world):
    """executions.py:934-937: _approval takes the last ACTION approval of this execution;
    a plan approval of the same task and another execution's approval are ignored."""
    _approvals(world.monkeypatch, [
        _approval('A1', 'APPROVED'),
        _approval('P1', 'REJECTED', kind='plan'),
        _approval('A2', 'PENDING'),
        _approval('A3', 'REJECTED', execution_id='E9'),
        _approval('P2', 'EXPIRED', kind='plan')])
    assert X._approval(None, world.e).id == 'A2'
    assert X.approval_answered(world.tx, actor=None, execution_id='E1')['approval'] == 'PENDING'


@pytest.fixture
def ladder(monkeypatch):
    """serve_hook with every seam faked: the recorder of _hook_answer, the fire log, and
    the policy evaluation an action's decision comes from."""
    calls, fires = [], []
    e = _entity('RUNNING', hook_seq=5)
    e.hook_token_hash = X.token_hash(TOKEN)
    monkeypatch.setattr(X.lifecycle, 'load', lambda tx, kind, id_: SimpleNamespace(entity=e))

    def answer(tx, actor, e, seq, decision, reason, action=None, by_policy=False):
        calls.append((decision, reason, seq, action))
        return {'decision': decision, 'reason': reason, 'execution_id': e.id}
    monkeypatch.setattr(X, '_hook_answer', answer)
    monkeypatch.setattr(X, '_denials', lambda conn, execution_id: (0, 0))

    def fire(tx, e_id, trigger, actor, reason, fields=None):
        fires.append((trigger, reason))
        e.state = 'RUNNING' if trigger == 'first_output' else e.state
        return e
    monkeypatch.setattr(X, '_fire', fire)
    monkeypatch.setattr(X, 'binding', lambda conn, e: None)
    monkeypatch.setattr(X, 'stop', lambda *a, **kw: fires.append(('stop', kw.get('reason'))))
    monkeypatch.setattr(X, '_reason', lambda tx, got: 'why %s' % got['policy_decision_id'])
    decisions = {}
    monkeypatch.setattr(X.authorization, 'evaluate_action', lambda tx, **kw: decisions[
        kw['action'].argv[0]])
    return SimpleNamespace(e=e, calls=calls, fires=fires, decisions=decisions)


def _serve(ladder, *, actions=(), request=None, disarmed=False, cwd_ok=True, branch_ok=True,
           eligibility=None, unclassified=()):
    req = dict({'token': TOKEN}, **(request or {'tool': 'Read'}))
    return X.serve_hook(TX, actor=None, policy=None, execution_id='E1', seq=6, request=req,
                        canon=(list(actions), unclassified), cwd_ok=cwd_ok, branch_ok=branch_ok,
                        disarmed=disarmed, command_eligibility=eligibility)


def test_hook_halts_when_execution_not_running(ladder):
    """executions.py:956-957: a request for an execution that is not STARTING or RUNNING is
    halted with its state, and the execution does not move."""
    ladder.e.state = 'ENDED_OK'
    got = _serve(ladder)
    assert got == {'decision': 'halt', 'reason': 'the execution is ENDED_OK',
                   'execution_id': 'E1'}
    assert ladder.calls == [('halt', 'the execution is ENDED_OK', None, None)]
    assert ladder.fires == [] and ladder.e.state == 'ENDED_OK'


def test_hook_replay_is_refused_without_writing(ladder):
    """executions.py:958-959: a sequence number not past hook_seq is refused with seq None,
    so _hook_answer leaves hook_seq as it is."""
    ladder.e.hook_seq = 6
    _serve(ladder)
    assert ladder.calls == [('halt', 'request 6 was already answered', None, None)]


def test_hook_disarmed_and_first_output(ladder):
    """executions.py:965-968: an emergency stop halts with the current action and moves
    nothing, even a STARTING execution; a STARTING one that is not disarmed moves to
    RUNNING through first_output before the binding check."""
    ladder.e.state = 'STARTING'
    action = _action(action_class='exec', argv=['pwd'])
    _serve(ladder, actions=[action], disarmed=True)
    assert ladder.calls[-1] == ('halt', 'emergency stop', 6, {'action_class': 'exec',
                                                              'label': 'pwd'})
    assert ladder.fires == [] and ladder.e.state == 'STARTING'

    ladder.e.state = 'STARTING'
    got = _serve(ladder, request={'tool': 'Read', 'input': {'file_path': 'a'}})
    assert got['decision'] == 'allow'
    assert ladder.fires == [('first_output', 'the process asked its first question')]
    assert ladder.e.state == 'RUNNING'


def test_hook_deny_beats_ask(ladder):
    """executions.py:978-995: a DENY anywhere wins over an ASK; the reasons are joined in
    action order and the first denier is the current action."""
    ladder.decisions.update({
        'ask': {'decision': 'ASK', 'approval_id': 'AP1', 'policy_decision_id': 'PD1'},
        'rm': {'decision': 'DENY', 'approval_id': None, 'policy_decision_id': 'PD2'}})
    ask, deny = _action(argv=['ask']), _action(action_class='destructive', argv=['rm'])
    got = _serve(ladder, actions=[ask, deny])
    assert got == {'decision': 'deny', 'reason': 'why PD1; why PD2', 'execution_id': 'E1'}
    assert ladder.calls == [('deny', 'why PD1; why PD2', 6,
                             {'action_class': 'destructive', 'label': 'rm'})]
    assert ladder.fires == []


def test_hook_ask_and_command_cap(ladder):
    """executions.py:996-1005: an ASK fires hook_asked and halts naming the approval; a
    command form with no eligibility row and no approval is halted for review; with an
    eligibility row, or an approved action, it is allowed with reason ''."""
    ladder.decisions['pwd'] = {'decision': 'ASK', 'approval_id': 'AP9',
                               'policy_decision_id': 'PD'}
    _serve(ladder, actions=[_action(argv=['pwd'])])
    assert ladder.fires == [('hook_asked', 'waiting for approval AP9')]
    assert ladder.calls[-1] == ('halt', 'waiting for your approval (AP9)', 6,
                                {'action_class': 'exec', 'label': 'pwd'})

    bash = {'tool': 'Bash', 'input': {'command': 'git status'}}
    _serve(ladder, request=bash)
    assert ladder.calls[-1] == ('halt', 'command form needs review', 6,
                                {'action_class': 'exec', 'label': 'command'})
    assert _serve(ladder, request=bash, eligibility=Allowed('A01', 'exec')) is not None
    assert ladder.calls[-1] == ('allow', '', 6, None)
    ladder.decisions['pwd'] = {'decision': 'ALLOW', 'approval_id': 'AP2',
                               'policy_decision_id': 'PD'}
    _serve(ladder, request=bash, actions=[_action(argv=['pwd'])])
    assert ladder.calls[-1] == ('allow', '', 6, {'action_class': 'exec', 'label': 'pwd'})


@pytest.mark.parametrize('tool,tool_input', (
    ('cmd', {'command': 'del /s f'}), ('cmd', {'command': 'rd /s /q dir'}),
    ('cmd', {'command': 'rd /q/s dir'}), ('cmd', {'command': 'erase /s f'}),
    ('pwsh', 'Remove-Item -Recurse x'), ('pwsh', {'command': 'ri -Force f'}),
    ('pwsh', 'echo ok&rm -r x'), ('bash', 'rm -rf x'),
))
def test_a_recursive_or_forced_delete_in_a_capped_call_is_destructive(tool, tool_input):
    assert X._recursive_delete(tool, tool_input).action_class == 'destructive'


@pytest.mark.parametrize('tool,tool_input', (
    ('cmd', {'command': 'rm -f file'}), ('pwsh', 'Remove-Item file'), ('bash', 'rm file'),
))
def test_a_delete_without_a_recurse_or_force_switch_is_not_destructive(tool, tool_input):
    assert X._recursive_delete(tool, tool_input) is None


def test_a_destructive_action_names_the_first_delete_program_in_order():
    assert X._recursive_delete('cmd', {'command': 'rm -r a; del /s b'}).target == 'del'
