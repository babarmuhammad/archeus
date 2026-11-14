"""T-1705 · gap probes for claude_sessions/loops.py: a damaged registry, the expiry
edges, a transcript that predates the loop, a pid that cannot be probed, a
malformed timestamp, and an emptied journal. The registry, project folder, pid
probe and clock are all faked; nothing is launched and nothing is scheduled.
"""

import json
import os
import time
from types import SimpleNamespace

import pytest

from claude_sessions import loops, proc, store

BASE = 1_800_000_000


@pytest.fixture
def clock(monkeypatch):
    now = [float(BASE)]
    monkeypatch.setattr(loops, 'time', SimpleNamespace(
        time=lambda: now[0], strftime=time.strftime, localtime=time.localtime))
    return now


def test_a_registry_whose_loops_field_is_not_a_list_reads_as_empty(tmp_path, clock):
    with open(loops.registry_path(str(tmp_path)), 'w', encoding='utf-8') as f:
        f.write('{"loops": "oops"}')
    assert loops.listing(str(tmp_path), with_activity=False) == []
    row = loops.record(str(tmp_path), 'enc', str(tmp_path), '', 'x', 0)
    assert [r['id'] for r in loops.listing(str(tmp_path), with_activity=False)] == [row['id']]


def test_a_truncated_registry_is_set_aside_and_the_next_loop_still_records(tmp_path, clock):
    with open(loops.registry_path(str(tmp_path)), 'w', encoding='utf-8') as f:
        f.write('{"loops": [{"id": "ab')
    row = loops.record(str(tmp_path), 'enc', str(tmp_path), '', 'x', 0)
    assert [r['id'] for r in loops._load(str(tmp_path))] == [row['id']]
    assert [p for p in os.listdir(tmp_path) if p.startswith('archeus-loops.json.corrupt-')]


def test_a_zero_ttl_gets_the_default_expiry_not_an_instant_one(tmp_path, clock):
    row = loops.record(str(tmp_path), 'enc', str(tmp_path), '1h', 'x', 0,
                       kind='schedule', ttl=0)
    assert row['expires'] - row['started'] == loops.DEFAULT_TTL
    assert loops.listing(str(tmp_path), with_activity=False)[0]['expired'] is False


def test_expiry_is_inclusive_at_the_instant_and_expires_in_never_goes_negative(
        tmp_path, clock, monkeypatch):
    monkeypatch.setattr(loops, 'is_scheduled', lambda i: True)
    row = loops.record(str(tmp_path), 'enc', str(tmp_path), '1h', 'x', 0,
                       kind='schedule', ttl=100)
    clock[0] = row['expires'] - 1
    assert loops.listing(str(tmp_path), with_activity=False)[0]['expired'] is False
    clock[0] = row['expires']
    got = loops.listing(str(tmp_path), with_activity=False)[0]
    assert got['expired'] is True
    assert got['expires_in'] == 0


def test_a_transcript_last_touched_before_the_loop_is_not_its_transcript(
        tmp_path, clock, monkeypatch):
    folder = tmp_path / 'projects' / 'enc'
    folder.mkdir(parents=True)
    monkeypatch.setattr(store, 'project_folder', lambda cfgdir, enc: str(folder))
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: True)
    row = loops.record(str(tmp_path), 'enc', str(tmp_path), '', 'x', 4242)
    clock[0] = row['started'] + 10

    stale = folder / 'old.jsonl'
    stale.write_text('{}\n', encoding='utf-8')
    os.utime(stale, (row['started'] - 6, row['started'] - 6))
    got = loops.listing(str(tmp_path))[0]
    assert 'transcript' not in got and got['last_activity'] == 0

    edge = folder / 'edge.jsonl'
    edge.write_text('{}\n', encoding='utf-8')
    os.utime(edge, (row['started'] - 5, row['started'] - 5))
    assert loops.listing(str(tmp_path))[0]['transcript'] == 'edge'


def test_a_pid_that_cannot_be_probed_is_shown_as_unknown_not_running(
        tmp_path, clock, monkeypatch):
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: None)
    loops.record(str(tmp_path), 'enc', str(tmp_path), '', 'x', 4242)
    got = loops.listing(str(tmp_path))[0]
    assert got['running'] is False
    assert got['unknown_pid'] is True
    assert got['iterations'] == 0


@pytest.mark.xfail(strict=True, reason=(
    "loops.py:166 ts.replace on an int timestamp raises AttributeError, which the "
    "ValueError handler at loops.py:167 does not catch; listing() swallows it at "
    "loops.py:205 and reports 0 iterations for the whole transcript"))
def test_one_malformed_timestamp_does_not_cancel_the_count_of_the_others(
        tmp_path, clock, monkeypatch):
    folder = tmp_path / 'projects' / 'enc'
    folder.mkdir(parents=True)
    monkeypatch.setattr(store, 'project_folder', lambda cfgdir, enc: str(folder))
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: True)
    row = loops.record(str(tmp_path), 'enc', str(tmp_path), '', 'x', 4242)
    clock[0] = row['started'] + 300

    lines = [{'type': 'assistant', 'timestamp': 12345}]
    for offset in (60, 120):
        stamp = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(BASE + offset))
        lines.append({'type': 'assistant', 'timestamp': stamp})
    jsonl = folder / 'sess.jsonl'
    with open(jsonl, 'w', encoding='utf-8') as f:
        for obj in lines:
            f.write(json.dumps(obj) + '\n')
    os.utime(jsonl, (BASE + 200, BASE + 200))

    got = loops.listing(str(tmp_path))[0]
    assert got['iterations'] == 2, got


def test_an_emptied_journal_takes_its_block_out_and_keeps_the_users_prose(
        tmp_path, clock):
    md = tmp_path / 'CLAUDE.md'
    md.write_text('# Mine\n\nKeep this.\n', encoding='utf-8')
    row = {'path': str(tmp_path), 'text': '/loop check',
           'journal': [{'at': BASE, 'ok': True, 'text': 'ran fine'}]}
    assert loops.write_journal_block(row) is True
    assert 'ran fine' in md.read_text(encoding='utf-8')

    row['journal'] = []
    assert loops.write_journal_block(row) is True
    text = md.read_text(encoding='utf-8')
    assert 'ran fine' not in text
    assert 'recent runs' not in text
    assert 'Keep this.' in text
