"""fyq1298 (triage of Qwen T-2639 F1-F4 and T-2641 F1, F3, F7, F9): the S3 fixes."""
import builtins
import io
import json
import os
import sys
import time

import pytest

from claude_sessions import jsonstore
from claude_sessions import proc
from claude_sessions import quota
from claude_sessions import repos
from claude_sessions import rotate
from claude_sessions import statusline
from claude_sessions import testfilter_hook as th

FILTER = os.path.join(os.path.dirname(os.path.abspath(th.__file__)),
                      'testfilter_filter.py').replace('\\', '/')


def _rewritten(monkeypatch, capsys, command):
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps({'tool_input': {'command': command}})))
    assert th.main() == 0
    out = capsys.readouterr().out
    return json.loads(out)['hookSpecificOutput']['updatedInput']['command'] if out else None


def _py():
    return sys.executable.replace('\\', '/')


_OWNER = ('OWNER: a # inside quotes is not a comment, so the rewrite is correct; this pin '
          'enshrined the old refusal. Recommendation: assert the rewrite keeps the quoted '
          'argument intact (see tests/test_fyq1329_triage_fixes.py)')


@pytest.mark.xfail(strict=True, reason=_OWNER)
def test_hash_inside_double_quotes_after_a_single_quote_is_not_split(monkeypatch, capsys):
    assert _rewritten(monkeypatch, capsys, 'pytest -k "it\'s" \'x # y\' -q') is None


@pytest.mark.xfail(strict=True, reason=_OWNER)
def test_hash_inside_single_quotes_after_a_double_quote_is_not_split(monkeypatch, capsys):
    assert _rewritten(monkeypatch, capsys, 'pytest -k \'a"b\' "c # d" -x') is None


def test_escaped_backslash_before_quote_still_splits_at_the_comment(monkeypatch, capsys):
    got = _rewritten(monkeypatch, capsys, 'pytest "a\\\\" # keep me')
    assert got == f'set -o pipefail; pytest "a\\\\" 2>&1 | "{_py()}" "{FILTER}" # keep me  # archeus-testfilter'


def test_tab_before_hash_is_a_comment_start(monkeypatch, capsys):
    got = _rewritten(monkeypatch, capsys, 'pytest -q\t# wip')
    assert got == f'set -o pipefail; pytest -q 2>&1 | "{_py()}" "{FILTER}" # wip  # archeus-testfilter'


@pytest.mark.xfail(strict=True, reason=_OWNER)
def test_escaped_space_before_hash_is_not_a_comment(monkeypatch, capsys):
    assert _rewritten(monkeypatch, capsys, 'pytest a\\ #b') is None


def test_missing_filter_script_declines(monkeypatch, capsys):
    monkeypatch.setattr(th.os.path, 'isfile', lambda p: False)
    assert _rewritten(monkeypatch, capsys, 'pytest -q') is None


def test_empty_interpreter_path_declines(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'executable', '')
    assert _rewritten(monkeypatch, capsys, 'pytest -q') is None


def test_mark_offered_fails_closed_when_the_stamp_write_returns_false(tmp_path, monkeypatch):
    monkeypatch.setattr(quota, '_offer_stamp', lambda sid: str(tmp_path / ('stamp-' + sid)))
    monkeypatch.setattr(quota._c, 'write_atomic', lambda path, text, mode=None, errors='strict': False)
    assert quota.mark_offered('s1') is False


def test_rotation_row_does_not_say_moving_when_offer_declined(monkeypatch, tmp_path):
    monkeypatch.setattr(statusline, '_live_pct', lambda data: 99.0)
    monkeypatch.setattr(rotate, 'enabled', lambda: True)
    monkeypatch.setattr(rotate, 'threshold', lambda: 95)
    monkeypatch.setattr(rotate, 'next_account', lambda: 'acct-b')
    monkeypatch.setattr(rotate, 'name_of', lambda acct: 'b')
    monkeypatch.setattr(rotate, 'hands_off', lambda: True)
    monkeypatch.setattr(rotate, 'recently_offered', lambda sid: False)
    monkeypatch.setattr(rotate, 'offer', lambda *a, **k: (False, 'could not stamp the offer'))
    row = statusline._rotate_bit({'session_id': 'S1', 'cwd': str(tmp_path)})
    assert statusline.plain(row) == '99% — continue on b'


def _isolate(monkeypatch, tmp_path):
    from claude_sessions import config as cfg
    monkeypatch.setattr(cfg, 'config_dir', str(tmp_path / 'cfg'))
    os.makedirs(str(tmp_path / 'cfg'), exist_ok=True)


def test_any_cache_lock_oserror_skips_the_save_like_a_timeout(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)

    class Broken:
        def __enter__(self):
            raise PermissionError(13, 'denied')

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(proc, 'file_lock', lambda path, wait=10.0, stale=30.0: Broken())
    repos._save_cache({'repos': {'x': {'at': time.time()}}, 'roots': {}})
    assert not os.path.exists(repos._cache_file())


def test_save_cache_does_not_overwrite_a_cache_that_turns_unreadable(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    cache = repos._cache_file()
    with open(cache, 'w', encoding='utf-8') as f:
        f.write('{"repos": {}}')
    with open(cache, 'rb') as f:
        before = f.read()
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    real_open = builtins.open

    def unreadable_cache(file, *a, **k):
        if os.path.abspath(str(file)) == os.path.abspath(cache):
            raise PermissionError(13, 'denied')
        return real_open(file, *a, **k)

    monkeypatch.setattr(builtins, 'open', unreadable_cache)
    repos._save_cache({'repos': {'x': {'at': time.time()}}, 'roots': {}})
    monkeypatch.setattr(builtins, 'open', real_open)
    with real_open(cache, 'rb') as f:
        assert f.read() == before
