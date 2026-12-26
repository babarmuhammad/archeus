"""fyq1826: four corrections after the research round of 26 December 2026."""

import json
import os
from types import SimpleNamespace

from claude_sessions import versions

from archeus.core import doctor as doc
from archeus.core.application import executions
from archeus.core.planning import validate
from archeus.core.routing import router as R
from archeus.harnesses.claude_code.adapter import ClaudeCodeAdapter, _scan, normalise
from archeus.core.domain import ids
from archeus.infra import paths
from archeus.infra.db import Database
from v1.integration.test_fyq1796_loaded import api, write  # noqa: F401  (fixture)
from v1.integration.test_p21_metrics_doctor import META, mission, put


def test_claude_code_offers_every_level_its_flag_takes_and_no_automatic_choice_passes_high():
    offered = ClaudeCodeAdapter().capabilities().efforts
    assert offered == R.EFFORTS == ('low', 'medium', 'high', 'xhigh', 'max')
    assert {e for pair in validate.EFFORT_BY_KIND.values() for e in pair} <= set(R.EFFORTS[:3])
    # a model without the level takes the nearest lower one (Opus 4.6: no xhigh)
    assert R.fit('xhigh', ('low', 'medium', 'high', 'max')) == 'high'


def retry(**more):
    return dict({'type': 'system', 'subtype': 'api_retry', 'attempt': 1, 'error': 'rate_limit',
                 'error_status': 429, 'session_id': 's'}, **more)


WAIT = retry(usage_limit={'resets_at': 1790000000, 'rate_limit_type': 'seven_day'})


def limits(raw):
    return [e for e in normalise(raw) if e['type'] == 'limit']


def test_a_retry_that_waits_for_a_usage_limit_is_a_limit_with_its_reset_time():
    assert [e['resets_at'] for e in limits(WAIT)] == ['2026-09-21T14:13:20+00:00']
    # the time Core stores is the provider's, not the default window
    assert executions.limit_until(limits(WAIT)[0]['resets_at'], now=0) == \
        '2026-09-21T14:13:20.000Z'
    assert limits(WAIT)[0]['window'] is True
    # a throttle that is retried is no usage limit, whatever the retry comes to
    assert not limits(retry())
    assert not limits(retry(error='overloaded', usage_limit={'resets_at': 1790000000}))
    for bad in (None, True, 'soon', 1e30, float('nan')):
        assert [e['resets_at'] for e in limits(retry(usage_limit={'resets_at': bad}))] == [None]


def test_a_wait_that_ended_in_a_good_result_is_not_the_end_of_the_run(tmp_path):
    def ends_as_limit(*after):
        (tmp_path / 'stream.jsonl').write_text(
            ''.join(json.dumps(x) + '\n' for x in (WAIT,) + after), encoding='utf-8')
        return _scan(SimpleNamespace(exec_dir=str(tmp_path)))[1]

    result = {'type': 'result', 'subtype': 'success', 'result': 'done', 'session_id': 's'}
    assert ends_as_limit()                                  # stopped while it waited
    assert ends_as_limit(dict(result, is_error=True))
    assert not ends_as_limit(dict(result, is_error=False))


def test_doctor_warns_when_claude_code_is_newer_than_the_one_the_hook_last_ran_with(
        archeus_home, monkeypatch, capsys):
    installed = ['2.1.99']
    monkeypatch.setattr(versions, 'installed_version', lambda: installed[0])
    db = Database.open()
    put(db, mission('m1'),
        ('plans', dict(META, id='p1', mission_id='m1', plan_version=1, state='APPROVED', body='{}')),
        ('tasks', dict(META, id='t1', plan_id='p1', mission_id='m1', key='a', state='DONE',
                       body='{}')))

    def ran(attempt, version, hook_seq):
        xid = ids.new_id('execution')
        put(db, ('executions', dict(META, id=xid, task_id='t1', mission_id='m1', attempt=attempt,
                                    state='ENDED_OK', body=json.dumps(
                                        {'harness_id': 'claude_code', 'hook_seq': hook_seq}))))
        stream = paths.ExecPaths(xid).stream
        os.makedirs(os.path.dirname(stream))
        with open(stream, 'w', encoding='utf-8') as f:
            f.write(json.dumps({'type': 'system', 'subtype': 'init',
                                'claude_code_version': version}) + '\n')

    def said():
        assert doc.doctor() == 0                    # a warning, not a finding
        return capsys.readouterr().out

    assert 'WARNING' not in said()                  # never seen: nothing to compare
    ran(1, '2.1.100', hook_seq=3)
    ran(2, '2.1.200', hook_seq=0)                   # it ran and the hook was never asked
    assert 'WARNING' not in said()                  # 2.1.99 is older than 2.1.100
    installed[0] = '2.1.200'
    out = said()
    assert 'WARNING Claude Code 2.1.200 is installed' in out and 'last seen running with 2.1.100' in out
    db.close()


def test_agents_md_is_listed_with_whether_claude_code_reads_it(api):  # noqa: F811
    api.account('mine', api.login)
    write(api.login / 'CLAUDE.md', 'the account file does not count\n')
    write(api.base / 'AGENTS.md', 'above\n')
    write(api.root / '.claude' / 'AGENTS.md', 'here\n')

    def listed():
        got = api.read()
        agents = {k[1]: f for k, f in api.by_path(got).items() if k[0] == 'agents'}
        assert got['tokens'] == sum(f['tokens'] or 0 for f in got['files']
                                    if f.get('claude_reads', True) is True)
        return agents

    got = listed()
    assert set(got) == {'work/AGENTS.md', '.claude/AGENTS.md'}       # only the ones there
    assert [f['claude_reads'] for f in got.values()] == [True, True]
    assert not any(f['editable'] for f in got.values())
    assert api.read()['files'][-1]['path'].replace('\\', '/').endswith('repo/.claude/AGENTS.md')
    write(api.base / 'CLAUDE.local.md', 'mine\n')                   # one above is enough
    assert [f['claude_reads'] for f in listed().values()] == [False, False]
