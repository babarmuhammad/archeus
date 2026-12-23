"""Round-52 hunt probes for the domain, policy and verification modules (fyq138)."""

from types import SimpleNamespace

import pytest

from archeus.core.domain.actions import Action
from archeus.core.policy import engine as E
from archeus.core.policy import rules as R

#: an NTFS alternate data stream: on Windows `.env::$DATA` is the file `.env`
STREAM = '.env' + '::' + '$' + 'DATA'


def _deny_env_writes():
    return R.rule(id='user:deny-env', scope_level='USER', scope_ref='usr_0001',
                  action_class='write_repo', decision='DENY', match={'path_glob': '**/' + '.env'})


@pytest.mark.parametrize('platform', ['nt', 'posix'])
def test_a_deny_on_an_env_file_also_covers_its_alternate_data_stream(monkeypatch, platform):
    # off Windows a colon is an ordinary name character: another file, not the denied one
    monkeypatch.setattr(R, 'os', SimpleNamespace(name=platform))
    action = Action(action_class='write_repo', target=STREAM, paths=(STREAM,))
    ctx = {'stage': 'action', 'chain': {'USER': 'usr_0001'}, 'profiles': {'USER': 'standard'},
           'rules': [_deny_env_writes()], 'task_classes': ('write_repo',)}
    assert (E.evaluate_item(action, ctx)['decision'] == 'DENY') is (platform == 'nt')
