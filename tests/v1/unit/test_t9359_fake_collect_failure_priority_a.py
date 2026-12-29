"""T-3267: the fake harness must let a `limit` anywhere in the stream own the end.

`archeus/harnesses/fake.py:175-182` — the classification loop in
`FakeHarness.collect_result` re-assigns `failure` on every match, so the LAST
matching event decides. The real adapter pins the opposite (g26 in
`tests/v1/unit/test_gaps_harnesses_claude_code_adapter.py`): "the limit check is
over every event, not the last one, and it comes first: an execution that hit the
ceiling and then reported an ordinary task error must still be charged to the
account's ceiling, or Core rotates to another account and spends its headroom on
the same refusal". Only the `limit` is made sticky here; the ordering between two
plain kinds (`resource`/`auth`/`task`) has no pinned source and stays as it is.
"""

import json
from types import SimpleNamespace

from archeus.harnesses.fake import FakeHarness


def _handle(tmp_path, *events, exit_code=1):
    """A handle the harness never started: `status` reads the `ended` file and the
    pid is never consulted, because the alive check short-circuits on
    `create_time is not None`. The stream always begins with `started`."""
    (tmp_path / 'stream.jsonl').write_text(
        ''.join(json.dumps(e) + '\n' for e in (({'type': 'started', 'pid': 1234},) + events)))
    (tmp_path / 'ended').write_text(json.dumps({'exit_code': exit_code}))
    return SimpleNamespace(execution_id='e1', pid=1234, create_time=None, exec_dir=str(tmp_path))


def test_a_limit_owns_the_end_even_when_a_later_error_says_otherwise(tmp_path):
    """fake.py:177-178 (the kind arm of the classification loop). g26 for the fake:
    the limit check is over every event, not the last one, and it comes first — an
    execution that hit the ceiling and then reported an ordinary task error must
    still be charged to the account's ceiling, or Core rotates to another account
    and spends its headroom on the same refusal."""
    got = FakeHarness().collect_result(_handle(
        tmp_path, {'type': 'limit'}, {'type': 'error', 'kind': 'resource'}))
    assert got.failure == 'limit'


def test_a_rate_limit_error_words_like_a_limit_and_sticks_through_a_later_kind(tmp_path):
    """fake.py:179-180 (`e.get('error') == 'rate_limit'` → `failure = 'limit'`, how
    Claude Code words a limit, p12-design-gate D18) with the kind arm at
    fake.py:177-178: once the limit owns the end it stays owner, whatever a later
    kind says."""
    got = FakeHarness().collect_result(_handle(
        tmp_path, {'type': 'error', 'error': 'rate_limit'},
        {'type': 'error', 'kind': 'task'}))
    assert got.failure == 'limit'


def test_a_lone_error_kind_still_names_its_own_owner(tmp_path):
    """fake.py:177-178: the control for the two probes above — with no limit in the
    stream the kind arm is untouched and charges what it says it charges."""
    got = FakeHarness().collect_result(_handle(tmp_path, {'type': 'error',
                                                          'kind': 'resource'}))
    assert (got.failure, got.exit_reason) == ('resource', 'error')


def test_the_order_between_two_plain_kinds_is_still_last_wins(tmp_path):
    """fake.py:177-178: this card grants stickiness to `limit` alone. Precedence
    between `resource`/`auth`/`task` has no pinned source, so the existing rule
    (the later kind wins) is kept as is."""
    got = FakeHarness().collect_result(_handle(
        tmp_path, {'type': 'error', 'kind': 'auth'}, {'type': 'error', 'kind': 'task'}))
    assert got.failure == 'task'


def test_a_limit_seen_last_still_owns_the_end(tmp_path):
    """fake.py:175-176 (the limit arm, untouched): the upgrade in the other
    direction already worked and must keep working."""
    got = FakeHarness().collect_result(_handle(
        tmp_path, {'type': 'error', 'kind': 'task'}, {'type': 'limit'}))
    assert got.failure == 'limit'


def test_a_clean_end_charges_nobody_and_the_exit_reason_follows_the_ended_code(tmp_path):
    """fake.py:186-189: with no limit and no error event nothing is charged, and the
    exit reason is the `ended` tombstone's code, not the stream's."""
    clean = FakeHarness().collect_result(_handle(tmp_path, {'type': 'result',
                                                            'summary': 'done'},
                                                 exit_code=0))
    assert (clean.failure, clean.exit_reason, clean.exit_code) == (None, 'ok', 0)
    assert clean.reported_summary == 'done'
    failed = FakeHarness().collect_result(_handle(tmp_path, {'type': 'result'},
                                                  exit_code=1))
    assert (failed.failure, failed.exit_reason, failed.exit_code) == (None, 'error', 1)


def test_a_rate_limit_and_a_kind_in_one_event_name_the_limit(tmp_path):
    """fake.py:179-186: one stream event carrying `error`, `kind` and `error:
    rate_limit` together. The real adapter (claude_code/adapter.py collect_result)
    lets any limit own the end before it looks at the error at all, so the limit
    wins over the kind; the fake must not report the kind."""
    got = FakeHarness().collect_result(_handle(
        tmp_path, {'type': 'error', 'kind': 'resource', 'error': 'rate_limit'}))
    assert got.failure == 'limit'
