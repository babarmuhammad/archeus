"""T-3420: the `TOOL_HOLD_S` held-request pins on `_hooks` (manager.py:806-812).

`_hooks` will not answer a pending agent request while the stream has a backlog
until the request has been held for `TOOL_HOLD_S` (Q140 b), and it keeps the
first-seen time in `p['held']`. These tests pin the three rules no other test
names: (1) a request first seen less than `TOOL_HOLD_S` ago behind a backlog is
not answered (no `respond`, nothing reaches the writer); (2) the same request
first seen `TOOL_HOLD_S + 0.1` ago is answered; (3) `p['held']` keeps the
first-seen time across passes, so the hold is counted from the first pass, not
the last. The clock is the module's own source (`time.monotonic`), patched on
the manager module the way test_gaps20_execution_manager_a.py:126 patches it.

The node/execution fixtures are the ones the existing manager tests use
(`FakeNode`, `_e`, `_boom` from test_pins_core_execution_manager.py). The rig
takes the manager module as an argument so the card's mutation check (a scratch
runner, no source edit) can replay test (1) against a mutated copy of
manager.py without pytest.
"""

from types import SimpleNamespace

from archeus.core.execution import manager as M
from archeus.core.execution.manager import TOOL_HOLD_S

from .test_pins_core_execution_manager import FakeNode, _boom, _e

REQ = {'tool': 'Read', 'input': {'file': 'a.py'}}


class _Patch:
    """The two `monkeypatch.setattr` calls the rig makes, for the scratch
    mutation check that runs outside pytest (undo everything with `undo()`)."""

    def __init__(self):
        self._undo = []

    def setattr(self, target, name, value):
        self._undo.append((target, name, getattr(target, name)))
        setattr(target, name, value)

    def undo(self):
        while self._undo:
            target, name, old = self._undo.pop()
            setattr(target, name, old)


def _rig(mod, monkeypatch, clock, pending, tmp_path):
    """One manager off the database on the fakes of the pins file, with only
    the seams `_hooks` reaches: the node answers `pending_requests` and logs
    every `respond`, the writer is a list, the clock and the canonicaliser are
    pinned. Returns (manager, execution, the pass's own `p` book, backlog on).
    """
    m = mod.ExecutionManager.__new__(mod.ExecutionManager)
    m.node = FakeNode(pending_requests=pending, isolation_record=None)
    m._procs = {}
    m._noted = set()
    m.calls = []
    m.policy = 'the-policy'
    m.registry = SimpleNamespace(get=lambda hid: 'the-adapter')
    m._tail = lambda e, p: _boom('the pre-read must not run behind a backlog')

    def _do(command, **kw):
        m.calls.append((command.__name__, kw))
        return {'decision': 'allow', 'reason': 'ok'}
    m._do = _do
    monkeypatch.setattr(mod, 'time', SimpleNamespace(
        monotonic=lambda: clock['now'], time=lambda: clock['now']))
    monkeypatch.setattr(mod.canonical, 'canonicalise_hook',
                        lambda tool, inp, ctx, command_context: ((), ('class-1',)))
    e = _e(workdir=str(tmp_path / 'work'))
    p = {'offset': 0, 'backlog': True, 'unreadable': False}
    return m, e, p


def _request():
    return dict(REQ)


def test_no_answer_while_the_hold_has_not_elapsed(tmp_path, monkeypatch):
    # manager.py:810-812: `p['backlog']` and a request first seen
    # TOOL_HOLD_S - 0.5 ago -> the pass returns False and nothing is answered.
    clock = {'now': 1000.0}
    seen = clock['now'] - (TOOL_HOLD_S - 0.5)
    m, e, p = _rig(M, monkeypatch, clock, [(7, _request())], tmp_path)
    p['held'] = {7: seen}
    assert m._hooks(e, p, False) is False
    assert m.node.responded == []                 # the agent was never answered
    assert m.calls == []                          # and policy was never consulted
    assert p['held'] == {7: seen}                 # the first-seen clock stands


def test_the_answer_comes_once_the_hold_has_elapsed(tmp_path, monkeypatch):
    # the same pass, the same backlog, one request first seen TOOL_HOLD_S + 0.1
    # ago: it is answered behind the backlog (Q140 b), once, with the writer's
    # decision.
    clock = {'now': 1000.0}
    seen = clock['now'] - (TOOL_HOLD_S + 0.1)
    m, e, p = _rig(M, monkeypatch, clock, [(7, _request())], tmp_path)
    p['held'] = {7: seen}
    assert m._hooks(e, p, False) is True
    assert m.node.responded == [(7, 'allow', 'ok')]
    assert [n for n, _ in m.calls] == ['serve_hook']
    kw = m.calls[0][1]
    assert (kw['execution_id'], kw['seq']) == (e.id, 7)


def test_the_hold_is_counted_from_the_first_pass_not_the_last(tmp_path, monkeypatch):
    # manager.py:809 (`held.get(seq, now)`): the first-seen time survives a
    # pass. A second pass 0.5 s later neither answers nor resets it, and the
    # request falls due TOOL_HOLD_S after the FIRST pass, not the second.
    clock = {'now': 1000.0}
    m, e, p = _rig(M, monkeypatch, clock, [(7, _request())], tmp_path)
    assert m._hooks(e, p, False) is False         # first seen at `now`
    first = p['held'][7]
    assert first == clock['now']
    assert m.node.responded == []
    clock['now'] = first + 0.5                     # still inside the hold
    assert m._hooks(e, p, False) is False
    assert p['held'][7] == first                   # the second pass did not reset it
    assert m.node.responded == []
    clock['now'] = first + TOOL_HOLD_S + 0.1       # due from the first pass
    assert m._hooks(e, p, False) is True
    assert m.node.responded == [(7, 'allow', 'ok')]
