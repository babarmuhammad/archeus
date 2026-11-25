"""T-1286: highest-risk gap probes for claude_sessions/sessions.py.

Source slice as the card numbers it: lines 118-248 at tip 6bbd3b44. In THIS
checkout (the round-9 fallback snapshot) that same code reads at the lines
quoted per probe below: `_cached_types_ok` 121-125, `_disk_cache_hit`
128-154, `_disk_cache_store` 157-163, `_response_id` 166-175,
`_parse_session` 178-218, `_tok`/`_sane_ubm` 221-234 and `_fold_claude`
237-303 (the card's 205/215/235 candidates are fold-body branches, which sit
past 248 here). Card line numbers are stale against this file; the behaviour,
not the number, is what is owned.

Selected branches - denial/fail-closed first, then boundaries, then error
paths. Each entry: source branch -> what must be refused or must hold.

162/183-186  stat fault -> fresh empty stats; memory AND disk never consulted
             (test_stat_failure_never_serves_warm_authority)
185/208-217  fold raises -> nothing published to memory or disk, `_cache_dirty`
             stays False (test_fold_failure_publishes_neither_cache)
150/121-125  key-set matches but count/title types are wrong -> no cache hit,
             reparse, corrected entry republished
             (test_disk_entry_with_the_right_keys_and_wrong_types_is_not_served)
149          key matches, a stats key is MISSING -> no hit (an entry served
             here would KeyError at the first indexed read), reparse, full key
             set republished (test_disk_entry_missing_a_key_is_reparsed_and_republished)
147          key matches except the schema number -> no hit, refold, entry
             republished under the current schema
             (test_disk_entry_written_under_another_schema_is_reparsed)
137/147-150  key matches, an EXTRA stats key -> no hit, reparse
             (test_extra_disk_field_forces_replay)
164/187-193  one key dimension moved -> refold; exact key -> memory hit with no
             disk read and no `iter_json` (test_each_key_dimension_invalidates...)
181/205-206  the fold is chosen by the transcript's own placement, not the
             active account, and settings/home are never read
             (test_which_fold_runs_is_decided_by_the_transcripts_home)
181/206-214  an alternate harness gets every record: no Claude fold fallback
             for a Claude-shaped record (test_path_harness_owns_fold_and_store_order)
183/208      torn final record via the real `iter_json`: the complete records
             before it still fold, in order
             (test_torn_title_keeps_complete_ordered_replay)
235/289-303  synthetic model excluded from models AND usage, repeated real
             model deduplicated while every record's usage is counted
             (test_synthetic_usage_excluded_real_usage_accumulates)
173-175/210  one response id folds once (count, usage, api_errors) while its
             metadata still counts; a non-assistant id is never deduped
             (test_one_response_id_is_counted_once_but_still_folds_metadata)
178/200-202  cold sessions own independent models/usage containers
             (test_cold_sessions_own_mutable_usage)
196/227-234  a usage_by_model read off the disk cache is sanitised before the
             memory cache and the caller can reach it
             (test_disk_hit_usage_is_sanitised_before_any_consumer_can_see_it)
215/267-272  api-error flag counts with no usage at all; a malformed nested
             message does not poison later replay
             (test_api_error_and_malformed_message_do_not_poison_later_replay)
205/254-266  out-of-order timestamps still set min/max, an invalid timestamp is
             ignored, branch/cwd keep the last non-empty value
             (test_extrema_ignore_invalid_and_context_uses_last_nonempty)

These are candidate branches chosen by reading the source, not measured
coverage. Seams (as the card names them): `os.stat`, `stats._load_disk_cache`
and `_cache_dirty`, `_t.iter_json`, `_harnesses.of_path`/`_homes`/`impl`,
`_iso_to_epoch`. `_info_cache` and the synthetic disk cache are cleared per
test. Every path is under `tmp_path`; no real home, settings file, credential
or environment value is read, and nothing here is Windows-only.
"""

import copy
import json
from types import SimpleNamespace

import pytest

from claude_sessions import sessions as s, stats


@pytest.fixture
def replay(monkeypatch):
    disk = {}
    monkeypatch.setattr(s, '_info_cache', {})
    monkeypatch.setattr(stats, '_load_disk_cache', lambda: disk)
    monkeypatch.setattr(stats, '_cache_dirty', False)
    monkeypatch.setattr(s._harnesses, 'of_path', lambda p: {'id': 'claude'})
    monkeypatch.setattr(s._harnesses, 'impl', lambda kind, hid: s._fold_claude)
    return disk


def _clocked(monkeypatch, mtime_ns=1, size=2):
    """`os.stat` inside the parser, without touching a real filesystem mtime."""
    clock = SimpleNamespace(st_mtime_ns=mtime_ns, st_size=size)
    monkeypatch.setattr(s, 'os', SimpleNamespace(stat=lambda p: clock))
    return clock


def test_extra_disk_field_forces_replay(replay, monkeypatch, tmp_path):
    p = str(tmp_path / 'a.jsonl')
    clock = _clocked(monkeypatch)
    replay[p] = {'key': [clock.st_mtime_ns, clock.st_size, s._STATS_SCHEMA],
                 'stats': dict(copy.deepcopy(s._EMPTY_STATS), obsolete=True)}
    seen = []
    monkeypatch.setattr(s._t, 'iter_json', lambda p: seen.append(p) or iter([
        {'type': 'ai-title', 'title': 'fresh'}]))
    assert s._parse_session(p)['title'] == 'fresh'
    assert seen == [p]
    assert 'obsolete' not in replay[p]['stats']


def test_disk_entry_missing_a_key_is_reparsed_and_republished(replay, monkeypatch,
                                                              tmp_path):
    """The same gate from the other side, and one level up: `test_session_cache
    .py:128` calls `_disk_cache_hit` and stops there, so nothing pins that a
    cold parse through `_parse_session` survives the entry (it must not KeyError
    on the indexed reads) and replaces it with a complete one."""
    p = str(tmp_path / 'grown.jsonl')
    clock = _clocked(monkeypatch, 11, 12)
    key = (clock.st_mtime_ns, clock.st_size, s._STATS_SCHEMA)
    stale = {k: v for k, v in dict(s._EMPTY_STATS, count=99).items()
             if k != 'api_errors'}
    replay[p] = {'key': list(key), 'stats': stale}
    reads = []
    monkeypatch.setattr(s._t, 'iter_json',
                        lambda path: reads.append(path) or iter([{'isApiErrorMessage': True}]))
    assert s._disk_cache_hit(p, key) == (False, None)
    got = s._parse_session(p)
    assert reads == [p], 'a wrong-shaped entry was served instead of reparsed'
    assert (got['count'], got['api_errors']) == (0, 1)
    assert replay[p]['stats'].keys() == s._EMPTY_STATS.keys()
    assert replay[p]['stats']['api_errors'] == 1 and replay[p]['key'] == list(key)


@pytest.mark.parametrize('bad', (
    {'count': True},           # `True == 1`: a boolean would be summed as one
    {'count': float('nan')},   # a non-finite count poisons every total
    {'count': float('inf')},
    {'title': 7},              # the row strips it: AttributeError, not a str
))
def test_disk_entry_with_the_right_keys_and_wrong_types_is_not_served(replay,
                                                                       monkeypatch,
                                                                       tmp_path,
                                                                       bad):
    """`_cached_types_ok` (sessions.py:121-125) is the half of the gate
    `test_session_cache.py` never reaches: an entry with the right key and the
    right key-SET but a `True` count, a NaN count or a non-string title is
    still refused, because those three values are indexed, summed and stripped
    by the rows that read them."""
    p = str(tmp_path / 'typed.jsonl')
    clock = _clocked(monkeypatch, 5, 6)
    key = (clock.st_mtime_ns, clock.st_size, s._STATS_SCHEMA)
    stale = dict(s._EMPTY_STATS, title='stale title', count=42)
    stale.update(bad)
    replay[p] = {'key': list(key), 'stats': stale}
    assert s._cached_types_ok(stale) is False, '%r passed the type gate' % (bad,)
    monkeypatch.setattr(s._t, 'iter_json', lambda path: iter([
        {'role': 'user', 'content': 'the real user text'}]))
    assert s._disk_cache_hit(p, key) == (False, None), '%r was served' % (bad,)
    got = s._parse_session(p)
    assert got['count'] == 1 and got['title'] == ''
    assert replay[p]['stats']['count'] == 1


def test_stat_failure_never_serves_warm_authority(replay, monkeypatch, tmp_path):
    p = str(tmp_path / 'missing')
    s._info_cache[p] = ((1, 2, s._STATS_SCHEMA), {'models': ['remote']})
    replay[p] = {'stats': {'models': ['remote']}}

    def fail(path):
        raise OSError('stat fault')

    monkeypatch.setattr(s, 'os', SimpleNamespace(stat=fail))
    monkeypatch.setattr(s, '_disk_cache_hit', lambda *a: pytest.fail('disk consulted'))
    got = s._parse_session(p)
    assert got == s._EMPTY_STATS and got is not s._EMPTY_STATS
    assert got['models'] == [] and got['usage_by_model'] == {}


def test_fold_failure_publishes_neither_cache(replay, monkeypatch, tmp_path):
    p = tmp_path / 'a.jsonl'
    p.write_text('{}\n', encoding='utf-8')

    def fail(obj, state):
        state['models'].append('partial')
        raise RuntimeError('fold fault')

    monkeypatch.setattr(s._harnesses, 'impl', lambda *a: fail)
    with pytest.raises(RuntimeError, match='fold fault'):
        s._parse_session(str(p))
    assert s._info_cache == {} and replay == {}
    assert stats._cache_dirty is False


def test_path_harness_owns_fold_and_store_order(replay, monkeypatch, tmp_path):
    p = tmp_path / 'a.jsonl'
    p.write_text('{}\n{}\n', encoding='utf-8')
    calls = []
    monkeypatch.setattr(s._harnesses, 'of_path', lambda path: {'id': 'alternate'})

    def select(kind, hid):
        calls.append((kind, hid))

        def fold(obj, state):
            assert str(p) not in s._info_cache and str(p) not in replay
            state['count'] += 7

        return fold

    monkeypatch.setattr(s._harnesses, 'impl', select)
    assert s._parse_session(str(p))['count'] == 14
    assert calls == [('fold', 'alternate')]
    assert replay[str(p)]['stats']['count'] == 14


def test_which_fold_runs_is_decided_by_the_transcripts_home(monkeypatch, tmp_path):
    """sessions.py:205-206: the transcript's OWN home picks the fold. The
    account archeus is talking to is Claude's here, and the record is written
    in Claude's shape (`gitBranch`, `isApiErrorMessage`, `message.usage`), so
    any parser that asked the active home - or fell through to `_fold_claude`
    because the record looked familiar - is caught by this test. Only
    `harnesses._homes` is faked; `of_path` is the real placement rule."""
    disk = {}
    monkeypatch.setattr(s, '_info_cache', {})
    monkeypatch.setattr(stats, '_load_disk_cache', lambda: disk)
    monkeypatch.setattr(stats, '_cache_dirty', False)

    claude_home = tmp_path / 'claude-home'
    codex_home = tmp_path / 'codex-home'
    (claude_home / 'projects').mkdir(parents=True)
    (codex_home / 'sessions').mkdir(parents=True)
    p = codex_home / 'sessions' / 'rollout-01.jsonl'
    p.write_text(json.dumps({'type': 'assistant', 'gitBranch': 'main',
                             'isApiErrorMessage': True,
                             'message': {'role': 'assistant', 'model': 'gpt-4o-mini',
                                         'usage': {'input_tokens': 5}}}) + '\n',
                 encoding='utf-8')

    def boom(*a, **k):
        raise AssertionError('the parse asked the active account what to do')

    monkeypatch.setattr(s._harnesses, '_homes',
                        lambda: [('claude', str(claude_home)), ('codex', str(codex_home))])
    monkeypatch.setattr(s._harnesses, 'home_dir', boom)
    monkeypatch.setattr(s._c, 'load_settings', boom)
    asked = []

    def fold_impl(kind, hid):
        asked.append((kind, hid))

        def foreign_fold(obj, state):
            state['count'] += 1

        return foreign_fold

    monkeypatch.setattr(s._harnesses, 'impl', fold_impl)
    monkeypatch.setattr(s, '_fold_claude', boom)   # no Claude fold fallback

    got = s._parse_session(str(p))
    assert asked == [('fold', 'codex')], asked
    assert got['count'] == 1
    # the Claude field names in a foreign transcript folded to nothing at all
    assert got['branch'] == '' and got['api_errors'] == 0 and got['models'] == []
    assert got['usage_by_model'] == {}
    assert disk[str(p)]['stats']['count'] == 1


def test_each_key_dimension_invalidates_but_exact_hit_skips_disk(replay, monkeypatch,
                                                                  tmp_path):
    p = str(tmp_path / 'a')
    clock = _clocked(monkeypatch)
    reads = []
    monkeypatch.setattr(s._t, 'iter_json', lambda p: reads.append(p) or iter([]))
    first = s._parse_session(p)
    with monkeypatch.context() as patch:
        patch.setattr(s, '_disk_cache_hit', lambda *a: pytest.fail('memory miss'))
        assert s._parse_session(p) is first
    clock.st_mtime_ns = 3
    second = s._parse_session(p)
    clock.st_size = 4
    third = s._parse_session(p)
    assert first is not second and second is not third
    assert reads == [p, p, p]


def test_disk_entry_written_under_another_schema_is_reparsed(replay, monkeypatch,
                                                             tmp_path):
    """The `list(key)` operand of sessions.py:147, end to end. The disk entry
    below differs from the live key by the schema number ONLY - same mtime,
    same size, same file bytes - and `test_session_cache.py` reaches that by
    bumping `_STATS_SCHEMA` around a `_disk_cache_hit` call, so nothing pinned
    that the cold parse runs and republishes under the current schema."""
    p = str(tmp_path / 'upgraded.jsonl')
    clock = _clocked(monkeypatch, 21, 22)
    key = (clock.st_mtime_ns, clock.st_size, s._STATS_SCHEMA)
    replay[p] = {'key': [clock.st_mtime_ns, clock.st_size, s._STATS_SCHEMA - 1],
                 'stats': dict(s._EMPTY_STATS, count=99, models=['stale'])}
    reads = []
    monkeypatch.setattr(s._t, 'iter_json', lambda path: reads.append(path) or iter([
        {'role': 'assistant', 'message': {'role': 'assistant',
                                          'model': 'claude-sonnet-5'}}]))
    assert s._disk_cache_hit(p, key) == (False, None)
    got = s._parse_session(p)
    assert reads == [p] and got['count'] == 1 and got['models'] == ['claude-sonnet-5']
    assert replay[p]['key'] == list(key)


def test_disk_hit_usage_is_sanitised_before_any_consumer_can_see_it(replay,
                                                                    monkeypatch,
                                                                    tmp_path):
    """sessions.py:196 with `_sane_ubm` (227-234): the single place a
    `usage_by_model` written by an older archeus is filtered, and it has to run
    before the entry is handed to the memory cache and to the caller, because
    the token tables sum it. No other test file reaches `_sane_ubm` through the
    parser, and the parse must not run: this is the disk hit, not a re-read."""
    p = str(tmp_path / 'poisoned.jsonl')
    clock = _clocked(monkeypatch, 31, 32)
    key = (clock.st_mtime_ns, clock.st_size, s._STATS_SCHEMA)
    replay[p] = {'key': list(key), 'stats': dict(
        s._EMPTY_STATS, count=3,
        usage_by_model={'good': {'in': 4, 'out': float('nan'), 'cache_read': 'many',
                                 'cache_create': None, 'junk': 1},
                        'bogus': 'not-a-mapping'})}
    monkeypatch.setattr(s._t, 'iter_json', lambda path: pytest.fail('re-parsed'))
    got = s._parse_session(p)
    assert got['usage_by_model'] == {
        'good': {'in': 4, 'out': 0, 'cache_read': 0, 'cache_create': 0}}
    assert s._info_cache[p][1]['usage_by_model'] == got['usage_by_model']


def test_torn_title_keeps_complete_ordered_replay(replay, tmp_path):
    p = tmp_path / 'a.jsonl'
    rows = [{'type': 'ai-title', 'title': 'first'},
            {'type': 'ai-title', 'title': 'second'},
            {'role': 'user', 'content': 'complete user text'}]
    p.write_bytes(('\n'.join(map(json.dumps, rows)) + '\n{"title":').encode())
    got = s._parse_session(str(p))
    assert (got['title'], got['preview'], got['count']) == (
        'first', 'complete user text', 1)
    assert replay[str(p)]['stats'] == got


def test_cold_sessions_own_mutable_usage(replay, tmp_path):
    paths = [tmp_path / name for name in ('a.jsonl', 'b.jsonl')]
    for p in paths:
        p.write_text('{}\n', encoding='utf-8')
    a, b = [s._parse_session(str(p)) for p in paths]
    a['models'].append('private')
    a['usage_by_model']['private'] = {'in': 9}
    assert b['models'] == [] and b['usage_by_model'] == {}
    assert s._EMPTY_STATS['models'] == [] and s._EMPTY_STATS['usage_by_model'] == {}


def test_synthetic_usage_excluded_real_usage_accumulates(replay):
    state = copy.deepcopy(s._EMPTY_STATS)
    for model in ('<synthetic>', 'real', 'real'):
        s._fold_claude({'message': {'role': 'assistant', 'model': model,
                                   'usage': {'input_tokens': 2, 'output_tokens': None,
                                             'cache_read_input_tokens': 3,
                                             'cache_creation_input_tokens': 4}}}, state)
    assert state['models'] == ['real'] and state['count'] == 3
    assert state['usage_by_model'] == {
        'real': {'in': 4, 'out': 0, 'cache_read': 6, 'cache_create': 8}}


def test_one_response_id_is_counted_once_but_still_folds_metadata(replay, tmp_path):
    """sessions.py:173-175 and 209-212: Claude Code writes one line per content
    block of the SAME response, all carrying one id. The id must be deduped for
    count/usage/api_errors and must NOT suppress the metadata of the last
    block; and a line that is not `type: assistant` must never be deduped even
    when it carries that same id (`_response_id` gates on the type)."""
    p = tmp_path / 'blocks.jsonl'

    def block(branch):
        return {'type': 'assistant', 'gitBranch': branch,
                'isApiErrorMessage': True,
                'message': {'id': 'msg_7', 'role': 'assistant',
                            'model': 'claude-haiku-4',
                            'usage': {'input_tokens': 3, 'output_tokens': 2,
                                      'cache_read_input_tokens': 1,
                                      'cache_creation_input_tokens': 4}}}

    rows = [block('a'), block('b'),
            {'type': 'user', 'message': {'id': 'msg_7', 'role': 'user',
                                         'content': 'and the second response?'}}]
    p.write_text('\n'.join(map(json.dumps, rows)) + '\n', encoding='utf-8')
    got = s._parse_session(str(p))
    assert got['count'] == 2, 'a repeated response block was counted twice'
    assert got['api_errors'] == 1, 'the api-error flag was counted per block'
    assert got['usage_by_model'] == {
        'claude-haiku-4': {'in': 3, 'out': 2, 'cache_read': 1, 'cache_create': 4}}
    assert got['models'] == ['claude-haiku-4']
    assert got['branch'] == 'b', "the repeat's metadata was suppressed too"
    assert got['preview'] == 'and the second response?'


def test_extrema_ignore_invalid_and_context_uses_last_nonempty(replay, monkeypatch):
    monkeypatch.setattr(s, '_iso_to_epoch', lambda ts: {'late': 9, 'early': 2}.get(ts))
    state = copy.deepcopy(s._EMPTY_STATS)
    for obj in ({'timestamp': 'late', 'gitBranch': 'a', 'cwd': 'one'},
                {'timestamp': 'early', 'gitBranch': 'b', 'cwd': 'two'},
                {'timestamp': 'bad', 'gitBranch': '', 'cwd': ''}):
        s._fold_claude(obj, state)
    assert (state['first_ts'], state['last_ts'], state['branch'], state['cwd']) == (
        2, 9, 'b', 'two')


def test_api_error_and_malformed_message_do_not_poison_later_replay(replay, tmp_path):
    p = tmp_path / 'a.jsonl'
    rows = [{'isApiErrorMessage': True}, {'message': ['malformed']},
            {'role': 'user', 'content': 'later complete message'}]
    p.write_text('\n'.join(map(json.dumps, rows)), encoding='utf-8')
    got = s._parse_session(str(p))
    assert got['api_errors'] == 1 and got['preview'] == 'later complete message'
