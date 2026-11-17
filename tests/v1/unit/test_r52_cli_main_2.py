"""archeus/cli/main.py: every verb that reads a Core answer, given an answer that is the wrong
shape (a list, an empty object, a field of the wrong type). Core is faked: `_get`,
`_core_or_say` and the discovery reads are monkeypatched; no socket, no file, no process."""

import pytest

from archeus.cli import main as cli
from archeus.infra import discovery

INFO = {'port': 9001, 'pid': 7}

VERBS = [
    ['pair'],
    ['devices'],
    ['devices', 'revoke', 'dev_1'],
    ['terms'],
    ['terms', 'codex', 'permit'],
    ['route', 'why', 'msn_1'],
    ['pause', 'msn_1'],
    ['status'],
    ['status', 'msn_1'],
    ['top', '--once'],
    ['verify', 'msn_1'],
    ['decide', 'ver_1', 'accept'],
    ['decide', 'msn_1', 'accept'],
    ['approve'],
    ['approve', 'apr_1'],
    ['automation', 'list'],
    ['automation', 'enable', 'aut_1'],
    ['executions', 'opt-ins'],
    ['executions', 'opt-in', 'acc_1', 'mcp', 'x'],
    ['sessions'],
    ['resume', 'ses_1'],
    ['handoff', 'ses_1', '--to', 'codex'],
]

WRONG_SHAPE = [[], {}]


@pytest.fixture
def core(monkeypatch):
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', dict(INFO)))
    monkeypatch.setattr(discovery, 'token_protection', lambda: (True, None))
    monkeypatch.setattr(cli, '_core_or_say', lambda: dict(INFO))

    def answer(body):
        def stub(*a, **k):
            cli._asked.append(a[2])     # what the real _get records before it asks Core
            return body
        monkeypatch.setattr(cli, '_get', stub)
    return answer


@pytest.mark.parametrize('body', WRONG_SHAPE, ids=['list', 'empty-object'])
@pytest.mark.parametrize('argv', VERBS, ids=lambda a: ' '.join(a))
def test_a_verb_given_the_wrong_shape_exits_2_and_says_core_did_not_answer(argv, body, core, capsys):
    core(body)
    assert cli.main(argv) == 2
    said = capsys.readouterr()
    assert 'did not answer' in said.out + said.err


def test_automation_show_given_a_list_exits_2_and_says_core_did_not_answer(core, capsys):
    core([])
    assert cli.main(['automation', 'show', 'aut_1']) == 2
    assert 'did not answer' in capsys.readouterr().err


def test_core_open_given_a_launch_answer_without_a_code_exits_2_not_a_crash(core, monkeypatch, capsys):
    core({})
    assert cli.main(['core', '--open']) == 2
    assert 'launch code' in capsys.readouterr().err


def test_status_with_an_engine_state_that_is_a_number_exits_2_not_a_crash(core, capsys):
    core({'core': {'pid': 'seven', 'started_at': '2026-11-17T00:00:00Z', 'version': '1.0.0',
                   'schema': 'v1', 'ports': 'real'}, 'engine': {'state': 'ready'}})
    assert cli.main(['status']) == 2
    assert 'did not answer' in capsys.readouterr().err


def test_top_with_a_cost_that_is_text_exits_2_not_a_crash(core, capsys):
    core({'rows': [{'account': 'acc_1', 'calls': 1, 'tokens_in': 1, 'tokens_out': 1,
                    'cache_read': 0, 'cache_write': 0, 'cost_usd': 'free', 'complete': True}]})
    assert cli.main(['top', '--once']) == 2
    assert 'did not answer' in capsys.readouterr().err


def test_wait_on_a_reply_that_is_not_a_mission_is_not_a_crash(core, capsys):
    core([])
    assert cli.main(['wait', 'msn_1', '--timeout', '0.01']) == 1
    assert 'did not answer' in capsys.readouterr().err


def test_a_local_verb_with_a_bug_propagates_its_error_and_is_not_called_a_core_answer(
        monkeypatch):
    from archeus.core import memory_export

    def broken(project, out):
        raise KeyError('local bug')
    monkeypatch.setattr(memory_export, 'export', broken)
    with pytest.raises(KeyError):
        cli.main(['memory', 'export', '--project', 'p', '--out', 'o.md'])
