"""Verification of Qwen T-2214 findings F2 and F4 against the real workers (no database, no thread):
F2 knowledge/worker.py `Knowledge._handle` records an exception's text as the consumer effect;
F4 missions/intent.py `Intents._handle` turns an unexpected failure into a returned string, so the
event counts as handled. The secret-shaped strings are built at runtime from fragments."""

from types import SimpleNamespace

import pytest

from archeus.core.knowledge import worker as K
from archeus.core.missions import intent as I

SECRET = 'sk-' + 'ant-' + 'x' * 24


def _event(seq, **extra):
    return SimpleNamespace(seq=seq, type='meeting.imported', payload={}, subject=None, **extra)


@pytest.mark.xfail(strict=True, reason='F2 knowledge/worker.py:67-74 Knowledge._handle returns '
                                       "'error: %s: %s' with the raw exception text; the sibling "
                                       'workers (missions/intent.py:93, automation/worker.py:38) '
                                       'redact it')
def test_f2_a_failing_pass_records_its_error_with_secrets_redacted(monkeypatch):
    worker = K.Knowledge(db=None, actor=None, passes=None)

    def boom(_e):
        raise RuntimeError('auth failed for ' + SECRET)
    monkeypatch.setattr(worker, '_dispatch', boom)
    got = worker._handle(_event(3))
    assert SECRET not in got


@pytest.mark.xfail(strict=True, reason='F4 missions/intent.py:81-93 Intents._handle returns a '
                                       'string for an unexpected failure, so deliver records the '
                                       'event as handled and the user message is never read '
                                       '(owner decision: it changes delivery, see the report)')
def test_f4_an_unexpected_failure_leaves_the_event_unhandled(monkeypatch):
    worker = I.Intents(db=None, actor=None, calls=None, conversations=None)
    monkeypatch.setattr(worker, '_learned', lambda seq: None)

    def boom(_mid):
        raise RuntimeError('read broke')
    monkeypatch.setattr(worker, 'read', boom)
    event = SimpleNamespace(seq=5, type='message.created', payload={'author': 'user'},
                            subject=SimpleNamespace(id='msg_1'))
    with pytest.raises(Exception):
        worker._handle(event)
