"""Q299: a restrictive path_glob also reads a Windows 8.3 short name as the long name it
stands for (`ENV~1` is `.env`). Q247: a stored NaN budget is not labelled 'off'."""
import ctypes
import os
import tempfile

import pytest

from archeus.core.domain.actions import Action
from archeus.core.policy import engine as E
from archeus.core.policy import rules as R


def _short(path):
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetShortPathNameW(path, buf, 32768)
    return buf.value if 0 < n < 32768 else path


def _deny_env_writes():
    return R.rule(id='user:deny-env', scope_level='USER', scope_ref='usr_0001',
                  action_class='write_repo', decision='DENY', match={'path_glob': '**/.env'})


@pytest.mark.skipif(os.name != 'nt', reason='8.3 short names are Windows only')
def test_a_deny_on_an_env_file_also_covers_its_8dot3_short_name():
    long_dir = tempfile.mkdtemp()
    env = os.path.join(long_dir, '.env')
    with open(env, 'w', encoding='utf-8') as f:
        f.write('SECRET=1\n')
    short = _short(env)
    if short == env:
        pytest.skip('UNVERIFIABLE: no 8.3 short name on this volume')
    action = Action(action_class='write_repo', target=short, paths=(short,))
    ctx = {'stage': 'action', 'chain': {'USER': 'usr_0001'}, 'profiles': {'USER': 'standard'},
           'rules': [_deny_env_writes()], 'task_classes': ('write_repo',)}
    assert E.evaluate_item(action, ctx)['decision'] == 'DENY'


def test_a_nan_stored_budget_is_not_shown_as_off():
    from claude_sessions import ui
    assert ui._budget_label({'headless_budget_usd': float('nan')}) != 'off'


def test_long_name_helper_is_silent_for_a_missing_path():
    assert R._long_name(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                     'no-such-file-fyq233.txt')) is None
