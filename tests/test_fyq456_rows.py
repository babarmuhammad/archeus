import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.core.policy import engine
from archeus.core.policy import rules as R
from claude_sessions import loops, migrate, proc


def test_an_expiring_boundary_allow_is_not_applied_without_a_clock():
    rule = {'id': 'awb', 'action_class': 'exec', 'decision': R.AWB, 'scope_level': 'GLOBAL',
            'source': 'user', 'scope_ref': None, 'locked': False, 'match': {},
            'boundary': {}, 'expires_at': '2099-01-01T00:00:00Z'}
    action = SimpleNamespace(action_class='exec', canonical_dict=lambda: {})
    got = engine._one(action, 'exec', {'candidates': [rule], 'now': None, 'chain': {}})
    assert got['decision'] == 'DENY'


class _Tab:
    def __init__(self, monkeypatch, text):
        self.text = text
        monkeypatch.setattr(proc, 'WINDOWS', False)
        monkeypatch.setattr(proc, 'run', self._run)

    def _run(self, argv, **kw):
        if argv == ['crontab', '-l']:
            return SimpleNamespace(returncode=0, stdout=self.text, stderr='')
        self.text = kw['stdin']
        return SimpleNamespace(returncode=0, stdout='', stderr='')


def test_a_refused_schedule_keeps_the_old_entry_and_the_loop_row(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    cfg = str(tmp_path / 'cfg')
    os.makedirs(cfg)
    loops._save([{'id': 'L1', 'interval': '10m'}], cfg)
    old = '*/10 * * * * ' + migrate.OLD_TASK_PREFIX + 'L1'
    tab = _Tab(monkeypatch, old + '\n')
    monkeypatch.setattr(loops, 'schedule', lambda *a, **kw: (False, 'refused'))
    fixed, failed = [], []
    migrate._sweep_loops(cfg, fixed, failed)
    assert failed and not fixed
    assert [r['id'] for r in loops._load(cfg)] == ['L1']
    assert migrate.OLD_TASK_PREFIX + 'L1' in tab.text
