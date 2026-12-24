"""Loops: start one, watch it, end it — in a session, or with nothing open.

TWO KINDS, BECAUSE CLAUDE CODE ONLY OFFERS ONE
----------------------------------------------
`/loop` is a bundled Claude Code skill and its tasks are **session-scoped**:
they live in one conversation, fire only while that session is open and idle,
die with it, and expire after seven days. That is the whole contract — there is
no daemon to talk to and no documented state file to poll.

  **kind='session'** — what `/loop` really is. archeus starts it by launching a
  session whose first typed message is `/loop …` (`claude "<prompt>"` submits it
  and stays interactive), watches it through that session's own transcript (each
  iteration is a turn), and "stops" it by ending the session, because from
  outside the session that is the only lever there is.

  **kind='schedule'** — the answer to "I do not want to keep a session open".
  archeus registers an entry in the OS scheduler (Task Scheduler on Windows,
  cron elsewhere) that runs `claude -p` headless on the interval, in the project,
  under the account you picked. It keeps running with archeus closed and no
  session anywhere. This is archeus doing locally what Claude Code's own
  comparison table calls a Desktop scheduled task.

WHY A SCHEDULED RUN IS FRESH, AND HOW IT STILL REMEMBERS
--------------------------------------------------------
Every scheduled run is a NEW session. Resuming one forever would grow its
context (and its cost) without bound. What makes it a loop rather than a
repeated one-shot is `ARCHEUS:LOOP`: a sentinel block in the project's
CLAUDE.md holding the last few outcomes, **rewritten** on every run so it can
never grow. CLAUDE.md is read on every turn, so the next run starts knowing what
the previous ones did.

THE GUARDRAILS ARE IN THE RUNNER, NOT THE UI
--------------------------------------------
A forgotten scheduled task spends money forever. So the expiry is enforced by
the thing the scheduler executes — it unschedules itself — and the per-run
budget cap rides on every invocation.

`loop.md` is a different thing that shares the name: the default prompt a bare
`/loop` uses, at `<project>/.claude/loop.md` (wins) or `<account>/loop.md`.
"""

import json
import math
import os
import re
import shlex
import subprocess
import sys
import threading
import time
import uuid

from . import config as _c
from . import jsonstore
from . import proc
from . import render
from . import store
from archeus.core.redact import redact

__all__ = ['registry_path', 'record', 'listing', 'stop', 'loop_prompt',
           'schedule', 'unschedule', 'run_once', 'renew', 'task_name',
           'MAX_KEPT', 'MAX_JOURNAL', 'DEFAULT_TTL', 'PERMS']

#: finished loops are kept so the board can show what ran, but not forever
MAX_KEPT = 40

#: outcomes kept per loop for the board. The CLAUDE.md block shows fewer still —
#: see JOURNAL_IN_MD — because that one is paid for on every turn of every
#: session in the project, not just when the board is open.
MAX_JOURNAL = 20
JOURNAL_IN_MD = 5

#: Claude Code expires its own scheduled tasks after seven days. A background
#: loop is the same hazard with a longer reach (it survives reboots), so it
#: inherits the same bound — renewable, never silent.
DEFAULT_TTL = 7 * 86400

#: `claude -p` starts in Manual mode on every plan, so an unattended run does
#: NOTHING unless it is told what it may do. Each of these is a real answer, and
#: the picker states the consequence rather than the name.
PERMS = [
    ('auto', 'a classifier reviews each action instead of you'),
    ('acceptEdits', 'writes files without asking; shell and network still gated'),
    ('dontAsk', 'denies anything outside your allow rules — it can report, not change'),
]


def registry_path(cfgdir=None):
    return os.path.join(cfgdir or _c.config_dir, 'archeus-loops.json')


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or (
            isinstance(v, float) and not math.isfinite(v)):
        return None
    return v


def _unreadable(cfgdir=None):
    return jsonstore.refused(registry_path(cfgdir))


def _load(cfgdir=None):
    d = jsonstore.load(registry_path(cfgdir), expect=dict)
    rows = d.get('loops')
    if not isinstance(rows, list):
        return []
    return [r for r in rows if isinstance(r, dict)]


def _running(row):
    if row.get('stopped'):
        return False
    if row.get('kind') == 'schedule':
        return True
    return proc.pid_alive(row.get('pid') or 0) is not False


def _save(rows, cfgdir=None):
    if _unreadable(cfgdir):
        return False
    if len(rows) > MAX_KEPT:
        finished = [r for r in rows if not _running(r)]
        gone = {id(r) for r in finished[:len(rows) - MAX_KEPT]}
        rows = [r for r in rows if id(r) not in gone]
    return _c.write_json_atomic(registry_path(cfgdir), {'loops': rows})


def loop_prompt(interval='', prompt=''):
    """The message to type. Mirrors the documented `/loop` grammar exactly:

      interval + prompt → fixed schedule
      prompt only       → Claude picks the delay each iteration
      interval only     → the built-in maintenance prompt, or your loop.md
      neither           → the same, self-paced
    """
    return ' '.join(p for p in ('/loop', (interval or '').strip(),
                                (prompt or '').strip()) if p)


def record(path, encoded, cfgdir, interval, prompt, pid, name='',
           kind='session', perm='auto', ttl=DEFAULT_TTL):
    """Note a loop archeus just started. Returns the row, or None when it could not be saved."""
    row = {'id': uuid.uuid4().hex[:8], 'kind': kind,
           'path': path, 'encoded': encoded, 'cfgdir': cfgdir or '',
           'name': name or os.path.basename(path.rstrip('\\/')) or path,
           'interval': interval or '', 'prompt': prompt or '',
           'text': loop_prompt(interval, prompt),
           'perm': perm or 'auto',
           'started': time.time(), 'expires': time.time() + (ttl or DEFAULT_TTL),
           'runs': 0, 'last_run': 0.0, 'last_cost': 0.0, 'last_result': '',
           'last_error': '', 'journal': [],
           'pid': int(pid or 0), 'create_time': proc.process_create_time(pid),
           'stopped': 0.0}
    rows = _load(cfgdir)
    rows.append(row)
    return row if _save(rows, cfgdir) else None


def _newest_transcript(row):
    """The session file that loop is most likely writing into.

    archeus cannot know the session id it just created — Claude Code mints it
    — so the newest transcript in the project folder that has been touched since
    the loop started is the honest answer, and none is reported when nothing
    has been."""
    started = _num(row.get('started'))
    if started is None:
        return None
    try:
        folder = store.project_folder(row.get('cfgdir') or None, row['encoded'])
    except Exception:
        return None
    best, best_m = None, 0
    try:
        for fn in os.listdir(folder):
            if not fn.endswith('.jsonl'):
                continue
            p = os.path.join(folder, fn)
            m = os.path.getmtime(p)
            if m >= started - 5 and m > best_m:
                best, best_m = p, m
    except OSError:
        return None
    return (best, best_m) if best else None


def _turns_since(jsonl, since):
    """Assistant turns written after *since* — one per loop iteration, plus the
    turns you type yourself. Counted from the transcript because that is the
    only record of a fire that exists outside the session."""
    from . import transcripts
    n = 0
    for obj in transcripts.iter_json(jsonl, prefilter='"assistant"'):
        if obj.get('type') != 'assistant':
            continue
        ts = obj.get('timestamp') or ''
        if not isinstance(ts, str) or not ts:
            continue
        try:
            import datetime as _dt
            t = _dt.datetime.fromisoformat(ts.replace('Z', '+00:00')).timestamp()
        except ValueError:
            continue
        if t >= since:
            n += 1
    return n


def listing(cfgdir=None, with_activity=True):
    """Every loop archeus started, newest first, with live state.

    For a SESSION loop `running` is the process — a session can be open with its
    loop already stopped from inside, so the board says "session open" rather
    than claiming the loop is still scheduled. For a SCHEDULED loop it is the
    scheduler entry, which is the thing that will actually fire again."""
    out = []
    for row in reversed(_load(cfgdir)):
        r = dict(row)
        r.setdefault('kind', 'session')
        exp = _num(r.get('expires'))
        started = _num(r.get('started'))
        r['expired'] = exp is not None and time.time() >= exp
        if r['kind'] == 'schedule':
            r['running'] = bool(is_scheduled(r['id'])) and not r.get('stopped')
            r['unknown_pid'] = False
            r['expires_in'] = max(0, int((exp or 0) - time.time()))
        else:
            alive = proc.pid_alive(r.get('pid') or 0)
            # a row with no create time cannot be proven dead: it stays listed as running
            unproven = alive is None and r.get('create_time') is None
            r['running'] = (bool(alive) or unproven) and not r.get('stopped')
            r['unknown_pid'] = alive is None
        r['age'] = max(0, int(time.time() - (started or time.time())))
        r['iterations'] = 0
        r['last_activity'] = 0
        if with_activity and r['running'] and r['kind'] == 'session':
            found = _newest_transcript(r)
            if found:
                jsonl, mtime = found
                r['last_activity'] = max(0, int(time.time() - mtime))
                r['transcript'] = os.path.basename(jsonl)[:-6]
                try:
                    r['iterations'] = _turns_since(jsonl, started)
                except Exception:
                    pass
        out.append(r)
    return out


def stop(loop_id, cfgdir=None, anyway=False):
    """Stop a loop for good. (ok, message).

    A SCHEDULED loop is removed from the OS scheduler, which is exact: it cannot
    fire again. A SESSION loop has no such lever — its tasks live inside the
    conversation — so stopping it means ending that session, which is blunt and
    is labelled as such wherever it is offered. A session whose pid cannot be
    probed is refused unless *anyway* is the caller's explicit second action,
    which may hit a reused pid.
    """
    rows = _load(cfgdir)
    for row in rows:
        if row.get('id') != loop_id:
            continue
        if row.get('kind') == 'schedule':
            ok, msg = unschedule(loop_id)
            if ok:
                row['stopped'] = time.time()
                if _save(rows, cfgdir) is False:
                    # the unschedule happened and is not retried; only the ack
                    # changes: the board still reads this row as running
                    return False, ('archeus could not write the loop registry; '
                                    'the board still shows the old state')
            return ok, msg
        pid = int(row.get('pid') or 0)
        if not pid:
            return False, 'archeus has no process handle for that loop'
        alive = proc.pid_alive(pid)
        if alive is None and not anyway:      # unknown is not alive: a kill on it could hit a reused pid
            return False, 'archeus cannot tell whether that session is still running'
        if alive is False:
            row['stopped'] = time.time()
            if _save(rows, cfgdir) is False:
                return False, ('archeus could not write the loop registry; '
                               'the board still shows the old state')
            return True, 'That session had already ended'

        if row.get('create_time') is not None and alive is not None:
            proc.kill_pid_tree(pid, row['create_time'])
        else:                          # a row recorded before create times were kept
            class _P:                  # kill_tree wants a Popen-shaped thing
                def __init__(self, pid):
                    self.pid = pid

                def poll(self):
                    return None

                def kill(self):
                    # kill_group lands here for a child that is not a group leader: the
                    # recorded pid is all there is, so send the TERM proc.kill_pid_tree
                    # sends for the same case. Gone already is a win, not a failure.
                    try:
                        os.kill(self.pid, 15)
                    except OSError:
                        pass

                def wait(self, timeout):
                    for _ in range(int(timeout * 10)):
                        if proc.pid_alive(self.pid) is False:
                            return
                        time.sleep(0.1)
                    raise subprocess.TimeoutExpired(str(self.pid), timeout)
            proc.kill_tree(_P(pid))
        # a dying process needs a moment, so poll for a bounded 3 s; only a proven exit stamps stopped
        gone = None
        for _ in range(30):
            gone = proc.pid_alive(pid)
            if gone is False:
                break
            time.sleep(0.1)
        if gone is not False:
            return False, 'archeus could not confirm that the session ended; the loop is still running'
        row['stopped'] = time.time()
        if _save(rows, cfgdir) is False:
            # the kill is confirmed and is not repeated; but `_running` reads the
            # registry, not this row, so saying 'Session ended' would invite the
            # opposite action against a state the operator was told is gone
            return False, ('archeus could not write the loop registry; '
                           'the board still shows the old state')
        return True, 'Session ended'
    return False, 'No such loop'


def forget(loop_id, cfgdir=None):
    """Drop a finished loop from the board. Never touches the session."""
    rows = [r for r in _load(cfgdir) if r.get('id') != loop_id]
    return bool(_save(rows, cfgdir))


def renew(loop_id, cfgdir=None, ttl=DEFAULT_TTL):
    """Push a scheduled loop's expiry out. Explicit, because a loop that renews
    itself is a loop that runs forever by accident."""
    if not ttl or ttl <= 0:
        return False, 'Renewal needs a ttl above zero'
    rows = _load(cfgdir)
    for row in rows:
        if row.get('id') == loop_id:
            row['expires'] = time.time() + ttl
            if not _save(rows, cfgdir):
                return False, 'Could not save the renewal: the loop keeps its old expiry'
            return True, 'Renewed for %d days' % (ttl // 86400)
    return False, 'No such loop'


# ── the OS scheduler ─────────────────────────────────────────
# One platform branch, in the shape proc.py uses: never raises, returns
# (ok, message). What runs is `archeus --loop-run <id>`, so everything the
# schedule needs to know stays in the registry rather than in a command line
# that a user might see and would have to be re-created to change.

TASK_PREFIX = 'archeus-loop-'


def task_name(loop_id):
    return TASK_PREFIX + str(loop_id)


def _interval_minutes(interval):
    """'15m' / '2h' / '1d' → minutes. Anything unparseable is an hour, which is
    the safe direction to be wrong in."""
    m = re.match(r'^\s*(\d+)\s*([smhd]?)\s*$', str(interval or ''))
    if not m:
        return 60
    n, unit = int(m.group(1)), (m.group(2) or 'm')
    mins = {'s': max(1, n // 60), 'm': n, 'h': n * 60, 'd': n * 1440}[unit]
    return max(1, min(mins, 7 * 1440))


def _runner_argv(loop_id, cfgdir):
    """What the scheduler runs. `pythonw` where it exists: a console window
    flashing up every fifteen minutes is how a background feature gets turned
    off."""
    exe = sys.executable or 'python'
    pyw = os.path.join(os.path.dirname(exe), 'pythonw.exe')
    if proc.WINDOWS and os.path.isfile(pyw):
        exe = pyw
    argv = [exe, '-m', 'claude_sessions', '--loop-run', str(loop_id)]
    if cfgdir:
        argv += ['--cfgdir', cfgdir]
    return argv


def _quote_win(argv):
    return ' '.join('"%s"' % a if ' ' in a else a for a in argv)


def schedule(loop_id, interval, cfgdir=None):
    """Register the OS scheduler entry. (ok, message)."""
    mins = _interval_minutes(interval)
    argv = _runner_argv(loop_id, cfgdir)
    if proc.WINDOWS:
        # No /ru: the task runs as the logged-on user, so nothing has to store a
        # password. The cost is that it fires only while that user is logged in,
        # which is the right trade for a developer tool.
        if mins % 1440 == 0:
            sched = ['/sc', 'daily', '/mo', str(mins // 1440)]
        elif mins % 60 == 0:
            sched = ['/sc', 'hourly', '/mo', str(mins // 60)]
        else:
            sched = ['/sc', 'minute', '/mo', str(mins)]
        r = proc.run(['schtasks', '/create', '/tn', task_name(loop_id),
                      '/tr', _quote_win(argv), '/f'] + sched, timeout=30)
        if r is None or r.returncode:
            return False, (getattr(r, 'stderr', '') or 'schtasks failed').strip()[:200]
        return True, 'Scheduled every %d min' % mins
    return _cron_write(loop_id, mins, argv)


def unschedule(loop_id):
    """Remove the entry. Reporting success when it was already gone is correct:
    the caller asked for it not to fire again."""
    if proc.WINDOWS:
        r = proc.run(['schtasks', '/delete', '/tn', task_name(loop_id), '/f'],
                     timeout=30)
        if r is None:
            return False, 'schtasks not available'
        # a delete that fails on a task still there leaves it firing; one that fails
        # because the task is already gone is the outcome the caller asked for
        if r.returncode and _scheduled_state(loop_id) is not False:
            return False, (r.stderr or 'schtasks delete failed').strip()[:200]
        return True, 'Removed from Task Scheduler'
    return _cron_write(loop_id, 0, None)


def is_scheduled(loop_id):
    return bool(_scheduled_state(loop_id))


def _scheduled_state(loop_id):
    """True or False when the scheduler answers; None when the query itself failed.
    Only a proven absence is False, so a failed query never reads as gone."""
    if proc.WINDOWS:
        r = proc.run(['schtasks', '/query', '/tn', task_name(loop_id)], timeout=30)
        if r is None:
            return None
        if r.returncode == 0:
            return True
        text = ((r.stderr or '') + (r.stdout or '')).lower()
        return False if re.search(r'cannot (find|be found)|does not exist', text) else None
    r = proc.run(['crontab', '-l'], timeout=15, env=dict(os.environ, LC_ALL='C'))
    if r is None:
        return None
    if r.returncode:
        return False if _no_crontab(r) else None
    return any(_ours(ln, loop_id) for ln in (r.stdout or '').splitlines())


def _no_crontab(r):
    return bool(re.match(r'(crontab: )?no crontab', (r.stderr or '').strip().lower()))


# ponytail: one lock per process; two archeus processes can still interleave, the re-read catches a lost line
# re-entrant: migrate holds it around a read-modify-write that calls schedule, which takes it too
_CRON_LOCK = threading.RLock()


def _cron_tag(loop_id):
    return '# ' + task_name(loop_id)


def _ours(line, loop_id):
    # the tag ends the line; a substring test would take loop 12's line for loop 1
    return line.rstrip().endswith(_cron_tag(loop_id))


# cron's */n repeats inside its field and is no timer: only periods that divide the hour or the day are exact
def _cron_spec(mins):
    if 0 < mins < 60:
        return '*/%d * * * *' % mins if 60 % mins == 0 else None
    if 60 <= mins < 1440:
        hours = mins // 60
        return '0 */%d * * *' % hours if mins % 60 == 0 and 24 % hours == 0 else None
    return '0 3 */1 * *' if mins == 1440 else None


def _cron_write(loop_id, mins, argv):
    """Rewrite the user's crontab with this loop's line added or removed.

    Read-modify-write of a file that belongs to the user, so every line that is
    not ours is carried through untouched — the same discipline as settings.json.
    """
    with _CRON_LOCK:
        # LC_ALL=C keeps cron's message in English, so the "no crontab" test below can read it
        r = proc.run(['crontab', '-l'], timeout=15, env=dict(os.environ, LC_ALL='C'))
        if r is None:
            return False, 'cron is not available on this machine'
        # cron exits 1 and says "no crontab for <user>" (macOS prefixes "crontab: ") when there
        # is none; any other failure refuses the write, even one that only mentions it
        if r.returncode and not re.match(r'(crontab: )?no crontab', (r.stderr or '').strip().lower()):
            return False, (r.stderr or 'crontab -l failed').strip()[:200]
        lines = [ln for ln in (r.stdout or '').splitlines() if not _ours(ln, loop_id)]
        if argv is not None:
            spec = _cron_spec(mins)
            if spec is None:
                return False, ('cron cannot express a %d-minute interval exactly; use a divisor '
                               'of 60 minutes, a divisor of 24 hours, or one day' % mins)
            lines.append('%s %s %s' % (spec, ' '.join(shlex.quote(a) for a in argv), _cron_tag(loop_id)))
        text = '\n'.join(lines).strip() + '\n'
        w = proc.run(['crontab', '-'], stdin=text, timeout=15)
        if w is None or w.returncode:
            return False, (getattr(w, 'stderr', '') or 'crontab failed').strip()[:200]
        # confirm the write: a line that should be there is missing, or one that should be gone stays
        back = proc.run(['crontab', '-l'], timeout=15, env=dict(os.environ, LC_ALL='C'))
        if back is None or (back.returncode and not _no_crontab(back)):
            # the read failed, so nothing is proven: an add keeps its row (the line may well be
            # there); a remove fails closed, because the row would be marked stopped while cron may still fire
            if argv is None:
                return False, 'could not re-read crontab to confirm the line was removed'
            return True, 'Scheduled, but crontab could not be re-read to confirm the line'
        present = any(_ours(ln, loop_id) for ln in (back.stdout or '').splitlines())
        if present != (argv is not None):
            return False, ('crontab did not keep the line for this loop' if argv is not None
                           else 'crontab still holds the line for this loop')
        return True, ('Scheduled every %d min' % mins) if argv is not None else 'Removed from cron'


# ── one scheduled run ────────────────────────────────────────

def run_once(loop_id, cfgdir=None):
    """Execute one iteration. This is what the scheduler actually runs.

    Everything that bounds the damage lives HERE rather than in the UI, because
    this is the only code path a forgotten task still reaches: the expiry
    unschedules itself, and the per-run budget cap rides on the invocation.
    """
    rows = _load(cfgdir)
    if _unreadable(cfgdir):
        return 1
    row = next((r for r in rows if r.get('id') == loop_id), None)
    if row is None:
        unschedule(loop_id)          # a task with no row is a leftover
        return 2
    if row.get('stopped'):
        unschedule(loop_id)
        return 0
    exp = _num(row.get('expires'))
    if row.get('expires') is not None and exp is None:
        # an expiry that cannot be read must stop the loop, not leave it without a limit
        _c.log.warning('loops: %s has an unreadable expires (%r): not running', loop_id, row.get('expires'))
        unschedule(loop_id)
        row['stopped'] = time.time()
        row['last_error'] = 'expiry unreadable'
        _save(rows, cfgdir)
        return 0
    if exp is not None and time.time() >= exp:
        unschedule(loop_id)
        row['stopped'] = time.time()
        row['last_error'] = 'expired'
        _save(rows, cfgdir)
        return 0
    # the registry is a file another same-account process can write: only the modes
    # the picker offers may reach --permission-mode (bypassPermissions is not one)
    if (row.get('perm') or 'auto') not in {p for p, _ in PERMS}:
        unschedule(loop_id)
        row['stopped'] = time.time()
        row['last_error'] = 'refused: permission mode is not one the picker offers'
        _save(rows, cfgdir)
        return 2

    started = time.time()
    out, err, code = _run_claude(row)
    rows = _load(cfgdir)    # the run can take an hour: a renew or stop made meanwhile must survive
    row = next((r for r in rows if r.get('id') == loop_id), row)
    result, cost, sid = _parse_result(out)
    row['runs'] = int(row.get('runs') or 0) + 1
    row['last_run'] = time.time()
    row['last_cost'] = cost
    row['last_result'] = redact((result or '').strip())[:400]
    row['last_error'] = '' if code == 0 else redact(err or 'exit %s' % code)[:200]
    row['session'] = sid or row.get('session', '')
    entry = {'at': row['last_run'], 'ok': code == 0, 'cost': cost,
             'secs': int(time.time() - started),
             'text': (row['last_error'] or row['last_result'] or '(no output)')[:300]}
    row['journal'] = ([entry] + list(row.get('journal') or []))[:MAX_JOURNAL]
    saved = _save(rows, cfgdir)

    try:
        write_journal_block(row)    # also when unsaved: then it is the only record of the run
    except Exception:
        pass
    if not saved:
        _c.log.warning('loops: %s ran but its result could not be saved', loop_id)
        row['last_error'] = row['last_error'] or 'the run could not be saved to the loop registry'
        code = code or 1
    if code != 0:
        try:
            from . import notify
            notify.send('Loop failed — %s' % row['name'],
                        row['last_error'] or 'See the loops board.')
        except Exception:
            pass
    return 0 if code == 0 else 1


def _run_claude(row):
    """(stdout, stderr, returncode) for one headless iteration.

    NOT `--bare`: that mode skips hooks, skills, CLAUDE.md, memory and MCP — in
    other words everything archeus provisions — and it refuses the
    subscription login. The whole point of running the loop through archeus is
    that it arrives with the project's context.
    """
    from .config import get_claude_exe, account_env
    from .memory import _budget_args
    exe = get_claude_exe()
    if not exe:
        return '', 'claude.exe not found', 127
    from .llmcall import MAX_TURNS, DISALLOWED_TOOLS
    from .sessions import HEADLESS_MARK
    mode = row.get('perm') or 'auto'
    args = [exe, '-p', '--output-format', 'json', '--permission-mode', mode,
            '--max-turns', MAX_TURNS]
    # the fence only where the mode would otherwise run writes unasked; acceptEdits
    # is a choice the user made in the picker, so it is left as they set it
    if mode in ('auto', 'dontAsk'):
        args += ['--disallowedTools', DISALLOWED_TOOLS]
    args += _budget_args()
    prompt = (row.get('prompt') or _default_prompt(row)) + '\n\n' + HEADLESS_MARK
    # A loop fires unattended, so the guard reports rather than asks; the reason
    # lands in row['last_error'], the journal and the notification for free.
    from . import quota
    env, blocked = quota.preflight(args, account_env(row.get('cfgdir') or None))
    if blocked:
        return '', blocked, 1
    r = proc.run(args, cwd=row.get('path') or None, env=env,
                 stdin=prompt, timeout=3600)
    if r is None:
        return '', 'could not start claude', 127
    return r.stdout or '', r.stderr or '', r.returncode


def _default_prompt(row):
    """A loop with no prompt runs the project's loop.md, falling back to the
    account one — the same precedence `/loop` itself applies. Read here rather
    than baked into the schedule so an edit takes effect on the next run."""
    for p in (os.path.join(row.get('path') or '', '.claude', 'loop.md'),
              os.path.join(row.get('cfgdir') or _c.config_dir, 'loop.md')):
        try:
            with open(p, encoding='utf-8-sig', errors='ignore') as f:
                text = f.read(25000).strip()     # Claude Code truncates loop.md at 25KB
        except OSError:
            continue
        if text:
            return text
    return ('Continue the unfinished work in this project. If there is nothing '
            'to do, say so in one line and stop.')


def _parse_result(out):
    """(result_text, cost_usd, session_id) from `--output-format json`.

    Tolerant on purpose: a run that produced something unparseable still counts
    as a run, and the raw text is better than a blank row."""
    try:
        d = json.loads(out or '{}')
    except ValueError:
        return (out or '').strip()[:400], 0.0, ''
    if not isinstance(d, dict):
        return (out or '').strip()[:400], 0.0, ''
    try:
        cost = float(d.get('total_cost_usd') or 0.0)
    except (TypeError, ValueError, OverflowError):
        cost = 0.0
    if not math.isfinite(cost) or isinstance(d.get('total_cost_usd'), bool):
        cost = 0.0
    return str(d.get('result') or '').strip(), cost, str(d.get('session_id') or '')


def _flat(text):
    return ' '.join(render.clean(text).split())


def write_journal_block(row):
    """Rewrite the ARCHEUS:LOOP block in the project's CLAUDE.md.

    REWRITTEN, never appended: this text is read on every turn of every session
    in the project, so an append-only log would quietly become the most
    expensive thing in the file. The last few outcomes are what a fresh run
    needs to avoid repeating itself, and older ones are dead weight.
    """
    from .claude_md import upsert_block
    from .config import _LOOP_START, _LOOP_END
    path = row.get('path') or ''
    if not path or not os.path.isdir(path):
        return False
    entries = list(row.get('journal') or [])[:JOURNAL_IN_MD]
    if not entries:
        upsert_block(path, _LOOP_START, _LOOP_END, '')
        return True
    lines = []
    for e in entries:
        when = time.strftime('%Y-%m-%d %H:%M', time.localtime(e.get('at') or 0))
        mark = '' if e.get('ok') else 'FAILED — '
        lines.append('- %s — %s%s' % (when, mark, _flat(e.get('text'))[:220]))
    section = (
        f"{_LOOP_START}\n## Background loop — recent runs (archeus — auto-maintained)\n"
        "%s\n\n"
        "This project has a scheduled loop (`%s`). What it did, newest first — "
        "continue from here rather than starting over:\n\n%s\n%s\n"
        % (_c.generated_note("this project's background loop, after every run "
                             "(the last %d are kept)" % JOURNAL_IN_MD,
                             'the Loops page'),
           _flat(row.get('text') or 'loop'), '\n'.join(lines), _LOOP_END))
    upsert_block(path, _LOOP_START, _LOOP_END, section)
    return True
