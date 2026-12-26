"""The execution hook (p11-design-gate §10): Claude Code's PreToolUse command
for an Archeus execution, and the same file the fake agent runs.

    <python> hook.py      (the tool call as JSON on stdin, as Claude Code sends it)

Standard library only and no package imports: it runs inside the agent's
process tree, with the agent's environment, and must behave identically for
every harness that runs it.

In order: the global STOP sentinel -> halt; this execution's STOP, PAUSE or
HANDOFF flag (`<ARCHEUS_HOME>/run/exec/<id>/ctl/`) -> halt; a sentinel whose
state cannot be determined -> halt; otherwise the request goes to Core as
`<ARCHEUS_HOME>/run/exec/<id>/req/<seq>.req.json` and the hook waits for Core's
`res/<seq>.res.json` — never one beside the request, which the execution could
have written itself (PV-20 §7.5). Core answers `allow`, `deny` or `halt`. No
answer in time, an unreadable answer, a missing identity, a crash: deny and halt
(fail closed, D13). A halt leaves `req/halted.json`, which is how Core tells a
halted process from one that finished (§9.1).

Answered in Claude Code's hook protocol (P20, ADR-0049 §3):
    allow  exit 0, on stdout {"hookSpecificOutput": {..., "permissionDecision": "allow"}}
    deny   exit 2, the reason on stderr, nothing on stdout: exit code 2 is the
           documented unconditional block, whatever another source's hook says
    halt   exit 0, on stdout {"continue": false, "stopReason": reason} AND the
           PreToolUse `permissionDecision: "deny"`: Claude Code does not treat
           `continue: false` alone as a block of the call it answers (PV-19, O4)
Never any other exit code: Claude Code treats one as a non-blocking error and
lets the call through, so a crash anywhere is a halt, or a deny when even the
halt cannot be written.
"""

import hashlib
import json
import os
import re
import signal
import sys
import time

#: inside Claude Code's own 120 s limit on the hook: one it times out is not documented to
#: block the call (harnesses/claude_code/adapter.py HOOK_TIMEOUT_S)
MAX_WAIT_S = 100.0


def wait_s(raw):
    # runs at import, outside every handler: a value that will not parse must not
    # exit with the status Claude Code lets the call through on
    try:
        v = float(raw)
    except ValueError:
        return 60.0
    return min(v, MAX_WAIT_S) if v >= 0 else 60.0


WAIT_S = wait_s(os.environ.get('ARCHEUS_HOOK_WAIT', '60'))
POLL_S = 0.05
#: a request file past this is not parsed by Core, which then answers it with a nonce the hook
#: does not recognise: the hook halts at once instead of waiting out WAIT_S for that answer
MAX_REQUEST_BYTES = 8 * 1024 * 1024
#: the mailbox entries a reservation lists before the hook halts: every judged call leaves a
#: `.lock` and a `.req.json`, never removed, so this is about 50 000 calls per execution
RESERVE_MAX_ENTRIES = 100_000
#: how often a reservation may lose the race for a number before the hook halts
RESERVE_ATTEMPTS = 100
#: and how long it may keep trying, so a slow listing of a big mailbox cannot stall the hook
RESERVE_WAIT_S = 5.0
#: a `.req.part` older than this was left by a hook that was killed mid-write
PART_STALE_S = 60.0
_ID = re.compile(r'exe_[0-7][0-9A-HJKMNP-TV-Z]{25}\Z')      # ids.is_ulid's shape
#: archeus.infra.paths' class directories, mirrored: this file imports no package
REQUEST_DIR, RESPONSE_DIR, SENTINEL_DIR = 'req', 'res', 'ctl'


#: Claude Code's documented blocking exit code (a deny)
DENY_EXIT = 2


def _unique(pairs):
    # a repeated key would be read last-wins: an answer with two decisions is no answer
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('a field name repeats')
    return obj


def decision(kind, reason=''):
    """The stdout JSON of an exit-0 answer: allow, halt or a PreCompact's continue."""
    if kind == 'continue':
        return {}                   # a PreCompact answer: nothing to decide
    if kind == 'halt':
        # `continue: false` alone does not block the call it answers: Claude
        # Code 2.1.291 runs a call its own rules allow and only then stops, and
        # does not stop at all when it refuses the call itself (PV-19, O4). The
        # deny is what keeps a halt fail-closed for the call in flight.
        reason = reason or 'halted by Archeus'
        return {'continue': False, 'stopReason': reason,
                'hookSpecificOutput': {'hookEventName': 'PreToolUse',
                                       'permissionDecision': 'deny',
                                       'permissionDecisionReason': reason}}
    if kind != 'allow':
        raise ValueError('only allow, halt and continue answer on stdout: %r' % (kind,))
    return {'hookSpecificOutput': {'hookEventName': 'PreToolUse',
                                   'permissionDecision': 'allow'}}


def answer(kind, reason=''):
    """(stdout, stderr, exit code) for one decision."""
    if kind == 'deny':
        text = ''.join(c if c.isprintable() else '?' for c in str(reason or ''))
        return '', text or 'denied by Archeus', DENY_EXIT
    return json.dumps(decision(kind, reason)), '', 0


def _mailbox(box):
    # os.makedirs looks at the parent before it accepts an existing leaf, and an
    # execution may be refused its directory's metadata while its mailbox is open
    if not os.path.isdir(box):
        os.makedirs(box, exist_ok=True, mode=0o700)


def _write_json(box, name, obj):
    tmp = os.path.join(box, '%s.%d.tmp' % (name, os.getpid()))
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(obj, f)
            f.flush()
            os.fsync(f.fileno())    # the bytes must reach the disk before the name does
        os.replace(tmp, os.path.join(box, name))
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _reap_part(path):
    try:
        if time.time() - os.path.getmtime(path) > PART_STALE_S:
            os.remove(path)
    except OSError:
        pass


def _halted(box, seq, reason):
    try:
        _mailbox(box)
        _write_json(box, 'halted.json', {'seq': seq, 'reason': reason, 'at': time.time()})
    except OSError:
        pass


def _sentinel(path, name, why):
    """None when the sentinel at *path* is absent; otherwise the halt reason —
    *why* when it is present, a distinct one when its state cannot be determined
    (PV-20 §3.7, §7.4 Gap A). Only a lookup that reports the name missing is
    absent: `os.path.exists` also answered False for a denied lookup and for a
    dangling link, which let the hook proceed."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError:
        return "cannot determine the %s's state; halted (fail closed)" % name
    return why


def request_digest(request):
    """A request's content as Core judged it; the answer echoes it, so a request the
    execution rewrote after the hook wrote it is never answered as the hook's."""
    return hashlib.sha256(json.dumps(request, sort_keys=True, separators=(',', ':'))
                          .encode('utf-8')).hexdigest()


def _reserve(box, body):
    """Write the request under the next free sequence number, atomically. The
    number is taken by creating `<seq>.lock` exclusively, and the lock is never
    removed, so two hooks can never hold one number."""
    _mailbox(box)
    deadline = time.monotonic() + RESERVE_WAIT_S
    for _ in range(RESERVE_ATTEMPTS):
        if time.monotonic() > deadline:
            break
        taken = []
        with os.scandir(box) as entries:       # the execution can fill the box: bound the listing too
            for i, e in enumerate(entries):
                if i >= RESERVE_MAX_ENTRIES:
                    raise OSError('the request mailbox is too large; halted (fail closed)')
                if time.monotonic() > deadline:
                    raise OSError('the request mailbox listing timed out; halted (fail closed)')
                if e.name.endswith('.req.part'):
                    _reap_part(os.path.join(box, e.name))
                h = e.name.split('.')[0]
                if h.isascii() and h.isdigit():   # '²'.isdigit()
                    taken.append(int(h))
        seq = max(taken, default=0) + 1
        try:
            os.close(os.open(os.path.join(box, '%d.lock' % seq),
                             os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        except FileExistsError:
            continue                    # a concurrent hook took it: try the next
        part = os.path.join(box, '%d.req.part' % seq)
        try:
            # the body carries the hook token and the tool's input: the part is
            # private before a byte lands in it, whatever the process umask is
            fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(dict(body, seq=seq), f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(part, os.path.join(box, '%d.req.json' % seq))
        except BaseException:           # a signal's SystemExit too: no part is left behind
            try:
                os.remove(part)
            except OSError:
                pass
            raise
        return seq
    raise OSError('the request mailbox stayed contended; halted (fail closed)')


def run(payload, environ):
    home, eid = environ.get('ARCHEUS_HOME'), environ.get('ARCHEUS_EXECUTION_ID', '')
    token = environ.get('ARCHEUS_HOOK_TOKEN')
    if environ.get('ARCHEUS_HOOK_ACTIVE'):
        return 'halt', 'the Archeus hook may not run inside itself'
    if not (home and token and _ID.match(eid)):
        return 'halt', 'this process has no Archeus execution identity'
    exec_dir = os.path.join(home, 'run', 'exec', eid)
    box = os.path.join(exec_dir, REQUEST_DIR)
    if payload.get('hook_event_name') == 'PreCompact':
        # the context-pressure backstop (p12-design-gate §13.1): recorded for
        # Core, never asked of it; compaction itself goes ahead
        try:
            _mailbox(box)
            _write_json(box, 'precompact.json',
                        {'at': time.time(), 'trigger': payload.get('trigger')})
        except OSError:
            pass
        return 'continue', ''
    estop = os.path.join(home, 'run', 'STOP')

    def stopped():
        why = _sentinel(estop, 'emergency stop', 'emergency stop')
        for flag, reason in (('STOP', 'stopped by Archeus'), ('PAUSE', 'paused by Archeus'),
                             ('HANDOFF', 'handing off to a fresh session')):
            why = why or _sentinel(os.path.join(exec_dir, SENTINEL_DIR, flag),
                                   flag + ' flag', reason)
        return why

    why = stopped()
    if why:
        _halted(box, None, why)
        return 'halt', why
    # Core never deletes an answer and the execution can empty req/, so a number is reused:
    # an answer is this request's only when it echoes this nonce
    nonce = os.urandom(16).hex()
    body = {'token': token, 'tool': payload.get('tool_name'),
            'input': payload.get('tool_input'), 'cwd': payload.get('cwd'), 'nonce': nonce,
            'tool_use_id': payload.get('tool_use_id')}
    if len(json.dumps(body)) > MAX_REQUEST_BYTES - 64:      # 64: the `seq` key _reserve adds
        why = 'the tool call is too large for Archeus to judge; halted (fail closed)'
        _halted(box, None, why)
        return 'halt', why
    try:
        seq = _reserve(box, body)
    except OSError as e:
        why = str(e)
        _halted(box, None, why)
        return 'halt', why
    digest = request_digest(dict(body, seq=seq))
    res = os.path.join(exec_dir, RESPONSE_DIR, '%d.res.json' % seq)
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        why = stopped()
        if why:
            _halted(box, seq, why)
            return 'halt', why
        try:
            with open(res, encoding='utf-8') as f:
                got = json.load(f, object_pairs_hook=_unique)
        except (OSError, ValueError):
            time.sleep(POLL_S)
            continue
        if isinstance(got, dict) and got.get('nonce') != nonce:
            time.sleep(POLL_S)
            continue
        if isinstance(got, dict) and got.get('digest') != digest:
            _halted(box, seq, 'the request changed before Archeus answered it')
            return 'halt', 'the request was rewritten before Archeus answered it'
        kind = got.get('decision') if isinstance(got, dict) else None
        if kind not in ('allow', 'deny', 'halt'):
            break
        if kind == 'halt':
            _halted(box, seq, got.get('reason') or '')
        return kind, got.get('reason') or ''
    _halted(box, seq, 'Archeus did not answer')
    return 'halt', 'Archeus did not answer; denied and halted (fail closed)'


def main():
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8')
        except (AttributeError, ValueError, OSError):
            pass
    env = dict(os.environ)
    os.environ['ARCHEUS_HOOK_ACTIVE'] = '1'
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError('the hook input is a JSON object')
        kind, reason = run(payload, env)
    except Exception as e:              # a broken hook never allows
        kind, reason = 'halt', 'the Archeus hook failed: %s' % type(e).__name__
    out, err, code = answer(kind, reason)
    if out:
        sys.stdout.write(out)
        sys.stdout.flush()
    if err:
        sys.stderr.write(err)
        sys.stderr.flush()
    return code


def _signalled(signum, frame):
    raise SystemExit(DENY_EXIT)


def guarded(fn=main):
    """*fn*'s exit code, or the deny's when anything at all escapes it (even the
    write of a halt): never a code Claude Code would let the call through on."""
    try:
        for name in ('SIGTERM', 'SIGHUP', 'SIGINT'):
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), _signalled)
        code = fn()
    except BaseException:               # noqa: B036 — nothing may leave but an answer
        code = None
    if code in (0, DENY_EXIT):
        return code
    try:
        sys.stderr.write('the Archeus hook failed; denied (fail closed)')
        sys.stderr.flush()
    except Exception:
        pass
    return DENY_EXIT


if __name__ == '__main__':
    code = guarded()
    try:            # a flush the interpreter would do at exit can fail too, and
        sys.stdout.flush()      # then it exits 120 whatever was returned: flush
        sys.stderr.flush()      # here, and leave without the interpreter's
    except Exception:           # own finalisation
        code = DENY_EXIT
    os._exit(code)
