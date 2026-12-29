"""fyq441 (triage r56 T-9098-9200): a knowledge record whose compensation also fails
returns `failed` instead of raising, the knowledge prompt shows the title and text of
the existing items, and a pi session whose transcript file is gone is not located."""

import os
from types import SimpleNamespace

from archeus.core.application import calls as C
from archeus.core.knowledge import passes
from archeus.harnesses.sessions import PiSessions
from claude_sessions import pi


class _Writer:
    def __init__(self, refuse):
        self.refuse = refuse

    def execute(self, command, args):
        if command in self.refuse:
            raise RuntimeError('writer refused %s' % command.__name__)
        return {}


def test_fyq441_a_record_and_its_compensation_both_failing_return_failed():
    """passes.py `_record`: the compensating end_call raising must not escape the pass."""
    writer = _Writer({passes.K.record_knowledge_pass, C.end_call})
    p = passes.Passes(SimpleNamespace(writer=writer), actor='actor-1', calls=None)
    c = SimpleNamespace(route_decision_id='rd_1', attempts=1, account_ref='acct', usage=None)
    assert p._record(c, passes.K.record_knowledge_pass) == 'failed'


class _Known:
    def __init__(self, items):
        self.items = items

    def get(self, conn, cls, kid):
        if kid not in self.items:
            return None
        title, text = self.items[kid]
        return SimpleNamespace(entity=SimpleNamespace(title=title, text=text, project_id='prj'))


def test_fyq441_existing_knowledge_lines_carry_the_title_and_a_bounded_text(monkeypatch):
    """passes.py `_known_lines`: each existing item the model is shown gets its title and
    a bounded text on one line; an id with no row is given no content."""
    store = _Known({'K1': ('Billing module', 'owns invoices\nand refunds ' + 'x' * 1000)})
    monkeypatch.setattr(passes.rows, 'get', store.get)
    monkeypatch.setattr(passes, 'scrub_text', lambda text, homes: text)
    got = passes._known_lines(None, ['K1', 'K2'], None)
    assert len(got) == 1 and got[0].startswith('- K1: Billing module. owns invoices')
    assert len(got[0]) <= len('- K1: Billing module. ') + passes.KNOWN_CHARS


def test_fyq441_a_pi_transcript_that_is_gone_is_not_located(tmp_path, monkeypatch):
    """sessions.py `PiSessions.locate`: a path that does not exist is no session."""
    sessions = PiSessions()
    home, cwd = str(tmp_path), '/work/project'
    gone = os.path.join(sessions._folder(home, cwd), 'gone.jsonl')
    monkeypatch.setattr(pi, 'transcript_path', lambda folder, ref: gone)
    assert sessions.locate('sess1', home, cwd) is None
