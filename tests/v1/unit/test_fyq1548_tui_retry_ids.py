"""fyq1548: Codex design-v1-r93 #1. A retried Resume or Hand off reuses its idempotency key
(app.execute), so its body must be the same: a fresh request_id per try made Core raise
IdempotencyConflict and lost the first result (p17-design-gate §8)."""
from types import SimpleNamespace

from archeus.cli.tui import screens as SC


class _Doc:
    def __init__(self):
        self.acts = {}

    def load(self, path, what):
        return {'id': 's1', 'state': 'OPEN', 'mode': 'interactive'}

    def add(self, *a, **k):
        pass

    hint = add

    def act(self, key, label, scope, run, **k):
        self.acts[label] = run


def test_a_retried_resume_and_hand_off_send_the_same_body(monkeypatch):
    monkeypatch.setattr(SC, '_header', lambda *a, **k: None)
    monkeypatch.setattr(SC, 'resources', lambda app, x: '')
    monkeypatch.setattr(SC, 'relations', lambda *a: None)
    monkeypatch.setattr(SC, 'T', lambda app, s, *a, **k: str(s))
    sent = []
    app = SimpleNamespace(st=SimpleNamespace(paint=lambda *a, **k: ''), can=lambda scope: True, ui={},
                          read=lambda path: {'data': {'harnesses': []}},
                          core=SimpleNamespace(post=lambda path, body: sent.append(body)))
    doc = _Doc()
    SC.session_insp(app, doc, 'session', 's1', None)
    for label, values in (('Resume', {}), ('Hand off', {'harness': 'codex'})):
        doc.acts[label]('key-1', values)
        doc.acts[label]('key-1', values)
        assert sent[-1] == sent[-2], label
