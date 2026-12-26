"""T-2296 to T-2304 audit rows (triage r55, branch pv20-fyq364). One section per row.

Every probe is faked: no process is killed, no task is scheduled, no crontab is touched.
"""

import json
import pytest
import os
import re
import sys
import threading
from types import SimpleNamespace

import pytest

from claude_sessions import loops, proc


def _res(rc=0, out='', err=''):
    return SimpleNamespace(returncode=rc, stdout=out, stderr=err)


# ── 2296-F2 stop() waits for a dying pid ─────────────────────

def test_2296_f2_stop_waits_for_a_slow_dying_pid(tmp_path, monkeypatch):
    loops._save([{'id': 'L1', 'kind': 'session', 'pid': 4242}], str(tmp_path))
    probes = [True] * 6 + [False]
    monkeypatch.setattr(loops.proc, 'pid_alive', lambda pid: probes.pop(0) if probes else False)
    monkeypatch.setattr(loops.proc, 'kill_tree', lambda p: None)
    monkeypatch.setattr(loops, 'time', SimpleNamespace(time=lambda: 1.0, sleep=lambda s: None))
    ok, msg = loops.stop('L1', str(tmp_path))
    assert ok is True, msg
    assert loops._load(str(tmp_path))[0].get('stopped')


def test_2296_f2_stop_does_not_stamp_when_pid_never_proven_gone(tmp_path, monkeypatch):
    loops._save([{'id': 'L1', 'kind': 'session', 'pid': 4242}], str(tmp_path))
    monkeypatch.setattr(loops.proc, 'pid_alive', lambda pid: None)
    monkeypatch.setattr(loops.proc, 'kill_tree', lambda p: None)
    monkeypatch.setattr(loops, 'time', SimpleNamespace(time=lambda: 1.0, sleep=lambda s: None))
    ok, _ = loops.stop('L1', str(tmp_path))
    assert ok is False
    assert not loops._load(str(tmp_path))[0].get('stopped')


# ── 2296-F3 unschedule fails closed when the query fails ─────

def _windows(monkeypatch, handler):
    monkeypatch.setattr(loops.proc, 'WINDOWS', True)
    monkeypatch.setattr(loops.proc, 'run', lambda args, **kw: handler(list(args)))


def test_2296_f3_failed_delete_with_failed_query_is_not_reported_gone(monkeypatch):
    def handler(args):
        if args[1] == '/delete':
            return _res(1, '', 'ERROR: access denied')
        return _res(1, '', '')           # query fails for a reason other than "not found"
    _windows(monkeypatch, handler)
    ok, _ = loops.unschedule('L1')
    assert ok is False


def test_2296_f3_failed_delete_with_task_proven_absent_is_gone(monkeypatch):
    def handler(args):
        if args[1] == '/delete':
            return _res(1, '', 'ERROR: x')
        return _res(1, '', 'ERROR: The system cannot find the file specified.')
    _windows(monkeypatch, handler)
    ok, _ = loops.unschedule('L1')
    assert ok is True


# ── POSIX cron: F4 remove is confirmed, F5 read failure is split from absence ──

class _Cron:
    def __init__(self, text=''):
        self.text = text
        self.writes = 0
        self.keep = False
        self.reread_fail = False

    def run(self, args, **kw):
        if args[:2] == ['crontab', '-l']:
            if self.reread_fail and self.writes:
                return _res(1, '', 'boom')
            if not self.text:
                return _res(1, '', 'no crontab for user')
            return _res(0, self.text, '')
        if args[:2] == ['crontab', '-']:
            self.writes += 1
            if not self.keep:
                self.text = kw.get('stdin') or ''
            return _res(0)
        raise AssertionError(args)


def _posix(monkeypatch, cron):
    monkeypatch.setattr(loops.proc, 'WINDOWS', False)
    monkeypatch.setattr(loops.proc, 'run', cron.run)


def test_2296_f4_remove_fails_when_crontab_keeps_the_line(monkeypatch):
    line = '*/5 * * * * x # %s' % loops.task_name('L1')
    cron = _Cron(line + '\n')
    cron.keep = True
    _posix(monkeypatch, cron)
    ok, _ = loops.unschedule('L1')
    assert ok is False


def test_2296_f4_remove_succeeds_when_line_is_gone(monkeypatch):
    line = '*/5 * * * * x # %s' % loops.task_name('L1')
    cron = _Cron(line + '\n')
    _posix(monkeypatch, cron)
    ok, _ = loops.unschedule('L1')
    assert ok is True
    assert loops.task_name('L1') not in cron.text


def test_2296_f5_unreadable_crontab_after_add_is_not_reported_as_lost(monkeypatch):
    cron = _Cron('')
    cron.reread_fail = True
    _posix(monkeypatch, cron)
    ok, msg = loops._cron_write('L1', 5, ['archeus'])
    assert ok is True, msg
    assert 'could not be re-read' in msg


def test_2296_f5_clean_reread_without_line_after_add_is_a_refusal(monkeypatch):
    cron = _Cron('')
    cron.keep = True
    _posix(monkeypatch, cron)
    ok, _ = loops._cron_write('L1', 5, ['archeus'])
    assert ok is False


# ── 2297-F1 quota reset removes the latch under the lock ─────


def test_2297_f1_reset_clears_the_latch_only_while_holding_the_lock(tmp_path, monkeypatch):
    from claude_sessions import quota
    latch = tmp_path / 'archeus-limits.json'
    latch.write_text('{"k": {"until": 4102444800, "window": true}}', encoding='utf-8')
    monkeypatch.setattr(quota, 'latch_file', lambda: str(latch))
    held = threading.Event()
    release = threading.Event()

    def writer():
        with quota._latch_lock():
            held.set()
            release.wait(5)

    t = threading.Thread(target=writer)
    t.start()
    assert held.wait(5)
    rt = threading.Thread(target=quota.reset)
    rt.start()
    rt.join(0.3)
    still_there = latch.exists()
    release.set()
    t.join(5)
    rt.join(5)
    assert still_there, 'reset removed the latch file while another holder had the lock'
    assert not latch.exists()


# ── 2298-F6 / F7 recall fold: a failed read keeps appended hits, orphans are folded ──

def test_2298_f6_failed_fold_read_keeps_hits_appended_meanwhile(tmp_path, monkeypatch):
    from claude_sessions import recall
    side = tmp_path / 'hits.log'
    side.write_text('A\n', encoding='utf-8')
    monkeypatch.setattr(recall, 'hits_log_path', lambda pp, pf: str(side))
    real_open = open

    def flaky_open(path, *a, **kw):
        if '.fold.' in str(path):
            with real_open(side, 'a', encoding='utf-8') as f:
                f.write('B\n')
            raise OSError('read failed')
        return real_open(path, *a, **kw)
    monkeypatch.setattr(recall, 'open', flaky_open, raising=False)
    recall.fold_hits('p', 'f', {'entities': []})
    assert 'B' in side.read_text(encoding='utf-8')


def test_2298_f7_orphaned_fold_file_is_folded_in_and_removed(tmp_path, monkeypatch):
    from claude_sessions import recall
    side = tmp_path / 'hits.log'
    monkeypatch.setattr(recall, 'hits_log_path', lambda pp, pf: str(side))
    orphan = tmp_path / 'hits.log.fold.deadbeef'
    orphan.write_text('lesson-x\n', encoding='utf-8')
    os.utime(orphan, (1_000_000, 1_000_000))
    mem = {'entities': [{'name': 'lesson-x', 'type': 'lesson', 'hits': 0}], 'session_counter': 4}
    assert recall.fold_hits('p', 'f', mem) is True
    assert mem['entities'][0]['hits'] == 1
    assert mem['entities'][0]['last_used'] == 4
    assert not orphan.exists()


# ── 2298-F8 status hook: SessionEnd sweeps a killed hook's tmp file ──

def test_2298_f8_session_end_removes_a_killed_hooks_tmp_file(tmp_path, monkeypatch):
    from claude_sessions import status_hook
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path))
    d = tmp_path / status_hook.DIRNAME
    d.mkdir()
    (d / 'sess1.4242.tmp').write_text('{"state": "working"', encoding='utf-8')
    status_hook.handle({'hook_event_name': 'SessionEnd', 'session_id': 'sess1'})
    assert not (d / 'sess1.4242.tmp').exists()


def test_2298_f8_read_all_reaps_a_stale_tmp_file(tmp_path):
    from claude_sessions import status_hook
    d = tmp_path / status_hook.DIRNAME
    d.mkdir()
    old = d / 'sess2.99.tmp'
    old.write_text('x', encoding='utf-8')
    os.utime(old, (1_000_000, 1_000_000))
    status_hook.read_all(str(tmp_path))
    assert not old.exists()


# ── 2298-F9 events: a lock timeout is not silent ──

def test_2298_f9_lock_timeout_is_named_on_stderr(tmp_path, monkeypatch, capsys):
    from contextlib import contextmanager
    from claude_sessions import events
    monkeypatch.setattr(events, 'path', lambda: str(tmp_path / 'events.jsonl'))
    # module memos: an earlier test in the same process (under load, a busy lock) would
    # otherwise silence the stderr line for 60 s, or dedupe this message before the lock
    monkeypatch.setattr(events, '_busy_warned_at', float('-inf'))
    monkeypatch.setattr(events, '_recent', {})

    @contextmanager
    def busy(p):
        yield False
    monkeypatch.setattr(events, '_exclusive', busy)
    assert events.record('scan', 'a real event message') is False
    assert 'dropped one event from scan' in capsys.readouterr().err


# ── 2296-F10 provision agent copy: a failure past OSError leaves no temp file ──

def test_2296_f10_agent_copy_failure_leaves_no_temp_file(tmp_path, monkeypatch):
    import shutil
    from claude_sessions import hooks, provision
    src = tmp_path / 'src' / 'reviewer.md'
    src.parent.mkdir()
    src.write_text('agent body', encoding='utf-8')
    cfg = tmp_path / 'cfg'
    agents_dir = cfg / 'agents'
    monkeypatch.setattr(hooks, 'account_dirs', lambda: [('acc', str(cfg))])
    monkeypatch.setattr(provision, '_state', lambda name, dd: {
        'marketplaces': {}, 'hooks': {}, 'skills': {}, 'agents': {'reviewer.md': str(src)}})

    def boom(*a, **kw):
        raise ValueError('not an OSError')
    monkeypatch.setattr(shutil, 'copyfileobj', boom)
    monkeypatch.setattr(shutil, 'copyfile', boom)
    d = {'accounts': [{'name': 'acc', 'dir': str(cfg), 'have': {'claude_md': False}, 'missing': {
        'marketplaces': [], 'plugins': [], 'hooks': False, 'statusline': False,
        'agents': ['reviewer.md'], 'skills': [], 'claude_md': False}}],
        'plugin_sources': {}}
    with pytest.raises(ValueError):
        provision.apply(d, kinds=('agents',))
    assert list(agents_dir.iterdir()) == []


# ── 2300-3 / 2300-4 / 2300-10 AI CLAUDE.md run: the timeout path ──

_MD_PAD = 'Padding fact line that keeps the compression length floor satisfied.\n' * 3
_MD_RESULT = ('# Project\n\n## Context\n' + _MD_PAD + '\n## Stack\nPython, WEDGED-RESULT-MARK.\n')


def _wedged_run(monkeypatch, tmp_path, terminate_raises=False):
    import subprocess as sp
    import types
    from claude_sessions import claude_md as cm, diffview, memory, quota, render, proc as proc_mod

    class _Stream:
        def __init__(self, lines):
            self._lines = list(lines)

        def readline(self):
            return self._lines.pop(0) if self._lines else ''

    class _Child:
        def __init__(self, argv, **kw):
            self.pid = 0
            self.stdin = types.SimpleNamespace(write=lambda s: None, close=lambda: None)
            self.stdout = _Stream([json.dumps({'type': 'result', 'result': _MD_RESULT}) + '\n'])
            self.stderr = _Stream([])
            self.returncode = None
            self.killed = False
            self.kill_calls = 0
            _children.append(self)

        def poll(self):
            return -9 if self.killed else None

        def wait(self, timeout=None):
            if not self.killed and timeout is not None:
                raise sp.TimeoutExpired('claude', timeout)
            self.returncode = -9 if self.killed else self.returncode
            return self.returncode

        def kill(self):
            self.killed = True
            self.kill_calls += 1

        def terminate(self):
            if terminate_raises:
                raise OSError('gone')
            self.kill()

    _children = []
    kill_group_calls = []

    def fake_kill_group(p, sig=15):
        kill_group_calls.append(p)
        p.kill()
    monkeypatch.setattr(proc_mod, 'kill_group', fake_kill_group)
    monkeypatch.setattr(cm, 'subprocess', types.SimpleNamespace(
        Popen=_Child, PIPE=-1, TimeoutExpired=sp.TimeoutExpired))
    monkeypatch.setattr(cm, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(quota, 'preflight', lambda argv, env: (None, None))
    monkeypatch.setattr(memory, 'extract_model', lambda: None)
    monkeypatch.setattr(cm, '_on_job_thread', lambda: True)
    monkeypatch.setattr(cm, 'text_input', lambda *a, **k: '')
    monkeypatch.setattr(diffview, 'confirm', lambda *a, **k: True)
    monkeypatch.setattr(render, 'render_frame', lambda frame: None)
    import time as real_time
    monkeypatch.setattr(cm, 'time', types.SimpleNamespace(
        time=real_time.time, monotonic=real_time.monotonic, sleep=lambda s: None))
    project = tmp_path / 'p'
    project.mkdir()
    cm.ai_scaffold_claude_md(str(project), None)
    return project / 'CLAUDE.md', _children, kill_group_calls


def test_2300_3_timeout_kill_goes_through_the_process_group(tmp_path, monkeypatch):
    _, children, groups = _wedged_run(monkeypatch, tmp_path)
    assert groups and groups[0] is children[0]


def test_2300_4_complete_result_survives_a_wedged_exit(tmp_path, monkeypatch):
    md, _, _ = _wedged_run(monkeypatch, tmp_path)
    assert 'WEDGED-RESULT-MARK' in md.read_text(encoding='utf-8')


def test_2300_10_a_failing_terminate_still_writes_the_result(tmp_path, monkeypatch):
    md, _, _ = _wedged_run(monkeypatch, tmp_path, terminate_raises=True)
    assert 'WEDGED-RESULT-MARK' in md.read_text(encoding='utf-8')


# ── 2304-F1 / F2 skills install: a dangling agent is refused, a big skill file is refused ──

def _git_bundle(monkeypatch, populate):
    import types
    from claude_sessions import proc, skillscan, skills  # noqa: F401
    gate_calls = []

    def fake_run(args, **kw):
        populate(args[-1])
        return types.SimpleNamespace(returncode=0, stdout='', stderr='')
    monkeypatch.setattr(proc, 'remote_url_ok', lambda url: True)
    monkeypatch.setattr(proc, 'run', fake_run)
    monkeypatch.setattr(skillscan, 'review_gate', lambda *a, **k: gate_calls.append(a) or False)
    return gate_calls


def test_2304_f1_dangling_agent_symlink_is_refused_not_raised(tmp_path, monkeypatch):
    from claude_sessions import skills

    def populate(dest):
        os.makedirs(os.path.join(dest, 'agents'))
        try:
            os.symlink(os.path.join(dest, 'nowhere.md'), os.path.join(dest, 'agents', 'ghost.md'))
        except OSError:
            pytest.skip('symlinks need a privilege this session lacks')
    gate_calls = _git_bundle(monkeypatch, populate)
    ok, msg = skills.install_from_git('https://example.invalid/repo.git', str(tmp_path / 'proj'),
                                      cfgdir=str(tmp_path / 'cfg'))
    assert ok is False and gate_calls == []
    assert 'ghost.md' in msg


def test_2304_f2_a_large_skill_file_is_refused_before_the_review(tmp_path, monkeypatch):
    from claude_sessions import skillscan, skills

    def populate(dest):
        d = os.path.join(dest, 'skills', 'big-skill')
        os.makedirs(d)
        with open(os.path.join(d, 'SKILL.md'), 'w', encoding='utf-8') as f:
            f.write('---\nname: big-skill\n---\n' + 'a' * (skillscan._MAX_BYTES + 1))
    gate_calls = _git_bundle(monkeypatch, populate)
    ok, msg = skills.install_from_git('https://example.invalid/repo.git', str(tmp_path / 'proj'),
                                      cfgdir=str(tmp_path / 'cfg'))
    assert ok is False and gate_calls == []
    assert 'SKILL.md' in msg


# ── 2304-F4 statusline graph cache: a hit is kept over colder entries ──

def test_2304_f4_a_hot_project_survives_64_colder_inserts(tmp_path, monkeypatch):
    from claude_sessions import memory, statusline
    loads = []
    monkeypatch.setattr(memory, 'load_memory', lambda p, *a: loads.append(p) or {'entities': []})
    statusline._graph_cache.clear()

    def project(name):
        d = tmp_path / name
        (d / memory.MEM_SUBDIR).mkdir(parents=True)
        (d / memory.MEM_SUBDIR / memory.GRAPH_NAME).write_text('{}', encoding='utf-8')
        return str(d)
    hot = project('hot')
    statusline._load(hot)
    statusline._load(hot)
    for i in range(64):
        statusline._load(project('cold%d' % i))
        statusline._load(hot)
    assert loads.count(hot) == 1


# ── 2304-F5 config temp prune: a live writer's temp is kept whatever the clock says ──

def test_2304_f5_a_live_writers_temp_is_kept_after_a_clock_jump(tmp_path, monkeypatch):
    from claude_sessions import config
    target = tmp_path / 'settings.json'
    live = tmp_path / ('settings.json.%d.1.abcdef12.tmp' % os.getpid())
    live.write_text('{}', encoding='utf-8')
    os.utime(live, (1_000_000, 1_000_000))
    monkeypatch.setattr(config, '_wall_time', lambda: 2_000_000_000.0)
    config._prune_stale_temps(str(target))
    assert live.exists()


def test_2304_f5_a_dead_writers_old_temp_is_removed(tmp_path):
    from claude_sessions import config
    target = tmp_path / 'settings.json'
    dead = tmp_path / 'settings.json.999999.1.abcdef12.tmp'
    dead.write_text('{}', encoding='utf-8')
    os.utime(dead, (1_000_000, 1_000_000))
    config._prune_stale_temps(str(target))
    assert not dead.exists()


# ── 2304-F6 lessons migration: a stored string "0.8" flips too, and a bad value keeps the marker unset ──

def test_2304_f6_stored_string_0_8_flips_and_sets_the_marker():
    from claude_sessions import config
    s, changed = config.migrate_settings({'memory_lessons_autoapprove': '0.8'})
    assert s['memory_lessons_autoapprove'] == 0
    assert s['lessons_autoapprove_migrated'] is True and changed


def test_2304_f6_unreadable_value_leaves_the_marker_unset():
    from claude_sessions import config
    s, _ = config.migrate_settings({'memory_lessons_autoapprove': ['x']})
    assert not s.get('lessons_autoapprove_migrated')


# ── 2297-F9 output styles: a style over the read cap is not saved back truncated ──

def test_2297_f9_save_refuses_a_style_file_larger_than_the_read_cap(tmp_path):
    from claude_sessions import outputstyles
    cfg = str(tmp_path / 'cfg')
    d = outputstyles._dirs(None, cfg)[0][1]
    os.makedirs(d, exist_ok=True)
    big = os.path.join(d, 'bigstyle.md')
    with open(big, 'w', encoding='utf-8') as f:
        f.write('---\nname: bigstyle\n---\n\n' + 'word ' * (300 * 1024 // 5))
    ok, msg = outputstyles.save('bigstyle', 'd', 'new body', None, cfg)
    assert ok is False and 'by hand' in msg
    assert os.path.getsize(big) > 300 * 1024


# ── 2303-F1 testfilter: a UTF-16 stream that arrives one byte at a time keeps its failures ──

def test_2303_f1_utf16_stdin_read_one_byte_at_a_time_keeps_the_failure(monkeypatch, capsys):
    import io
    import types
    from claude_sessions import testfilter_filter

    class _OneByte(io.RawIOBase):
        def __init__(self, data):
            self._data = data

        def readable(self):
            return True

        def readinto(self, b):
            if not self._data:
                return 0
            b[0] = self._data[0]
            self._data = self._data[1:]
            return 1
    report = ('ok line PASSED\n' * 3 + 'FAILED test_slow - AssertionError: boom\n'
              + 'final summary 1 failed\n')
    raw = b'\xff\xfe' + report.encode('utf-16-le')
    monkeypatch.setattr(testfilter_filter.sys, 'stdin',
                        types.SimpleNamespace(buffer=io.BufferedReader(_OneByte(raw))))
    testfilter_filter.main()
    assert 'FAILED test_slow' in capsys.readouterr().out


# ── 2300-2 diffview: a busy snapshot index lock does not fall through to the second dir ──

def test_2300_2_busy_index_lock_writes_nothing_to_the_fallback_dir(tmp_path, monkeypatch):
    from claude_sessions import diffview, events, term
    first, second = tmp_path / 'first', tmp_path / 'second'
    monkeypatch.setattr(diffview, '_candidate_dirs', lambda pp, pf: [str(first), str(second)])
    monkeypatch.setattr(term, 'lock_file', lambda f: False)
    monkeypatch.setattr(events, 'record', lambda *a, **k: False)
    assert diffview.record('', '', 'k', 'old text\n', 'new text\n') is False
    assert not second.exists() or list(second.iterdir()) == []
