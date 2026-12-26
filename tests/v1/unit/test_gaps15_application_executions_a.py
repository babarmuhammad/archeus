"""T-1505: gap probes for archeus/core/application/executions.py's chip label, activity
state and hook answer, with every seam faked.

Probes already pinned by test_p21_activity.py (a file inside or outside the workspace,
exec shell and command, a git push verb, a chip host), test_t144_cut_and_consumption.py
(the 500-character cut of a hook reason) and test_gaps_core_execution_* are not repeated.
"""

from types import SimpleNamespace

from archeus.core.application import executions as X
from archeus.core.application import resources
from archeus.infra.db import rows


def _act(argv=None, target=None, action_class='exec', chip_host=None):
    return SimpleNamespace(argv=argv, target=target, action_class=action_class,
                           chip_host=chip_host)


def test_a_web_search_is_named_search_and_another_web_target_is_unnamed():
    """executions.py:1057-1058: with no argv, a web action is 'search' only for target
    'search'; any other web target without a chip host gets the empty label."""
    assert X._label(_act(action_class='web', target='search')) == 'search'
    assert X._label(_act(action_class='web', target='https://x.example')) == ''


def test_the_program_is_the_lowercased_basename_of_argv0_without_exe():
    """executions.py:1063-1064: the name is the last path segment of argv[0] (either
    separator), lowercased, with a trailing .exe removed."""
    assert X._label(_act(argv=['C:\\Windows\\System32\\Git.EXE', 'status'])) == 'git status'
    assert X._label(_act(argv=['/usr/bin/git'])) == 'git'


def test_a_program_not_in_the_tool_list_is_a_program_whatever_the_verb():
    """executions.py:1065-1066: a name outside _TOOLS gives 'a program' even when its
    argv[1] reads like a verb of a listed tool."""
    assert X._label(_act(argv=['frobnicate', 'install'])) == 'a program'


def test_the_verb_is_shown_only_when_the_list_names_it_for_that_tool():
    """executions.py:1067-1068: argv[1] is named only when it is in _VERBS for that tool
    (lowercased): 'git -C path status' is 'git', 'npm install' is 'npm install'."""
    assert X._label(_act(argv=['git', '-C', 'path', 'status'])) == 'git'
    assert X._label(_act(argv=['git', 'STATUS'])) == 'git status'
    assert X._label(_act(argv=['npm', 'install'])) == 'npm install'
    assert X._label(_act(argv=['npm', 'frobnicate'])) == 'npm'


def test_current_is_none_without_an_action_and_else_the_class_and_label():
    """executions.py:1044-1046: _current(None) is None; otherwise the action class and its
    label, never raw input."""
    assert X._current(None) is None
    a = _act(argv=['git', 'status'], action_class='read')
    assert X._current(a) == {'action_class': 'read', 'label': 'git status'}


class _Tx:
    def __init__(self):
        self.conn = None
        self.updates = []

    def update(self, kind, id_, fields, actor=None):
        self.updates.append((kind, id_, fields))


def _hook(monkeypatch, hook_seq=5):
    events = []
    monkeypatch.setattr(X, '_event', lambda tx, type_, e, actor, payload, mission=None:
                        events.append((type_, payload)))
    monkeypatch.setattr(resources, 'cut_bound', lambda tx, text, n: text[:n])
    e = SimpleNamespace(id='E1', hook_seq=hook_seq)
    return e, events


def test_a_hook_answer_moves_hook_seq_only_forward(monkeypatch):
    """executions.py:1075: hook_seq is written only when seq is not None and greater than
    the stored one; an older or missing seq writes nothing."""
    e, events = _hook(monkeypatch, hook_seq=5)
    tx = _Tx()
    X._hook_answer(tx, 'actor', e, 3, 'allow', 'r')
    X._hook_answer(tx, 'actor', e, None, 'allow', 'r')
    assert tx.updates == []
    X._hook_answer(tx, 'actor', e, 6, 'allow', 'r')
    assert tx.updates == [(X.entities.Execution, 'E1', {'hook_seq': 6})]


def test_a_hook_answer_writes_current_action_only_when_an_action_is_given(monkeypatch):
    """executions.py:1076-1077: current_action carries the decision and seq only when the
    action is given; with neither seq nor action there is no tx.update at all."""
    e, events = _hook(monkeypatch, hook_seq=5)
    tx = _Tx()
    out = X._hook_answer(tx, 'actor', e, None, 'deny', 'why', action={'k': 'v'})
    assert tx.updates == [(X.entities.Execution, 'E1',
                           {'current_action': {'k': 'v', 'decision': 'deny', 'seq': None}})]
    assert out == {'decision': 'deny', 'reason': 'why', 'execution_id': 'E1'}
    tx2 = _Tx()
    X._hook_answer(tx2, 'actor', e, None, 'allow', 'r')
    assert tx2.updates == []
    assert events[-1] == ('execution.hook', {'seq': None, 'decision': 'allow', 'reason': 'r'})


def test_reason_is_the_policy_decision_reason_or_the_decision_when_the_row_is_missing(
        monkeypatch):
    """executions.py:1008-1010: the reason comes from the PolicyDecision row when it exists,
    and from the got['decision'] string when the row is gone."""
    row = SimpleNamespace(entity=SimpleNamespace(reason='matched the allowlist'))
    monkeypatch.setattr(rows, 'get', lambda conn, kind, id_:
                        row if id_ == 'pd_1' else None)
    tx = SimpleNamespace(conn=None)
    assert X._reason(tx, {'policy_decision_id': 'pd_1', 'decision': 'allow'}) == \
        'matched the allowlist'
    assert X._reason(tx, {'policy_decision_id': 'pd_2', 'decision': 'allow'}) == 'allow'
