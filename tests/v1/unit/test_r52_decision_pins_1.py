"""R52 decision pins: owner round 51 decisions that the code implements and that had no test
naming their behaviour. Each test is named after the decision and asserts only what the owner
decided; a decision whose behaviour is already pinned by another test is not repeated here.
"""

import logging
from types import SimpleNamespace

from archeus.core.knowledge import worker


class _Passes:
    def __init__(self, failing):
        self.failing = failing

    def _run(self, name, sid):
        if (name, sid) == self.failing:
            raise RuntimeError('the inspection row is gone')
        return 'ok'

    def decisions(self, sid):
        return self._run('decisions', sid)

    def knowledge(self, sid):
        return self._run('knowledge', sid)

    def lessons(self, sid):
        return self._run('lessons', sid)


def test_r51_failed_gated_rerun_is_logged_and_the_other_summaries_stay(caplog):
    """Owner round 51, decision 23: one failed rerun keeps its previous summary and is logged;
    the rest of the reruns still count."""
    gated = {'state': 'gated', 'reason': 'provider terms refused'}

    def dec(kind, sid):
        return SimpleNamespace(source=SimpleNamespace(kind=kind, id=sid), outcome=gated)

    by_purpose = {'knowledge_extraction': [dec('meeting', 'm1'),
                                           dec('repository_inspection', 'i1')],
                  'lesson': [dec('mission', 'x1')]}
    fake = SimpleNamespace(passes=_Passes(failing=('knowledge', 'i1')),
                           _decisions=lambda purpose, **eq: by_purpose.get(purpose, []))
    with caplog.at_level(logging.ERROR, logger='archeus.core'):
        out = worker.Knowledge._rerun_gated(fake)
    assert out == 'rerun m1:ok,x1:ok'
    assert any(r.levelno == logging.ERROR and 'gated rerun of repository_inspection i1 failed'
               in r.getMessage() for r in caplog.records)
