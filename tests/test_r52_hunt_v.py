"""R52 hunt V probes: accounts, limits and config in claude_sessions.

Each probe is a strict xfail that states the defect it pins. Everything runs
under Sandbox or tmp_path, so no real account home is read.
"""

import json
import os
import subprocess
import sys
import time
import urllib.request

import pytest

from harness import Sandbox
from claude_sessions import diskgc, sessions, versions


def _assistant(msg_id, block, out_tokens):
    return {'type': 'assistant', 'timestamp': '2026-11-18T10:00:00Z',
            'message': {'id': msg_id, 'role': 'assistant', 'model': 'claude-sonnet-5',
                        'usage': {'input_tokens': 10, 'output_tokens': out_tokens,
                                  'cache_read_input_tokens': 0,
                                  'cache_creation_input_tokens': 0},
                        'content': [block]}}


@pytest.mark.xfail(strict=True, reason=(
    "R52 probe: Claude Code writes one transcript line per content block of an "
    "API response, all carrying the same message id and the same usage. "
    "_fold_claude sums the usage of every line, so one response is counted once "
    "per block"))
def test_r52_hunt_v_a_one_response_split_over_lines_counts_its_usage_once(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    f = tmp_path / 'split.jsonl'
    rows = [_assistant('msg_01', {'type': 'text', 'text': 'reading'}, 100),
            _assistant('msg_01', {'type': 'tool_use', 'id': 't1', 'name': 'Read', 'input': {}}, 100)]
    f.write_text('\n'.join(json.dumps(r) for r in rows) + '\n', encoding='utf-8')
    stats = sessions._parse_session(str(f))
    assert stats['usage_by_model']['claude-sonnet-5']['out'] == 100


def _stamp(path, payload):
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh)


@pytest.mark.xfail(strict=True, reason=(
    "R52 probe: released() treats any cache whose fetched stamp is in the future "
    "as fresh (time.time() - fetched is negative, so it is under CACHE_TTL), so a "
    "clock that stepped back serves the cached list without ever refetching"))
def test_r52_hunt_v_b_a_released_cache_stamped_in_the_future_is_refetched(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    _stamp(versions._cache_path(), {'latest': '9.9.9', 'stable': '9.9.8', 'versions': ['9.9.9'],
                                    'fetched': time.time() + 10 * 86400})
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append(req)
        raise OSError('offline for this probe')

    monkeypatch.setattr(urllib.request, 'urlopen', fake_urlopen)
    versions.released()
    assert calls, 'a fetched stamp in the future must not count as fresh'


@pytest.mark.xfail(strict=True, reason=(
    "R52 probe: self_released() has the same future-stamp hole as released(): a "
    "PyPI answer stamped ahead of the clock is served for as long as the clock "
    "takes to catch up"))
def test_r52_hunt_v_c_a_self_cache_stamped_in_the_future_is_refetched(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    _stamp(versions._self_cache_path(), {'latest': '9.9.9', 'fetched': time.time() + 10 * 86400})
    calls = []

    def fake_urlopen(req, timeout=None):
        calls.append(req)
        raise OSError('offline for this probe')

    monkeypatch.setattr(urllib.request, 'urlopen', fake_urlopen)
    versions.self_released()
    assert calls, 'a fetched stamp in the future must not count as fresh'


@pytest.mark.skipif(sys.platform != 'win32', reason='directory junctions are a Windows form')
@pytest.mark.xfail(strict=True, reason=(
    "R52 probe: diskgc._prune_tree walks with os.walk, which descends into a "
    "directory junction under file-history (Python 3.10 reports it as a real "
    "directory). The files behind it are counted in the dry run, then refused by "
    "_remove on apply, so the report overstates what a sweep would delete"))
def test_r52_hunt_v_d_dry_run_does_not_count_files_behind_a_junction(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    cfg = tmp_path / 'acct'
    history = cfg / 'file-history'
    history.mkdir(parents=True)
    outside = tmp_path / 'elsewhere'
    outside.mkdir()
    old_file = outside / 'old.bin'
    old_file.write_bytes(b'x' * 1000)
    long_ago = time.time() - 100 * 86400
    os.utime(old_file, (long_ago, long_ago))
    link = history / 'link'
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(outside)], check=True,
                   capture_output=True)
    try:
        res = diskgc.run(days=1, apply=False, cfgdir=str(cfg))
    finally:
        os.rmdir(link)
    assert res['bytes'] == 0
