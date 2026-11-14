"""T-1796 · Probe the Codex branches in claude_sessions/codex.py that no test pins yet.

Source ranges at the current tip of pv20-fxp5, located by reading the source:

 1. codex.py:169-179  _count: a BOM on the first line, a non-UTF-8 byte and a torn
                      last line; the valid turns still count
                      (transcripts.py:48 strips the BOM, :37 decodes with replace)
 2. codex.py:169-172  _count: a rollout_path that is a directory counts 0
                      (transcripts.py:36-38 swallows the OSError)
 3. codex.py:456-466  rate_limits: a directory named like a rollout is not a
                      rollout, even when it is the newest entry
 4. codex.py:474      rate_limits: a non-dict payload whose raw line carries the
                      prefilter substring crashes (AttributeError, strict xfail)
 5. codex.py:695-699  _config_model: config.toml that is a directory is no model
                      (OSError swallowed at :698)
 6. codex.py:47-48,58-68  db_path/_rows: a state_*.sqlite that is a directory is
                      no sessions, not an exception
 7. codex.py:205      fold: a session_meta cwd that is not a string crashes in
                      real_cwd (codex.py:75, AttributeError, strict xfail)
 8. codex.py:268      _spend: a token_count info that is a non-dict crashes
                      (AttributeError, strict xfail); the next valid one must still bank
 9. codex.py:592-594  mcp_list: a non-dict row crashes the whole list
                      (AttributeError at codex.py:592, strict xfail)

Every rollout, config and database is built under tmp_path. harnesses.exe and
proc.run are faked; no subprocess, no network, no real CODEX_HOME or home.
"""

import json
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest                                            # noqa: E402

from claude_sessions import codex, harnesses, proc, sessions   # noqa: E402


def _stats():
    return dict(sessions._EMPTY_STATS, models=[], usage_by_model={})


def _rollout(home, name, lines, mtime=None):
    d = os.path.join(home, 'sessions', '2026', '11')
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, name)
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        for obj in lines:
            f.write(obj if isinstance(obj, str) else json.dumps(obj))
            f.write('\n')
    if mtime is not None:
        os.utime(p, (mtime, mtime))
    return p


def _limit(primary=None, secondary=None):
    return {'payload': {'rate_limits': {'primary': primary, 'secondary': secondary}}}


def _turn(kind):
    return {'type': 'event_msg', 'payload': {'type': kind, 'message': 'x'}}


def _token_count(inp, cached, out):
    return {'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
        'total_token_usage': {'input_tokens': inp, 'cached_input_tokens': cached,
                              'output_tokens': out}}}}


def test_a_bom_a_bad_byte_and_a_torn_tail_still_count_the_turns(tmp_path):
    p = tmp_path / 'r.jsonl'
    good = json.dumps(_turn('user_message')).encode('utf-8')
    bad = b'{"type":"event_msg","payload":{"type":"user_message","message":"\xff"}}'
    tail = b'{"type":"event_msg","payload":{"type":"agent_mess'
    p.write_bytes(b'\xef\xbb\xbf' + good + b'\n' + bad + b'\n'
                  + json.dumps(_turn('agent_message')).encode('utf-8') + b'\n' + tail)
    assert codex._count(str(p)) == 3


def test_a_rollout_path_that_is_a_directory_counts_zero(tmp_path):
    d = tmp_path / 'rollout-2026.jsonl'
    d.mkdir()
    assert codex._count(str(d)) == 0


def test_a_directory_named_like_a_rollout_is_not_read_as_one(tmp_path):
    home = str(tmp_path)
    _rollout(home, 'real.jsonl', [_limit({'used_percent': 12, 'window_minutes': 300})],
             mtime=1_700_000_000)
    bogus = os.path.join(home, 'sessions', '2026', '11', 'bogus.jsonl')
    os.makedirs(bogus)
    os.utime(bogus, (1_900_000_000, 1_900_000_000))
    assert codex.rate_limits(home) == [('session', 12.0, '')]


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: codex.py:474 a non-dict payload whose raw line '
                          'carries the rate_limit prefilter raises instead of being skipped')
def test_a_non_dict_payload_that_names_a_rate_limit_is_skipped(tmp_path):
    home = str(tmp_path)
    _rollout(home, 'r.jsonl', [
        {'type': 'event_msg', 'payload': 'rate_limit'},
        _limit({'used_percent': 12, 'window_minutes': 300}),
    ])
    assert codex.rate_limits(home) == [('session', 12.0, '')]


def test_a_config_toml_that_is_a_directory_is_no_model(tmp_path):
    home = str(tmp_path)
    os.makedirs(os.path.join(home, 'config.toml'))
    assert codex._config_model(home) == ''
    assert codex.models(home) == []


def test_a_state_database_that_is_a_directory_is_no_sessions(tmp_path):
    home = str(tmp_path)
    os.makedirs(os.path.join(home, 'state_5.sqlite'))
    enc = codex._enc('C:\\work\\alpha')
    assert codex.has_project(home, enc) is False
    assert codex.projects(home) == []


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: codex.py:75 real_cwd called from codex.py:205 '
                          'crashes on a non-string session_meta cwd')
def test_a_non_string_session_meta_cwd_is_skipped_not_a_crash():
    s = _stats()
    codex.fold({'type': 'session_meta', 'payload': {'cwd': 5}}, s)
    assert s['cwd'] == ''


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: codex.py:268 _spend calls .get on a non-dict info, '
                          'so one bad token_count aborts the fold')
def test_a_token_count_with_a_non_dict_info_is_skipped_and_the_next_banks():
    s = _stats()
    codex.fold({'type': 'event_msg', 'payload': {'type': 'token_count', 'info': [1]}}, s)
    codex.fold(_token_count(10, 4, 3), s)
    assert s['usage_by_model'] == {
        'codex': {'in': 6, 'out': 3, 'cache_read': 4, 'cache_create': 0}}


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: codex.py:592 mcp_list calls .get on a non-dict row, '
                          'so one bad row aborts the whole list')
def test_a_non_dict_mcp_row_is_skipped_and_the_others_are_kept(monkeypatch):
    rows = [5, {'name': 'good', 'enabled': True,
                'transport': {'type': 'stdio', 'command': 'x', 'args': [], 'env': {}}}]
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: '/fake/bin/codex')
    monkeypatch.setattr(proc, 'run', lambda *a, **k: types.SimpleNamespace(
        returncode=0, stdout=json.dumps(rows), stderr=''))
    assert [r['name'] for r in codex.mcp_list('')] == ['good']
