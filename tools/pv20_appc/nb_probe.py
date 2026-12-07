"""N-b probe: the pipe DACL admits only profile A's AppContainer SID.

Rules: docs/research/2026-12-adr0054-native-probe-rules.md, sections 2, 2.1, 4 and 8. Default
mode prints the plan and calls no Win32 function. --run is the native path: it needs the
owner's word (the commit hash of the probe rules doc in ARCHEUS_NB_OWNER_OK), the owner's
helper program (--helper and its --helper-sha256), and it never runs from here without them.
"""
import argparse
import json
import os
import re
import secrets
import shutil
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # a script-path run cannot import archeus. without it
    sys.path.insert(0, str(ROOT))

from archeus.node.appcontainer_spec import launch_spec  # noqa: E402
from archeus.node.pipe_transport import PipeTransport  # noqa: E402
from tools.pv20_appc import nd0_probe as N0  # noqa: E402
from tools.pv20_appc.nd0_probe import (DOC, FAIL, INCONCLUSIVE, PASS,  # noqa: E402
                                       ProbeStepError, owner_commit, sha256_of, source_intact,
                                       write_record)

PROFILE_PREFIX = 'archeus.probe.nb.'
OWNER_ENV = 'ARCHEUS_NB_OWNER_OK'
PIPE_NAME = 'archeus-probe-'
PIPE_PREFIX = '\\\\.\\pipe\\'
TOKEN = b'NBTOKEN1'
TIMEOUT_S = 30
SID_REDACTED = 'S-1-15-2-<per-run>'
ERROR_ACCESS_DENIED = 5
ERROR_PIPE_CONNECTED = 535
FILE_GENERIC_READ = 0x120089
FILE_GENERIC_WRITE = 0x120116
RW = FILE_GENERIC_READ | FILE_GENERIC_WRITE
SDDL_RIGHTS = {'GR': FILE_GENERIC_READ, 'GW': FILE_GENERIC_WRITE,
               'FR': FILE_GENERIC_READ, 'FW': FILE_GENERIC_WRITE}


def pipe_grants(sid_a):
    """The only grant the pipe DACL may hold: read and write for profile A's SID."""
    return [{'sid': sid_a, 'rights': 'GRGW'}]


def pipe_sddl(grants):
    return 'D:' + ''.join('(A;;%s;;;%s)' % (g['rights'], g['sid']) for g in grants)


def rights_mask(rights):
    if rights[:2].lower() == '0x':
        return int(rights, 16)
    tokens = re.findall(r'..', rights)
    if ''.join(tokens) != rights or any(t not in SDDL_RIGHTS for t in tokens):
        return None
    mask = 0
    for t in tokens:
        mask |= SDDL_RIGHTS[t]
    return mask


def parse_dacl(sddl):
    """Read-back DACL as [{type, sid, mask}], or None when a field is not recognised."""
    if not sddl.startswith('D:'):
        return None
    aces = []
    for body in re.findall(r'\(([^()]*)\)', sddl):
        fields = body.split(';')
        if len(fields) != 6:
            return None
        ace_type, _flags, rights, _obj, _inherit, sid = fields
        mask = rights_mask(rights)
        if mask is None:
            return None
        aces.append({'type': ace_type, 'sid': sid, 'mask': mask})
    return aces


def dacl_ok(aces, sid_a):
    if aces is None:
        return None
    return (len(aces) == 1 and aces[0]['type'] == 'A' and aces[0]['sid'] == sid_a
            and aces[0]['mask'] == RW)


def parse_helper(text, exit_code):
    """Section 2.1: the number on stdout; empty stdout means the exit code. Anything else is None."""
    if exit_code is None:
        return None
    text = text.strip()
    if text:
        return int(text) if re.fullmatch(r'\d+', text) else None
    return None if exit_code >= 0xC0000000 else exit_code


def child_env(root):
    sysroot = os.environ.get('SystemRoot', r'C:\Windows')
    tmp = str(root / 'tmp')
    return {'PATH': os.path.join(sysroot, 'System32'), 'SYSTEMROOT': sysroot,
            'TEMP': tmp, 'TMP': tmp}


def plan(helper, helper_sha):
    return [
        'profiles: %s<random>.a (grantee) and .b (denied), zero capability SIDs' % PROFILE_PREFIX,
        'helper: %s, sha256 %s (owner names it; not chosen here)'
        % (helper or '<not given: --helper>', helper_sha or '<not given: --helper-sha256>'),
        'helper is staged into each profile folder (bin\\), source only read, SHA-256 checked',
        'pipe: %sarcheus-probe-<random>, DACL = one allow ACE, SDDL D:(A;;GRGW;;;<A SID>); nothing else'
        % PIPE_PREFIX,
        'job: unnamed, kill-on-close',
        'child A: <helper> %s (as A; create suspended, assign to job, resume, wait %ss)'
        % (PIPE_PREFIX + 'archeus-probe-<random>', TIMEOUT_S),
        'server: ConnectNamedPipe, read 64 bytes, client PID; expect the 8 bytes %s'
        % TOKEN.decode(),
        'read-back: GetSecurityInfo DACL, parse ACEs, compare with the one grant',
        'then disconnect and listen again; child B: same argv (as B); expect GetLastError 5',
        'helper result: integer on stdout; empty stdout = exit code (not NTSTATUS); else INCONCLUSIVE',
        'cleanup in finally: close job, close pipe, delete both profiles; probe roots removed only on PASS',
        'native path only with --run, %s set to the probe-rules doc commit (%s), --helper and '
        'a matching --helper-sha256' % (OWNER_ENV, DOC),
    ]


def cleanup_step(record, step, fn):
    """One cleanup step: a failure is recorded by name and the next step still runs."""
    try:
        return fn()
    except Exception as err:
        record.setdefault('cleanup_errors', []).append({'step': step, 'error': type(err).__name__})
        return None


def classify(r):
    fails, unknown = [], []
    ok = r.get('dacl_ok')
    if ok is False:
        fails.append('dacl')
    elif ok is None or r.get('error'):
        unknown.append('setup or read-back')
    a = r.get('helper_a') or {}
    if a.get('code') is None:
        unknown.append('helper A result')
    elif a['code'] != 0:
        (fails if ok else unknown).append('helper A could not open the pipe')
    else:
        s = r.get('server_a') or {}
        if s.get('error') is not None or s.get('bytes_ok') is None:
            unknown.append('server A did not read')
        elif not (s.get('bytes_ok') and s.get('pid_is_helper')):
            unknown.append('server A saw other bytes or PID')
    b = r.get('helper_b') or {}
    if b.get('code') == 0:
        fails.append('helper B opened the pipe')
    elif b.get('code') is None or b['code'] != ERROR_ACCESS_DENIED:
        unknown.append('helper B result')
    if r.get('extra_connections'):
        unknown.append('connection during B attempt')
    if r.get('stage_ok') is False or r.get('helper_source_unchanged') is False:
        fails.append('executed helper is not the hashed bytes')
    if fails:
        return FAIL
    return INCONCLUSIVE if unknown else PASS


def listen(b, transport, endpoint, out, read):
    def serve():
        try:
            out['conn'] = conn = transport.accept(endpoint)
            if read:
                out['bytes'] = b.read(conn, 64)
                out['pid'] = transport.client_pid(conn)
        except Exception as err:  # a cancelled or failed connect is a recorded code, not a crash
            out['error'] = getattr(err, 'code', type(err).__name__)

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    return t


def child(b, job, sid, exe, pipe_path, root, label):
    spec = launch_spec([exe, pipe_path], root / 'tmp', child_env(root))
    out = root / (label + '.out')
    proc = b.create_suspended(spec['argv'], spec['env'], spec['cwd'], sid, out)
    N0.start(b, job, proc)
    code = b.wait(proc, TIMEOUT_S)
    text = out.read_text(errors='replace') if out.exists() else ''
    return {'pid': proc['pid'], 'exit': code, 'code': parse_helper(text, code)}


def run_nb(b, helper, record):
    run = secrets.token_hex(6)
    names = {t: PROFILE_PREFIX + run + '.' + t for t in ('a', 'b')}
    record.update(probe='N-b', sid_a=SID_REDACTED, profiles=sorted(names.values()))
    sids, roots, staged = {}, {}, {}
    transport = job = None
    server_a, server_b = {}, {}
    try:
        for t in ('a', 'b'):
            sids[t], roots[t] = b.create_profile(names[t])
            record.setdefault('probe_roots', []).append(str(roots[t]))
            (roots[t] / 'tmp').mkdir(parents=True, exist_ok=True)
            staged[t] = N0.stage_cli(helper, roots[t] / 'bin')
        transport = PipeTransport(
            create_pipe=lambda name: b.create_pipe(PIPE_PREFIX + name, pipe_grants(sids['a'])),
            close_pipe=b.close_pipe, launch=None, accept=b.accept, client_pid=b.client_pid)
        endpoint = transport.create(PIPE_NAME + run, sids['a'])
        pipe_path = PIPE_PREFIX + PIPE_NAME + run
        aces = parse_dacl(b.read_dacl(endpoint.handle))
        record['dacl'] = [dict(e, sid=SID_REDACTED if e['sid'] == sids['a'] else 'other')
                          for e in aces] if aces is not None else None
        record['dacl_ok'] = dacl_ok(aces, sids['a'])
        job = b.create_job()

        t_a = listen(b, transport, endpoint, server_a, read=True)
        helper_a = child(b, job, sids['a'], staged['a']['path'], pipe_path, roots['a'], 'helper-a')
        t_a.join(TIMEOUT_S)
        pid_a = helper_a.pop('pid')
        record['helper_a'] = helper_a
        record['server_a'] = {'error': server_a.get('error'),
                              'bytes_ok': server_a['bytes'] == TOKEN if 'bytes' in server_a else None,
                              'pid_is_helper': server_a['pid'] == pid_a if 'pid' in server_a else None}
        if server_a.get('conn') is not None:
            b.disconnect(server_a['conn'])

        t_b = listen(b, transport, endpoint, server_b, read=False)
        helper_b = child(b, job, sids['b'], staged['b']['path'], pipe_path, roots['b'], 'helper-b')
        helper_b.pop('pid')
        record['helper_b'] = helper_b
        t_b.join(1)
        record['extra_connections'] = 1 if server_b.get('conn') is not None else 0
    except ProbeStepError as err:
        record['error'] = {'step': err.step, 'code': err.code}
    finally:
        if job is not None:
            cleanup_step(record, 'close_job', lambda: b.close_job(job))
        if transport is not None:
            cleanup_step(record, 'cancel_transport', transport.cancel)
        record['deleted'] = {n: cleanup_step(record, 'delete_profile', lambda n=n: b.delete_profile(n))
                             for n in names.values()}
        if staged:
            record['helper_source_unchanged'] = cleanup_step(
                record, 'source_intact', lambda: all(source_intact(s) for s in staged.values()))
            record['stage_ok'] = cleanup_step(
                record, 'stage_check', lambda: all(s['sha256'] == s['source_sha256'] for s in staged.values()))
    record['verdict'] = classify(record)
    record['root_kept'] = record['verdict'] != PASS
    if not record['root_kept']:
        for root in roots.values():
            shutil.rmtree(str(root), ignore_errors=True)
    return record


class _PipeNative:
    """Pipe calls on top of nd0's reviewed table (profiles, Job, suspended launch)."""

    def __init__(self, base):
        self._base = base

    def __getattr__(self, name):
        return getattr(self._base, name)


def native_bindings():
    """ctypes table, built only on the --run path. Never reached by default mode or tests."""
    import ctypes as C
    from ctypes import wintypes as W

    base = N0.native_bindings()
    kernel32 = C.WinDLL('kernel32', use_last_error=True)
    advapi32 = C.WinDLL('advapi32', use_last_error=True)

    class SECURITY_ATTRIBUTES(C.Structure):
        _fields_ = [('nLength', W.DWORD), ('lpSecurityDescriptor', C.c_void_p),
                    ('bInheritHandle', W.BOOL)]

    CreateNamedPipeW = kernel32.CreateNamedPipeW
    CreateNamedPipeW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD,
                                 C.c_void_p]
    CreateNamedPipeW.restype = W.HANDLE
    ConnectNamedPipe = kernel32.ConnectNamedPipe
    ConnectNamedPipe.argtypes = [W.HANDLE, C.c_void_p]
    ConnectNamedPipe.restype = W.BOOL
    DisconnectNamedPipe = kernel32.DisconnectNamedPipe
    DisconnectNamedPipe.argtypes = [W.HANDLE]
    DisconnectNamedPipe.restype = W.BOOL
    ReadFile = kernel32.ReadFile
    ReadFile.argtypes = [W.HANDLE, C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.c_void_p]
    ReadFile.restype = W.BOOL
    GetNamedPipeClientProcessId = kernel32.GetNamedPipeClientProcessId
    GetNamedPipeClientProcessId.argtypes = [W.HANDLE, C.POINTER(W.ULONG)]
    GetNamedPipeClientProcessId.restype = W.BOOL
    CloseHandle = kernel32.CloseHandle
    CloseHandle.argtypes = [W.HANDLE]
    CloseHandle.restype = W.BOOL
    LocalFree = kernel32.LocalFree
    LocalFree.argtypes = [C.c_void_p]
    LocalFree.restype = C.c_void_p
    ConvertStringSecurityDescriptorToSecurityDescriptorW = \
        advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW
    ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        W.LPCWSTR, W.DWORD, C.POINTER(C.c_void_p), C.POINTER(W.DWORD)]
    ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = W.BOOL
    GetSecurityInfo = advapi32.GetSecurityInfo
    GetSecurityInfo.argtypes = [W.HANDLE, C.c_int, W.DWORD, C.c_void_p, C.c_void_p,
                                C.POINTER(C.c_void_p), C.c_void_p, C.POINTER(C.c_void_p)]
    GetSecurityInfo.restype = W.DWORD
    ConvertSecurityDescriptorToStringSecurityDescriptorW = \
        advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW
    ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
        C.c_void_p, W.DWORD, W.DWORD, C.POINTER(C.c_void_p), C.POINTER(W.DWORD)]
    ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = W.BOOL

    invalid = C.c_void_p(-1).value
    error_pipe_connected = ERROR_PIPE_CONNECTED
    dacl_info, sddl_rev = 4, 1

    class PipeNative(_PipeNative):
        def create_pipe(self, name, grants):
            sd = C.c_void_p()
            if not ConvertStringSecurityDescriptorToSecurityDescriptorW(
                    pipe_sddl(grants), sddl_rev, C.byref(sd), None):
                raise ProbeStepError('SDDL', C.get_last_error())
            try:
                sa = SECURITY_ATTRIBUTES(C.sizeof(SECURITY_ATTRIBUTES), sd, False)
                h = CreateNamedPipeW(name, 3, 0, 1, 512, 512, 0, C.byref(sa))  # duplex, byte, wait
                err = C.get_last_error()
            finally:
                LocalFree(sd)
            if h in (None, 0, invalid):
                raise ProbeStepError('CreateNamedPipeW', err)
            return h

        def accept(self, h):
            if not ConnectNamedPipe(h, None):
                err = C.get_last_error()
                if err != error_pipe_connected:
                    raise ProbeStepError('ConnectNamedPipe', err)
            return h

        def read(self, conn, n):
            buf, got = C.create_string_buffer(n), W.DWORD()
            if not ReadFile(conn, buf, n, C.byref(got), None):
                raise ProbeStepError('ReadFile', C.get_last_error())
            return buf.raw[:got.value]

        def client_pid(self, conn):
            pid = W.ULONG()
            if not GetNamedPipeClientProcessId(conn, C.byref(pid)):
                raise ProbeStepError('GetNamedPipeClientProcessId', C.get_last_error())
            return pid.value

        def disconnect(self, conn):
            DisconnectNamedPipe(conn)

        def read_dacl(self, h):
            dacl, sd = C.c_void_p(), C.c_void_p()
            err = GetSecurityInfo(h, 6, dacl_info, None, None, C.byref(dacl), None, C.byref(sd))
            if err:
                raise ProbeStepError('GetSecurityInfo', err)
            text = C.c_void_p()
            try:
                if not ConvertSecurityDescriptorToStringSecurityDescriptorW(
                        sd, sddl_rev, dacl_info, C.byref(text), None):
                    raise ProbeStepError('ConvertSecurityDescriptor', C.get_last_error())
                return C.wstring_at(text.value)
            finally:
                LocalFree(sd)
                if text.value:
                    LocalFree(text.value)

        def close_pipe(self, h):
            CloseHandle(h)

    return PipeNative(base)


def main(argv=None, *, bindings_factory=None, owner=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--run', action='store_true')
    ap.add_argument('--helper', default=None, help='helper program the owner names')
    ap.add_argument('--helper-sha256', default=None, help='its SHA-256, checked before --run')
    ap.add_argument('--out', default=None, help='JSON record path, outside the probe roots')
    args = ap.parse_args(argv)

    if not args.run:
        for step in plan(args.helper, args.helper_sha256):
            print(step)
        return 0

    supplied = os.environ.get(OWNER_ENV)
    if not supplied:
        print('refused: %s is not set' % OWNER_ENV)
        return 2
    if supplied != (owner or owner_commit)():
        print('refused: %s does not match the commit of %s' % (OWNER_ENV, DOC))
        return 2
    helper = args.helper
    if not helper:
        print('refused: --helper is required (the owner names the helper, section 2.1)')
        return 2
    if helper.lower().endswith(('.cmd', '.bat', '.ps1')) or not Path(helper).is_file():
        print('refused: --helper must be an existing native program, not a shim')
        return 2
    want = (args.helper_sha256 or '').lower()
    if not want or sha256_of(helper) != want:
        print('refused: the helper SHA-256 does not match --helper-sha256')
        return 2

    b = (bindings_factory or native_bindings)()
    record = {'probe': 'N-b', 'doc_commit': supplied, 'helper_sha256': want}
    try:
        run_nb(b, helper, record)
    except Exception as exc:  # recorded as INCONCLUSIVE, never hidden
        record['verdict'] = INCONCLUSIVE
        record['exception'] = type(exc).__name__
    try:
        out = write_record(args.out or os.path.join(os.environ.get('TEMP', '.'), 'archeus-nb-record.json'),
                           record, record.pop('probe_roots', []))
    except ValueError as err:
        print('refused: %s' % err)
        print(json.dumps(record, indent=2))
        return 2
    print(json.dumps({'verdict': record.get('verdict'), 'out': str(out)}))
    return 2 if record.get('verdict') == FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
