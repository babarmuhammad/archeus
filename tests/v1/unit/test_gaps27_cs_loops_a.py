"""T-1849: claude_sessions/loops.py branches no earlier test pins (gaps27 cs-loops A).

Probes, by source line:
- loops.py:86-93    _load / _save: a registry of the wrong shape, an unreadable file, MAX_KEPT eviction
- loops.py:117-120  record(): ttl and the default name
- loops.py:127-149  _newest_transcript(): a row missing started, the mtime boundary
- loops.py:174-208  listing(): non-object rows, missing fields, bad expires, clock stepped back
- loops.py:211-249  stop(): repeated stops, a failed unschedule
- loops.py:252-268  forget() / renew(): unknown ids, negative ttl
- loops.py:280-385  task_name / _interval_minutes / schedule / unschedule / cron: hostile ids, interval forms
- loops.py:396-439  run_once(): the exact expiry instant, an unreadable registry
- loops.py:472-485  _default_prompt(): loop.md with a BOM, the 25 KB cap
- loops.py:506-538  write_journal_block(): newlines and control characters in CLAUDE.md

Pinned already by tests/test_loops.py, test_gaps9_loops_a.py / _b.py,
test_gaps18_loops_a.py and test_gaps22_loops_a.py: the command grammar, the
registry corruption set-aside, the zero ttl, expiry at the instant, the 0m and
30s floors, the crontab tags, run_once bookkeeping, the rewrite of the CLAUDE.md
block, the 40-row cap by count. Not repeated here.

Everything is faked: the clock, proc.run, proc.pid_alive, proc.kill_tree, the
scheduler, the claude run, the project folder. Each test writes only under tmp_path.
"""

import builtins
import json
import os
import time
from types import SimpleNamespace

import pytest

from claude_sessions import events, jsonstore, loops, proc, store

BASE = 1_800_000_000


class _Ok:
    def __init__(self, stdout='', stderr='', returncode=0):
        self.stdout, self.stderr, self.returncode = stdout, stderr, returncode


@pytest.fixture(autouse=True)
def _event_log_stays_in_tmp(monkeypatch, tmp_path):
    """A quarantined registry is logged through events.record, which appends to
    the real account dir (events.path). Keep that write under tmp_path."""
    monkeypatch.setattr(events, 'path', lambda: str(tmp_path / 'archeus-events.jsonl'))


@pytest.fixture
def clock(monkeypatch):
    now = [float(BASE)]
    monkeypatch.setattr(loops, 'time', SimpleNamespace(
        time=lambda: now[0], strftime=time.strftime, localtime=time.localtime))
    return now


@pytest.fixture
def no_pids(monkeypatch):
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: False)


@pytest.fixture
def no_scheduler(monkeypatch):
    monkeypatch.setattr(loops, 'is_scheduled', lambda i: True)


@pytest.fixture
def isolated_unreadable(monkeypatch):
    monkeypatch.setattr(jsonstore, 'unreadable', set())


@pytest.fixture
def unreadable_registry(monkeypatch, tmp_path, isolated_unreadable):
    """The registry cannot be read (a lock, no access) but the file is there.
    Only jsonstore's read is faulted; the test's own I/O is untouched."""
    reg = os.path.abspath(loops.registry_path(str(tmp_path)))
    real_open = builtins.open

    def fake_open(path, *a, **kw):
        if os.path.abspath(str(path)) == reg:
            raise PermissionError(13, 'locked by another process', str(path))
        return real_open(path, *a, **kw)

    monkeypatch.setattr(jsonstore, 'open', fake_open, raising=False)
    return reg


def _write_registry(cfgdir, obj, bom=False, crlf=False):
    text = json.dumps(obj, indent=2)
    if crlf:
        text = text.replace('\n', '\r\n')
    data = text.encode('utf-8')
    if bom:
        data = b'\xef\xbb\xbf' + data
    with open(loops.registry_path(str(cfgdir)), 'wb') as f:
        f.write(data)


def _read_bytes(path):
    with open(path, 'rb') as f:
        return f.read()


# ── stored records of the wrong shape ───────────────────────

def test_a_bare_row_with_only_an_id_lists_without_crashing(tmp_path, clock, monkeypatch):
    """loops.py:182-206 reads every optional field with .get() and sets kind by
    setdefault, so a row holding only an id must list as a session that is
    running while its pid probes alive, with no transcript and no iterations."""
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: True)
    _write_registry(tmp_path, {'loops': [{'id': 'abc'}]})
    got = loops.listing(str(tmp_path))
    assert len(got) == 1
    assert got[0]['id'] == 'abc' and got[0]['kind'] == 'session'
    assert got[0]['running'] is True and got[0]['iterations'] == 0


@pytest.mark.parametrize('text', [
    '{"loops": null}',
    '{"loops": {}}',
    '{"loops": "oops"}',
    '{}',
    '[]',
    'null',
    '"text"',
])
def test_a_registry_of_the_wrong_top_level_shape_reads_empty_and_still_records(
        tmp_path, clock, no_pids, text):
    """loops.py:86-89: a non-list loops field reads as []. A top-level value
    that is not a dict is quarantined by jsonstore.load (expect=dict, see its
    load()), so the next record() starts from an empty registry."""
    with open(loops.registry_path(str(tmp_path)), 'w', encoding='utf-8') as f:
        f.write(text)
    assert loops.listing(str(tmp_path), with_activity=False) == []
    row = loops.record(str(tmp_path), 'enc', str(tmp_path), '', 'x', 0)
    assert [r['id'] for r in loops._load(str(tmp_path))] == [row['id']]


def test_a_quarantined_registry_keeps_its_bytes_for_the_user(tmp_path, clock):
    """loops.py:86 hands a non-dict top level to jsonstore.load, which moves the
    file aside as *.corrupt-* rather than overwriting it (jsonstore.py:_quarantine).
    The bytes the user had must survive that move."""
    with open(loops.registry_path(str(tmp_path)), 'w', encoding='utf-8') as f:
        f.write('["keep me"]')
    loops.record(str(tmp_path), 'enc', str(tmp_path), '', 'x', 0)
    moved = [p for p in os.listdir(tmp_path) if p.startswith('archeus-loops.json.corrupt-')]
    assert len(moved) == 1
    with open(os.path.join(str(tmp_path), moved[0]), encoding='utf-8') as f:
        assert f.read() == '["keep me"]'


def test_a_registry_saved_with_a_bom_and_crlf_still_lists(tmp_path, clock):
    """loops.py:86 reads through jsonstore.load, which opens with utf-8-sig
    (jsonstore.py:40), so a BOM and CRLF line endings are both tolerated."""
    _write_registry(tmp_path, {'loops': [{'id': 'abc', 'kind': 'session',
                                          'started': BASE, 'pid': 0}]},
                    bom=True, crlf=True)
    got = loops.listing(str(tmp_path), with_activity=False)
    assert [r['id'] for r in got] == ['abc']


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/loops.py:183 listing() calls '
                          'dict(row) with no type check on the rows _load returns '
                          '(loops.py:182), so one non-object entry takes the whole board down')
def test_a_non_object_entry_does_not_take_the_whole_board_down(tmp_path, clock, no_pids):
    """loops.py:182-183: `dict(row)` on a non-mapping raises TypeError. Premise:
    the registry is read tolerantly per row (loops.py:206 and _newest_transcript
    already do this for other damage), so one bad entry should not hide every
    other loop."""
    _write_registry(tmp_path, {'loops': [5, {'id': 'abc', 'kind': 'session', 'started': BASE}]})
    got = loops.listing(str(tmp_path), with_activity=False)
    assert [r['id'] for r in got] == ['abc']


def test_the_object_rows_alone_list_so_the_failure_above_is_the_row(tmp_path, clock, no_pids):
    """Control for the xfail above: the same valid row without the integer
    entry lists, so that probe fails on the integer and nowhere else."""
    _write_registry(tmp_path, {'loops': [{'id': 'abc', 'kind': 'session', 'started': BASE}]})
    got = loops.listing(str(tmp_path), with_activity=False)
    assert [r['id'] for r in got] == ['abc']


@pytest.mark.xfail(strict=True, raises=KeyError,
                   reason='defect: claude_sessions/loops.py:145 _newest_transcript reads '
                          'row["started"] inside a try that only catches OSError, so a row '
                          'without started raises KeyError out of listing() (loops.py:194 '
                          'already tolerates that gap with .get)')
def test_a_row_without_started_does_not_crash_the_board(tmp_path, clock, monkeypatch):
    """loops.py:127-149 + loops.py:198. A running session row missing `started`
    but with a project folder that holds a transcript must list, not raise."""
    folder = tmp_path / 'projects' / 'enc'
    folder.mkdir(parents=True)
    (folder / 'sess.jsonl').write_text('{}\n', encoding='utf-8')
    monkeypatch.setattr(store, 'project_folder', lambda cfgdir, enc: str(folder))
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: True)
    _write_registry(tmp_path, {'loops': [{'id': 'abc', 'kind': 'session', 'encoded': 'enc',
                                          'pid': 7, 'cfgdir': str(tmp_path)}]})
    got = loops.listing(str(tmp_path))
    assert got[0]['id'] == 'abc'


def test_the_same_row_with_started_finds_its_transcript(tmp_path, clock, monkeypatch):
    """Control for the xfail above: with started present the transcript is
    found, so the project-folder fixture is sound and the crash is the missing key."""
    folder = tmp_path / 'projects' / 'enc'
    folder.mkdir(parents=True)
    jsonl = folder / 'sess.jsonl'
    jsonl.write_text('{}\n', encoding='utf-8')
    os.utime(jsonl, (BASE + 5, BASE + 5))
    monkeypatch.setattr(store, 'project_folder', lambda cfgdir, enc: str(folder))
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: True)
    _write_registry(tmp_path, {'loops': [{'id': 'abc', 'kind': 'session', 'encoded': 'enc',
                                          'pid': 7, 'started': BASE,
                                          'cfgdir': str(tmp_path)}]})
    clock[0] = BASE + 10
    got = loops.listing(str(tmp_path))
    assert got[0]['transcript'] == 'sess'


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/loops.py:185 expired is computed as '
                          'time.time() >= r["expires"] with no type check, so a hand-edited '
                          'string expires raises TypeError and hides every loop')
def test_a_non_numeric_expiry_does_not_crash_the_board(tmp_path, clock, no_pids, no_scheduler):
    """loops.py:185 and loops.py:189. Premise: a string where a number belongs is
    data damage the board should show, not a crash."""
    _write_registry(tmp_path, {'loops': [{'id': 'abc', 'kind': 'schedule',
                                          'started': BASE, 'expires': 'soon'}]})
    got = loops.listing(str(tmp_path), with_activity=False)
    assert got[0]['id'] == 'abc'


# ── schedule arithmetic at the boundaries ────────────────────

@pytest.mark.parametrize('interval, minutes', [
    ('soon', 60), (None, 60), (True, 60), (False, 60), (15.0, 60),
    (float('nan'), 60), (-15, 60), ('-15m', 60), ('', 60),
    ('15 m', 15), (' 2 h ', 120), ('90s', 1), ('3600s', 60),
    ('99999999999999999999m', 7 * 1440), (10 ** 30, 7 * 1440),
])
def test_a_stored_interval_of_any_shape_becomes_a_schedule_in_range(interval, minutes):
    """loops.py:284-292. Whatever the registry or a request body holds, the
    schedule is a whole number of minutes between 1 and 7 days. Anything that
    does not match the grammar is an hour, the documented safe direction
    (loops.py:285-286). A bool, a float or NaN is not a parse, so it errs upward too."""
    got = loops._interval_minutes(interval)
    assert got == minutes
    assert isinstance(got, int) and 1 <= got <= 7 * 1440


def test_an_expiry_exactly_now_expires_and_one_second_earlier_still_runs(
        tmp_path, clock, monkeypatch):
    """loops.py:404 `time.time() >= row['expires']` is inclusive, so the
    instant itself is expired and one second before it is not (run_once
    proceeds, loops.py:411-412)."""
    cfg = str(tmp_path)
    row = loops.record(cfg, 'enc', cfg, '1h', 'x', 0, kind='schedule', ttl=100)
    unsched, ran = [], []
    monkeypatch.setattr(loops, 'unschedule', lambda i: unsched.append(i) or (True, 'x'))
    monkeypatch.setattr(loops, '_run_claude', lambda r: ran.append(r['id']) or ('', '', 0))

    clock[0] = row['expires'] - 1
    assert loops.run_once(row['id'], cfg) == 0
    assert ran == [row['id']] and unsched == []

    clock[0] = row['expires']
    assert loops.run_once(row['id'], cfg) == 0
    assert ran == [row['id']] and unsched == [row['id']]
    stored = loops._load(cfg)[0]
    assert stored['last_error'] == 'expired' and stored['stopped'] > 0


def test_a_clock_stepped_back_keeps_the_expiry_in_the_future(tmp_path, clock, no_scheduler):
    """loops.py:185 and loops.py:189. Stepping the clock back before the start
    must not expire the loop early, and expires_in is clamped at zero."""
    cfg = str(tmp_path)
    loops.record(cfg, 'enc', cfg, '1h', 'x', 0, kind='schedule', ttl=100)
    clock[0] = BASE - 1000
    got = loops.listing(cfg, with_activity=False)[0]
    assert got['expired'] is False
    assert got['expires_in'] == 1100


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/loops.py:194 age = int(time.time() - started) '
                          'is not clamped, so a clock stepped back shows a negative age '
                          '(cosmetic; loops.py:201 last_activity has the same gap)')
def test_a_clock_stepped_back_does_not_show_a_negative_age(tmp_path, clock, monkeypatch):
    """loops.py:194. Premise: an age is a duration and should not go below zero."""
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: False)
    cfg = str(tmp_path)
    loops.record(cfg, 'enc', cfg, '', 'x', 4242)
    clock[0] = BASE - 60
    got = loops.listing(cfg, with_activity=False)[0]
    assert got['age'] >= 0


def test_a_far_future_expiry_lists_as_a_whole_number_of_seconds(tmp_path, clock, no_scheduler):
    """loops.py:117 and loops.py:189. A very large ttl stays a float expiry, and
    expires_in is an int, so the board can render it without overflow surprises."""
    cfg = str(tmp_path)
    loops.record(cfg, 'enc', cfg, '1h', 'x', 0, kind='schedule', ttl=10 ** 12)
    clock[0] = BASE + 10 ** 9
    got = loops.listing(cfg, with_activity=False)[0]
    assert got['expired'] is False
    assert isinstance(got['expires_in'], int) and got['expires_in'] > 0


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/loops.py:265-267 renew() accepts a negative ttl '
                          'and writes an expiry in the past (the message reads "Renewed for -1 days")')
def test_a_negative_renewal_is_refused(tmp_path, clock, no_scheduler):
    """loops.py:259-268. Premise: a renewal extends the loop. A negative ttl
    must not move the expiry behind now, where the next run would unschedule it."""
    cfg = str(tmp_path)
    row = loops.record(cfg, 'enc', cfg, '1h', 'x', 0, kind='schedule')
    ok, _msg = loops.renew(row['id'], cfg, ttl=-86400)
    assert ok is False
    assert loops._load(cfg)[0]['expires'] > clock[0]


def test_a_huge_renewal_keeps_the_day_count_honest(tmp_path, clock):
    """loops.py:267. The day count in the message is integer days of the ttl given."""
    cfg = str(tmp_path)
    row = loops.record(cfg, 'enc', cfg, '1h', 'x', 0, kind='schedule')
    ok, msg = loops.renew(row['id'], cfg, ttl=10 ** 12)
    assert ok is True
    assert msg == 'Renewed for %d days' % (10 ** 12 // 86400)
    assert loops._load(cfg)[0]['expires'] == clock[0] + 10 ** 12


# ── names, prompts and control characters ───────────────────

def test_a_default_name_is_the_folder_name_even_with_a_trailing_separator(tmp_path, clock):
    """loops.py:113 strips trailing separators before taking the basename, so
    a project path with a trailing separator is still named after its folder."""
    proj = os.path.join(str(tmp_path), 'proj') + os.sep
    row = loops.record(proj, 'enc', str(tmp_path), '', 'x', 0)
    assert row['name'] == 'proj'


def test_a_prompt_with_a_newline_is_kept_as_one_command_line_argument(clock):
    """loops.py:104-105 joins the parts with spaces and strips only the outside
    whitespace. The interior newline survives, and the command stays one string."""
    text = loops.loop_prompt(' 15m ', '  check\nCI  ')
    assert text == '/loop 15m check\nCI'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/loops.py:536 the loop text is written into the '
                          'ARCHEUS:LOOP header raw (loops.py:527 flattens only the outcome lines), '
                          'so a newline in a prompt opens a heading in CLAUDE.md')
def test_a_newline_in_a_prompt_cannot_open_a_heading_in_claude_md(tmp_path):
    """loops.py:527 flattens outcome text with ' '.join(split()). loops.py:536
    puts row['text'] raw inside a code span in the block header. Premise: the
    block is one structured section, so a prompt must not be able to add a line
    to it that starts a heading (CLAUDE.md is read on every turn)."""
    row = {'path': str(tmp_path), 'text': '/loop 15m check\n## Injected',
           'journal': [{'at': BASE, 'ok': True, 'text': 'ran'}]}
    assert loops.write_journal_block(row) is True
    md = (tmp_path / 'CLAUDE.md').read_text(encoding='utf-8')
    assert not any(line.startswith('## Injected') for line in md.splitlines())


def test_a_newline_or_tab_in_an_outcome_is_flattened_to_one_line(tmp_path):
    """loops.py:527. Outcome text with CR, LF and tab collapses to one bullet line."""
    row = {'path': str(tmp_path), 'text': '/loop 15m x',
           'journal': [{'at': BASE, 'ok': True, 'text': 'a\r\n## b\tc'}]}
    loops.write_journal_block(row)
    md = (tmp_path / 'CLAUDE.md').read_text(encoding='utf-8')
    bullets = [line for line in md.splitlines() if 'a ## b c' in line]
    assert len(bullets) == 1 and bullets[0].startswith('- ')


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/loops.py:527 flattens only whitespace, so an '
                          'escape character from a run outcome is written into CLAUDE.md, which '
                          'Claude reads on every turn')
def test_an_escape_character_in_an_outcome_does_not_reach_claude_md(tmp_path):
    """loops.py:527. Premise: outcome text is data in a markdown file. Terminal
    escape sequences have no business there. Only whitespace is flattened today."""
    row = {'path': str(tmp_path), 'text': '/loop 15m x',
           'journal': [{'at': BASE, 'ok': True, 'text': 'ok\x1b[2J\x1b[31m red'}]}
    loops.write_journal_block(row)
    md = (tmp_path / 'CLAUDE.md').read_text(encoding='utf-8')
    assert '\x1b' not in md


def test_a_prompt_file_longer_than_the_cap_is_cut_to_25000(tmp_path):
    """loops.py:483. Claude Code truncates loop.md at 25 KB, so the prompt is cut to that."""
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    (proj / '.claude' / 'loop.md').write_text('x' * 30000, encoding='utf-8')
    row = {'path': str(proj), 'cfgdir': str(tmp_path / 'acct')}
    assert len(loops._default_prompt(row)) == 25000


def test_a_loop_md_without_a_bom_is_the_prompt_verbatim(tmp_path):
    """Control for the BOM probe below: the same file without the BOM is
    returned as written, so the fixture reads the right file."""
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    (proj / '.claude' / 'loop.md').write_bytes(b'Check the release PR.\n')
    row = {'path': str(proj), 'cfgdir': str(tmp_path / 'acct')}
    assert loops._default_prompt(row) == 'Check the release PR.'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/loops.py:479 reads loop.md as plain utf-8, so a '
                          'byte order mark stays in the prompt; jsonstore.py:40 opens the same class '
                          'of file as utf-8-sig')
def test_a_loop_md_saved_with_a_bom_gives_a_clean_prompt(tmp_path):
    """loops.py:476-485. Premise: a loop.md saved by an editor that writes a BOM
    should give the same prompt as one without it. The BOM is not whitespace to
    str.strip(), so it reaches the claude -p stdin today."""
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    (proj / '.claude' / 'loop.md').write_bytes(b'\xef\xbb\xbfCheck the release PR.\n')
    row = {'path': str(proj), 'cfgdir': str(tmp_path / 'acct')}
    assert loops._default_prompt(row) == 'Check the release PR.'


# ── the registry kept, the registry read, the registry not overwritten ───────

def test_the_unreadable_fault_is_really_injected(tmp_path, clock, unreadable_registry):
    """Fixture self-check (passes on purpose): the registry read fails with an
    OS error and jsonstore records the path as unreadable, so the xfails below
    test loops.py and not a broken fake."""
    with open(unreadable_registry, 'w', encoding='utf-8') as f:
        f.write('{"loops": [{"id": "keep-me"}]}')
    assert loops._load(str(tmp_path)) == []
    assert unreadable_registry in jsonstore.unreadable


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/loops.py:86-93 _load turns an unreadable registry '
                          'into [] and _save rewrites the file; config.py:843 save_settings refuses a '
                          'path that jsonstore.unreadable holds, loops does not')
def test_an_unreadable_registry_is_not_overwritten_by_the_next_loop(
        tmp_path, clock, unreadable_registry):
    """loops.py:93 writes {'loops': [row]} over the file that was only locked.
    Premise: a store that could not be read must not be replaced, the same rule
    save_settings applies (config.py:843)."""
    with open(unreadable_registry, 'w', encoding='utf-8') as f:
        f.write('{"loops": [{"id": "keep-me"}]}')
    before = _read_bytes(unreadable_registry)
    loops.record(str(tmp_path), 'enc', str(tmp_path), '', 'x', 0)
    assert _read_bytes(unreadable_registry) == before


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/loops.py:396-400 run_once treats an unreadable '
                          'registry as "no row" and unschedules a live loop whose row is still on disk')
def test_an_unreadable_registry_does_not_unschedule_a_live_loop(
        tmp_path, clock, unreadable_registry, monkeypatch):
    """loops.py:397-400. A read failure is not evidence that the row is gone.
    Premise: the scheduler entry for a loop is removed only when the store
    actually says the loop no longer exists."""
    with open(unreadable_registry, 'w', encoding='utf-8') as f:
        f.write('{"loops": [{"id": "live", "kind": "schedule", "started": %d, "expires": %d}]}'
                % (BASE, BASE + 999))
    unsched = []
    monkeypatch.setattr(loops, 'unschedule', lambda i: unsched.append(i) or (True, 'x'))
    loops.run_once('live', str(tmp_path))
    assert unsched == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/loops.py:93 _save keeps rows[-MAX_KEPT:] by '
                          'position, so a running loop is dropped once 40 newer rows exist; the '
                          'docstring at loops.py:58 says finished loops are the ones kept or dropped')
def test_a_running_loop_is_not_evicted_by_newer_finished_ones(tmp_path, clock, monkeypatch):
    """loops.py:58 and loops.py:93. Premise: a loop whose process is alive keeps
    its registry row (its stop handle); only finished loops age out."""
    cfg = str(tmp_path)
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: pid == 4242)
    first = loops.record(cfg, 'enc', cfg, '', 'x', 4242)
    for _ in range(loops.MAX_KEPT):
        loops.record(cfg, 'enc', cfg, '', 'x', 1)
    ids = [r['id'] for r in loops.listing(cfg, with_activity=False)]
    assert first['id'] in ids


# ── stop, forget, renew: repeats and unknown ids ────────────

def test_stopping_a_session_twice_is_quiet_the_second_time(tmp_path, clock, monkeypatch):
    """loops.py:228-248. The first stop ends the process; the second finds it
    gone and says so, and kill_tree is called only once."""
    alive = [True]
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: alive[0] if pid == 4242 else False)
    killed = []
    monkeypatch.setattr(proc, 'kill_tree', lambda p: killed.append(p.pid))
    cfg = str(tmp_path)
    row = loops.record(cfg, 'enc', cfg, '', 'x', 4242)
    assert loops.stop(row['id'], cfg) == (True, 'Session ended')
    alive[0] = False
    assert loops.stop(row['id'], cfg) == (True, 'That session had already ended')
    assert killed == [4242]


def test_stopping_a_scheduled_loop_twice_leaves_the_crontab_as_the_first_stop_left_it(
        tmp_path, clock, monkeypatch):
    """loops.py:223-227 with loops.py:374-384. A second stop rewrites the crontab
    with the same content, and the foreign line survives both times."""
    state = {'text': 'MAILTO=me\n'}

    def run(args, **kw):
        if args == ['crontab', '-l']:
            return _Ok(stdout=state['text'], returncode=0)
        if args == ['crontab', '-']:
            state['text'] = kw['stdin']
            return _Ok(returncode=0)
        raise AssertionError(args)

    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'run', run)
    cfg = str(tmp_path)
    row = loops.record(cfg, 'enc', cfg, '15m', 'x', 0, kind='schedule')
    assert loops.schedule(row['id'], '15m', cfg)[0] is True
    assert loops.stop(row['id'], cfg) == (True, 'Removed from cron')
    once = state['text']
    assert loops.stop(row['id'], cfg) == (True, 'Removed from cron')
    assert state['text'] == once == 'MAILTO=me\n'
    assert loops._load(cfg)[0]['stopped'] > 0


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/loops.py:225-227 stop() stamps stopped even when '
                          'unschedule() failed, so the board shows the loop off while its scheduler '
                          'entry still exists')
def test_a_failed_unschedule_leaves_the_loop_marked_running(tmp_path, clock, monkeypatch):
    """loops.py:223-227. Premise: a stop that reports failure did not stop the
    loop, so the row must not say it did."""
    cfg = str(tmp_path)
    row = loops.record(cfg, 'enc', cfg, '15m', 'x', 0, kind='schedule')
    monkeypatch.setattr(loops, 'unschedule', lambda i: (False, 'schtasks not available'))
    ok, _msg = loops.stop(row['id'], cfg)
    assert ok is False
    assert loops._load(cfg)[0]['stopped'] == 0


def test_forgetting_twice_or_an_unknown_id_is_harmless(tmp_path, clock):
    """loops.py:252-256. forget() returns True whether or not the id exists, and
    never raises on a repeat."""
    cfg = str(tmp_path)
    row = loops.record(cfg, 'enc', cfg, '', 'x', 0)
    assert loops.forget(row['id'], cfg) is True
    assert loops.forget(row['id'], cfg) is True
    assert loops.forget('nope', cfg) is True
    assert loops.listing(cfg, with_activity=False) == []


def test_an_unknown_id_is_refused_by_stop_and_renew_and_changes_nothing(tmp_path, clock):
    """loops.py:249 and loops.py:268. Unknown ids get 'No such loop' and the
    registry bytes are left exactly as they were."""
    cfg = str(tmp_path)
    loops.record(cfg, 'enc', cfg, '', 'x', 0)
    before = _read_bytes(loops.registry_path(cfg))
    assert loops.stop('nope', cfg) == (False, 'No such loop')
    assert loops.renew('nope', cfg) == (False, 'No such loop')
    assert _read_bytes(loops.registry_path(cfg)) == before


# ── ids: separators and traversal ───────────────────────────

@pytest.mark.parametrize('bad', ['../../evil', '..\\..\\evil', 'a/b', 'x\ny', ''])
def test_an_id_with_separators_names_no_file_outside_the_registry(tmp_path, clock, bad):
    """loops.py:83 and loops.py:252-268. Ids are matched against registry rows,
    never joined into a path, so a hostile id writes nothing but the registry,
    and only inside cfgdir."""
    cfg = str(tmp_path)
    assert loops.stop(bad, cfg) == (False, 'No such loop')
    assert loops.forget(bad, cfg) is True
    assert loops.renew(bad, cfg) == (False, 'No such loop')
    created = sorted(p.name for p in tmp_path.rglob('*') if p.is_file())
    assert created in ([], ['archeus-loops.json'])
    assert not (tmp_path.parent / 'evil').exists()


def test_a_hostile_id_reaches_schtasks_as_one_argument(monkeypatch):
    """loops.py:280-281 and loops.py:339-340. The scheduler call is an argv
    list, so a name with spaces and semicolons is one /tn value, not a command."""
    calls = []
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.setattr(proc, 'run', lambda args, **kw: calls.append(args) or _Ok(returncode=0))
    assert loops.unschedule('../x; del') == (True, 'Removed from Task Scheduler')
    assert calls == [['schtasks', '/delete', '/tn', 'archeus-loop-../x; del', '/f']]
