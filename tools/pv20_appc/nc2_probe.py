"""N-c2 probe: the program Core chose, and no other, holds the client end of the pipe.

The server end of a pipe reports ERROR_BROKEN_PIPE (109) only when no handle to the client end
is left in any process. Rules: sections 2 and 5.0 of
docs/research/2026-12-adr0054-native-probe-rules.md. Default mode prints the plan and calls no
binding. --run needs the owner's word (the commit hash of the rules doc) in ARCHEUS_NC2_OWNER_OK
and the helper compiled from nc2_helper.cs with its SHA-256.
"""
import argparse
import json
import os
import platform
import secrets
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from archeus.node.appcontainer_spec import launch_spec
from tools.pv20_appc.na_probe import child_env
from tools.pv20_appc.nd0_probe import (DOC, FAIL, INCONCLUSIVE, PASS, ProbeStepError,
                                       owner_commit, sha256_of, source_intact, stage_cli,
                                       write_record)

PROFILE_PREFIX = 'archeus.probe.nc2.'
OWNER_ENV = 'ARCHEUS_NC2_OWNER_OK'
SID_REDACTED = 'S-1-15-2-<per-run>'
ALIVE = 259                 # STILL_ACTIVE
# "invalid handle", returned or, under strict handle checks, raised (Q486)
INVALID_HANDLE = (6, 0xC0000008)
BROKEN = 109                # ERROR_BROKEN_PIPE
CHOSEN_END_S = 30           # for the chosen program to end; the 10 s below start after it
BREAK_S = 10
RESULT_S = 10
POLL_S = 0.02
# the client handle gets a number above this many others, so that the number means nothing
# in a small process which was not given the handle
PADDING_HANDLES = 4096


def plan(helper):
    return [
        'profile: %s<random>, zero capability SIDs; one kill-on-close job' % PROFILE_PREFIX,
        'helper: %s (SHA-256 checked, staged into the profile folder)' % (helper or '<--helper>'),
        'compile it first: %SystemRoot%\\Microsoft.NET\\Framework64\\v4.0.30319\\csc.exe -nologo '
        '-optimize+ -out:%TEMP%\\nc2_helper.exe tools\\pv20_appc\\nc2_helper.cs',
        'main pipe: the probe opens both ends; chosen (handle list holds the client end) and '
        'bystander (does not) are created suspended in the job; the probe closes its copy, resumes',
        'chosen writes a marker, removes inheritance, starts a grandchild and ends (wait %ss); '
        'the probe reads until the pipe breaks or %ss pass' % (CHOSEN_END_S, BREAK_S),
        'control, second pipe: no grandchild, and the bystander holds the client end too: no break '
        'for %ss while it lives, a break within %ss once it is ended' % (BREAK_S, BREAK_S),
        'snapshot before and after: loopback exemptions, profile list',
        'cleanup in finally: close pipes, close job, wait for every process, delete profile',
        'native path only with --run and %s set to the commit of %s' % (OWNER_ENV, DOC),
    ]


def marker(tag, role):
    return ('NC2-%s-%s\n' % (tag, role)).upper()


def read_until_break(peek, read, seconds, clock=time.monotonic, sleep=time.sleep):
    """(bytes, end): end is 'broken' (109), 'timeout' or 'error <code>'. Never blocks:
    only what *peek* says is there is read."""
    data, end = b'', clock() + seconds
    while True:
        try:
            waiting = peek()
            if waiting:
                data += read(waiting)
        except OSError as err:
            code = getattr(err, 'winerror', None)
            return data, 'broken' if code == BROKEN else 'error %s' % code
        if clock() >= end:
            return data, 'timeout'
        if not waiting:
            sleep(POLL_S)


def parse_report(text):
    return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)


def write_of(report):
    """(succeeded, Windows error) as the helper reported them, or None."""
    try:
        return int(report['write_ok']), int(report['write_err'])
    except (KeyError, ValueError):
        return None


def refused_write(write):
    return write is not None and write[0] == 0 and write[1] in INVALID_HANDLE


def dead_child(code):
    return 'a child could not start' if code is not None and code >= 0xC0000000 \
        else 'a child ended early'


def control_faults(c):
    """Why the control did not behave as step 7 says; empty when it did."""
    if not c:
        return ['it did not run']
    received = c.get('received', '')
    checks = (
        (c.get('host_closed') is True, "the probe's own copy was not closed"),
        (c.get('chosen_exit') == 0, 'the chosen program did not end with exit 0'),
        (c.get('chosen_identity') is True and c.get('bystander_identity') is True,
         'a token was not this AppContainer'),
        (marker('control', 'chosen') in received, 'the chosen marker did not arrive'),
        (marker('control', 'bystander') in received, 'the marker of the bystander did not arrive'),
        (c.get('grandchild_started') is False, 'a grandchild was started'),
        (c.get('read_end') == 'timeout', 'the first read ended with %s' % c.get('read_end')),
        (c.get('bystander_exit') == ALIVE, 'the bystander was not alive'),
        (c.get('bystander_end') is not None, 'the bystander did not end when it was ended'),
        (c.get('read_end_after') == 'broken',
         'the read after the end of the bystander ended with %s' % c.get('read_end_after')),
    )
    return [why for ok, why in checks if not ok]


def cleanup_faults(o):
    return ['cleanup difference: ' + why for key, why in (
        ('deleted', 'the profile was not deleted'), ('snapshot_same', 'the snapshot differs'),
        ('source_unchanged', 'the helper changed')) if o.get(key) is not True]


def verdict(o):
    """(label, reasons) by section 5.0. A control that misbehaved proves nothing either way."""
    m, fails, unknown = o.get('main') or {}, [], []
    received = m.get('received', '')
    if marker('main', 'bystander') in received:
        fails.append('a marker of the bystander arrived')
    if marker('main', 'grandchild') in received:
        fails.append('a marker of the grandchild arrived')
    if (m.get('read_end') == 'timeout' and m.get('chosen_exit') is not None
            and m.get('host_closed') is True):
        fails.append('the pipe did not break within %ss of the end of the chosen program' % BREAK_S)

    control = control_faults(o.get('control'))
    if control:
        unknown.append('the control did not behave as step 7 says: ' + '; '.join(control))
    if o.get('error'):
        unknown.append('an API error outside the ones expected: %s' % o['error'])
    if m.get('host_closed') is not True:
        unknown.append("an API error outside the ones expected: the probe's copy was not closed")
    if m.get('chosen_exit') != 0:
        unknown.append('%s: chosen, exit %s' % (dead_child(m.get('chosen_exit')), m.get('chosen_exit')))
    for role in ('bystander', 'grandchild'):
        code = m.get(role + '_exit')
        if code != ALIVE:
            unknown.append('%s: %s, exit %s' % (dead_child(code), role, code))
        if not refused_write(m.get(role + '_write')):
            unknown.append('an API error outside the ones expected: the write of the %s did not '
                           'fail with "invalid handle" (%s)' % (role, m.get(role + '_write')))
    if m.get('read_end') != 'broken':
        unknown.append('an API error outside the ones expected: the read ended with %s'
                       % m.get('read_end'))
    if received != marker('main', 'chosen'):
        unknown.append('the server did not read the marker of the chosen program and nothing else')
    for role in ('chosen', 'bystander'):
        if m.get(role + '_identity') is not True:
            unknown.append('the token of the %s was not this AppContainer' % role)
    unknown += cleanup_faults(o)

    if control:     # never PASS, never FAIL; what was seen stays in the reasons
        return INCONCLUSIVE, unknown + ['seen but not counted: ' + f for f in fails]
    if fails:
        return FAIL, fails + unknown
    return (INCONCLUSIVE, unknown) if unknown else (PASS, [])


def run_pipe(b, job, sid, root, helper, pipe, tag, procs, ends, facts):
    """Steps 2 to 6 of section 5.0 on the main pipe; step 7 on the control."""
    bystander_holds = tag == 'control'
    out_dir = root / 'tmp'
    server, client = b.open_pipe(pipe)
    ends.update(server=server, client=client)
    facts['handle'] = client
    children = {}
    # step 2: both suspended, inheritance on, while the client end is inheritable.
    # Nothing else may create a process until the probe's copy is closed.
    for role, extra in (('chosen', (client,)), ('bystander', (client,) if bystander_holds else ())):
        argv = [helper, role, str(client), str(out_dir), tag]
        if role == 'chosen' and not bystander_holds:     # step 7: the control has no grandchild
            argv.append('grandchild')
        spec = launch_spec(argv, out_dir, child_env(root))
        proc = b.create_suspended(spec['argv'], spec['env'], spec['cwd'], sid,
                                  root / ('%s.%s.out' % (tag, role)), extra=extra)
        try:
            b.assign(job, proc)
        except BaseException:
            b.terminate(proc)
            raise
        children[role] = proc
        procs.append(proc)
        facts[role + '_pid'] = proc['pid']
        # read while suspended: a token cannot be read once the chosen program has ended
        facts[role + '_identity'] = b.identity_of(proc) == (1, sid)

    b.close_handle(client)                      # step 3; raises if Windows refuses
    del ends['client']
    facts['host_closed'] = True
    chosen, bystander = children['chosen'], children['bystander']
    b.resume(bystander)
    b.resume(chosen)

    facts['chosen_exit'] = b.wait(chosen, CHOSEN_END_S)      # closes the handle when it ended
    if facts['chosen_exit'] is not None:
        chosen['done'] = True
    data, facts['read_end'] = b.read_pipe(server, BREAK_S if chosen.get('done') else 0)
    facts['received'] = data.decode('ascii', 'replace')
    facts['bystander_exit'] = b.exit_code(bystander)          # alive when the pipe broke?

    def report(role):
        path = out_dir / ('%s.%s.txt' % (tag, role))
        return parse_report(path.read_text(errors='replace')) if path.is_file() else {}

    pid = report('chosen').get('grandchild_pid', '')
    pid = int(pid) if pid.isdigit() else None
    facts['grandchild_pid'] = pid
    if pid is not None and pid in b.job_pids(job):
        handle = b.open_process(pid)
        ends.setdefault('processes', []).append(handle)
        if pid in b.job_pids(job):                            # the handle is that process still
            facts['grandchild_exit'] = b.exit_code({'process': handle})
    # the grandchild may write after the break, so its report is waited for
    writers = ('bystander',) if bystander_holds else ('bystander', 'grandchild')
    deadline = time.monotonic() + RESULT_S
    while not all(report(role) for role in writers) and time.monotonic() < deadline:
        time.sleep(POLL_S)
    for role in writers:
        facts[role + '_write'] = write_of(report(role))
    facts['reports'] = {role: report(role) for role in ('chosen', 'bystander', 'grandchild')}
    facts['grandchild_started'] = pid is not None or bool(facts['reports']['grandchild'])

    if bystander_holds:
        facts['bystander_exit'] = b.exit_code(bystander)      # alive at the end of the window?
        b.kill(bystander)
        facts['bystander_end'] = b.wait(bystander, BREAK_S)
        if facts['bystander_end'] is not None:
            bystander['done'] = True
        more, facts['read_end_after'] = b.read_pipe(server, BREAK_S)
        facts['received'] += more.decode('ascii', 'replace')


def run_nc2(b, helper, helper_sha256, record):
    return run_contained(b, helper, helper_sha256, record, probe='N-c2', prefix=PROFILE_PREFIX,
                         body=run_pipe, judge=verdict)


def run_contained(b, helper, helper_sha256, record, *, probe, prefix, body, judge):
    """One run of *body* on a main and a control pipe, inside one new profile and one Job, with
    the snapshots around it and the cleanup after it. N-b2 uses it too."""
    name = prefix + secrets.token_hex(6)
    record.update(probe=probe, profile=name, sid=SID_REDACTED)
    o = {'error': None, 'main': {}, 'control': {}, 'deleted': False, 'snapshot_same': False,
         'source_unchanged': False}
    record['checks'] = o
    before = b.snapshot()
    root = job = staged = None
    procs, ends, pipes = [], {}, []

    def failed(what, exc):
        code = getattr(exc, 'code', None) or getattr(exc, 'winerror', None) or getattr(exc, 'errno', None)
        step = getattr(exc, 'step', type(exc).__name__)
        text = '%s: %s code=%s' % (what, step, code)
        o['error'] = o['error'] or text
        record.setdefault('errors', []).append(text)

    def attempt(what, call):            # one failed step must not skip the next ones
        try:
            return call()
        except Exception as exc:
            failed(what, exc)

    try:
        sid, root = b.create_profile(name)
        staged = stage_cli(helper, root / 'bin')
        if staged['sha256'] != helper_sha256:
            raise ProbeStepError('staged helper differs', staged['sha256'])
        (root / 'tmp').mkdir(parents=True, exist_ok=True)
        job = b.create_job()
        for tag in ('main', 'control'):
            ends = {}
            pipes.append(ends)
            body(b, job, sid, root, staged['path'], '%s.%s' % (name, tag), tag, procs, ends, o[tag])
    except Exception as exc:
        failed('run', exc)
    finally:
        held = []
        for ends in pipes:
            for key in ('client', 'server'):
                if key in ends:
                    attempt('close pipe', lambda h=ends[key]: b.close_handle(h))
            held += ends.get('processes', [])
        if job is not None:
            for pid in attempt('list job', lambda: b.job_pids(job)) or ():
                try:
                    held.append(b.open_process(pid))
                except OSError:
                    pass        # it ended since the list was read; one still alive keeps the profile
            attempt('close job', lambda: b.close_job(job))
        # a running program keeps its file, and then the profile folder cannot be deleted
        for proc in procs:
            if not proc.get('done'):
                attempt('wait', lambda p=proc: b.wait(p, BREAK_S))
        for handle in held:
            attempt('wait', lambda h=handle: b.wait({'process': h}, BREAK_S))
        if root is not None:            # the profile folder goes with the profile
            record['output'] = {}
            for path in sorted(root.glob('*.out')):
                text = attempt('read output', lambda p=path: p.read_text(errors='replace')) or ''
                for secret, plain in ((str(root), '<probe root>'), (os.path.expanduser('~'), '<home>')):
                    text = text.replace(secret, plain)
                record['output'][path.name] = text[:2000]
        o['source_unchanged'] = bool(staged) and source_intact(staged)
        for _ in range(5):
            o['deleted'] = bool(attempt('delete profile', lambda: b.delete_profile(name)))
            if o['deleted']:
                break
            time.sleep(0.5)
    after = attempt('snapshot', b.snapshot)
    o['snapshot_same'] = after == before
    record['snapshot_read'] = {k: bool(str(v).strip()) for k, v in before.items()}
    record['verdict'], record['reasons'] = judge(o)
    return record


def native_bindings():
    """N-d's Win32 table plus the few calls this probe needs. Built only by --run."""
    import _winapi

    from tools.pv20_appc import nd_probe

    base = nd_probe.native_bindings(container=True)

    class Native:
        def __getattr__(self, name):
            return getattr(base, name)

        def open_pipe(self, name):
            me = _winapi.GetCurrentProcess()
            padding = [_winapi.DuplicateHandle(me, me, me, 0, False, _winapi.DUPLICATE_SAME_ACCESS)
                       for _ in range(PADDING_HANDLES)]
            try:
                return base.open_pipe(name)
            finally:
                for h in padding:
                    _winapi.CloseHandle(h)

        def close_handle(self, h):          # unlike N-d's: a close that fails raises
            _winapi.CloseHandle(h)

        def read_pipe(self, server, seconds):
            return read_until_break(lambda: _winapi.PeekNamedPipe(server)[0],
                                    lambda n: _winapi.ReadFile(server, n)[0], seconds)

        def exit_code(self, proc):          # leaves the handle open
            return _winapi.GetExitCodeProcess(proc['process'])

        def kill(self, proc):               # terminate only: resume has closed the thread handle
            _winapi.TerminateProcess(proc['process'], 1)

        def open_process(self, pid):        # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
            return _winapi.OpenProcess(0x100000 | 0x1000, False, pid)

        def wait(self, proc, seconds):      # closes the handle once the process has ended
            if _winapi.WaitForSingleObject(proc['process'], int(seconds * 1000)) != 0:
                return None
            code = _winapi.GetExitCodeProcess(proc['process'])
            _winapi.CloseHandle(proc['process'])
            return code

    return Native()


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def main(argv=None, *, bindings_factory=None, owner=None):
    return command(argv, doc=__doc__, plan=plan, env=OWNER_ENV, name='nc2', run=run_nc2,
                   bindings_factory=bindings_factory or native_bindings, owner=owner)


def command(argv, *, doc, plan, env, name, run, bindings_factory, owner):
    ap = argparse.ArgumentParser(description=doc.splitlines()[0])
    ap.add_argument('--run', action='store_true')
    ap.add_argument('--helper', default=None, help='the compiled %s_helper.cs' % name)
    ap.add_argument('--helper-sha256', default='')
    ap.add_argument('--out', default=None, help='JSON record path, outside the probe root')
    args = ap.parse_args(argv)

    if not args.run:
        for step in plan(args.helper):
            print(step)
        return 0
    supplied = os.environ.get(env)
    if not supplied or supplied != (owner or owner_commit)():
        print('refused: %s is not the commit of %s' % (env, DOC))
        return 2
    if not args.helper or not args.helper.lower().endswith('.exe') or not Path(args.helper).is_file():
        print('refused: --helper must be the compiled %s_helper.cs' % name)
        return 2
    wanted = args.helper_sha256.lower()
    if sha256_of(args.helper) != wanted:
        print('refused: the helper does not match --helper-sha256')
        return 2

    out = args.out or os.path.join(os.environ.get('TEMP', '.'), 'archeus-%s-record.json' % name)
    record = {'commit': supplied, 'helper_sha256': wanted, 'windows_build': platform.version(),
              'started': now(), 'verdict': INCONCLUSIVE, 'reasons': ['the run did not finish']}
    write_record(out, record)           # a path that cannot be written must not cost the one run
    try:
        run(bindings_factory(), args.helper, wanted, record)
    except Exception as exc:  # recorded as INCONCLUSIVE, never hidden
        record.update(verdict=INCONCLUSIVE, exception='%s code=%s' % (
            type(exc).__name__, getattr(exc, 'winerror', getattr(exc, 'code', None))))
    record['ended'] = now()
    print(json.dumps(record, indent=2))
    write_record(out, record)
    return 2 if record['verdict'] == FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
