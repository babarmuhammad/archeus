"""Q391: canonicalise hands policy a path relative to the workspace. A relative 8.3 short
name (`ENV~1`) of an existing file is resolved to its long name by realpath before policy
sees it, so the DENY on **/.env still applies."""
import ctypes
import os
import tempfile

import pytest

from archeus.core.execution import canonical as C
from archeus.core.policy import engine as E
from archeus.core.policy import rules as R


def _short(path):
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetShortPathNameW(path, buf, 32768)
    return buf.value if 0 < n < 32768 else path


@pytest.mark.skipif(os.name != 'nt', reason='8.3 short names are Windows only')
def test_a_relative_short_name_inside_the_workspace_is_denied():
    workdir = tempfile.mkdtemp()
    env = os.path.join(workdir, '.env')
    with open(env, 'w', encoding='utf-8') as f:
        f.write('SECRET=1\n')
    short = os.path.basename(_short(env))
    if short == '.env':
        pytest.skip('UNVERIFIABLE: no 8.3 short name on this volume')
    actions, unclassified = C.canonicalise('Write', {'file_path': short}, {'workdir': workdir})
    assert not unclassified
    rule = R.rule(id='user:deny-env', scope_level='USER', scope_ref='usr_0001',
                  action_class='write_repo', decision='DENY', match={'path_glob': '**/.env'})
    ctx = {'stage': 'action', 'chain': {'USER': 'usr_0001'}, 'profiles': {'USER': 'standard'},
           'rules': [rule], 'task_classes': ('write_repo',)}
    assert E.evaluate_item(actions[0], ctx)['decision'] == 'DENY'
