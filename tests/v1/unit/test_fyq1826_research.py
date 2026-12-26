"""fyq1826: four corrections after the research round of 26 December 2026."""

import json
from types import SimpleNamespace

from archeus.core.application import executions
from archeus.core.planning import validate
from archeus.core.routing import router as R
from archeus.harnesses.claude_code.adapter import ClaudeCodeAdapter, _scan, normalise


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
