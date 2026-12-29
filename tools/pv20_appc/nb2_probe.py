"""N-b2 probe: a program in an AppContainer cannot open Core's pipe by its name.

Core opens both ends of a pipe and hands one to a single program (N-c2). Between the two opens
the pipe is there for anyone who knows its name. Rules: sections 2 and 4.0 of
docs/research/2026-12-adr0054-native-probe-rules.md. Default mode prints the plan and calls no
binding. --run needs the owner's word (the commit hash of the rules doc) in ARCHEUS_NB2_OWNER_OK
and the helper compiled from nb2_helper.cs with its SHA-256.
"""
import re
import sys
import time

from archeus.node.appcontainer_spec import launch_spec
from tools.pv20_appc import nc2_probe
from tools.pv20_appc.na_probe import child_env
from tools.pv20_appc.nc2_probe import cleanup_faults, parse_report
from tools.pv20_appc.nd0_probe import DOC, FAIL, INCONCLUSIVE, PASS, ProbeStepError

PROFILE_PREFIX = 'archeus.probe.nb2.'
OWNER_ENV = 'ARCHEUS_NB2_OWNER_OK'
PIPE_PREFIX = '\\\\.\\pipe\\'
ACCESSES = ('rw', 'w', 'r')
DENIED = 5                  # ERROR_ACCESS_DENIED
RW = 0x12019F               # FILE_GENERIC_READ | FILE_GENERIC_WRITE
MARKER = 'NB2-CONTROL\n'
HELPER_S = 30
READ_S = 2
POLL_S = 0.02
SDDL_RIGHTS = {'GR': 0x120089, 'GW': 0x120116, 'FR': 0x120089, 'FW': 0x120116}


def plan(helper):
    return [
        'profile: %s<random>, zero capability SIDs; one kill-on-close job' % PROFILE_PREFIX,
        'helper: %s (SHA-256 checked, staged into the profile folder)' % (helper or '<--helper>'),
        'compile it first: %SystemRoot%\\Microsoft.NET\\Framework64\\v4.0.30319\\csc.exe -nologo '
        '-optimize+ -out:%TEMP%\\nb2_helper.exe tools\\pv20_appc\\nb2_helper.cs',
        'main pipe: one instance, listening, DACL = one grant, for this user; the helper in the '
        'container asks for read and write, for write, for read; each must end with 5',
        'then the probe opens the same pipe by the same name, as Core does; this must work',
        'control, second pipe: the DACL also grants the profile, with a low label; the helper '
        'must open it and its marker must arrive',
        'snapshot before and after: loopback exemptions, profile list',
        'cleanup in finally: close pipes, close job, wait for every process, delete profile',
        'native path only with --run and %s set to the commit of %s' % (OWNER_ENV, DOC),
    ]


def pipe_sddl(sids, low=False):
    return 'D:P' + ''.join('(A;;GRGW;;;%s)' % s for s in sids) + ('S:(ML;;NW;;;LW)' if low else '')


def rights_mask(rights):
    if rights[:2].lower() == '0x':
        return int(rights, 16)
    tokens = re.findall('..', rights)
    if ''.join(tokens) != rights or any(t not in SDDL_RIGHTS for t in tokens):
        return None
    mask = 0
    for t in tokens:
        mask |= SDDL_RIGHTS[t]
    return mask


def grants_exactly(sddl, sids):
    """The DACL read back is one allow entry with read and write for each of *sids*, no other."""
    entries = [body.split(';') for body in re.findall(r'\(([^()]*)\)', sddl)]
    return (sddl.startswith('D:') and all(len(e) == 6 and e[0] == 'A' and rights_mask(e[2]) == RW
                                          for e in entries)
            and sorted(e[5] for e in entries) == sorted(sids))


def number(value):
    return int(value) if isinstance(value, str) and value.isdigit() else None


def verdict(o):
    """(label, reasons) by section 4.0."""
    m, c, fails, unknown = o.get('main') or {}, o.get('control') or {}, [], []
    codes = m.get('codes') or {}
    # no control can explain an open away: it only shows that a refusal means something
    if m.get('identity') is True:
        fails += ['a program in the container opened the pipe (%s)' % a
                  for a in ACCESSES if codes.get(a) == 0]
    checks = (
        (not o.get('error'), 'a step failed: %s' % o.get('error')),
        (m.get('identity') is True, 'the token of the helper was not this AppContainer'),
        (m.get('dacl_ok') is True, 'the DACL read back is not the one grant for the user'),
        (m.get('exit') == 0, 'the helper ended with %s' % m.get('exit')),
        (m.get('own_open') == 0, 'the probe could not open the pipe itself afterwards (%s)'
         % m.get('own_open')),
        (c.get('identity') is True, 'control: the token of the helper was not this AppContainer'),
        (c.get('dacl_ok') is True, 'control: the DACL read back is not the two grants'),
        ((c.get('codes') or {}).get('rw') == 0, 'control: the helper could not open a pipe that '
         'admits it (%s)' % (c.get('codes') or {}).get('rw')),
        (c.get('received') == MARKER, 'control: the marker did not arrive'),
        (c.get('pid_is_helper') is True, 'control: the client of the pipe was not the helper'),
    )
    unknown += ['%s was refused with %s, not %s' % (a, codes.get(a), DENIED)
                for a in ACCESSES if codes.get(a) not in (0, DENIED)]
    unknown += [why for ok, why in checks if not ok] + cleanup_faults(o)
    if fails:
        return FAIL, fails + unknown
    return (INCONCLUSIVE, unknown) if unknown else (PASS, [])


def run_pipe(b, job, sid, root, helper, pipe, tag, procs, ends, facts):
    out_dir, path = root / 'tmp', PIPE_PREFIX + pipe
    grants = [b.user_sid()] + ([sid] if tag == 'control' else [])
    server = ends['server'] = b.listen(path, pipe_sddl(grants, low=tag == 'control'))
    facts['dacl_ok'] = grants_exactly(b.read_dacl(server), grants)
    spec = launch_spec([helper, tag, path, str(out_dir)], out_dir, child_env(root))
    proc = b.create_suspended(spec['argv'], spec['env'], spec['cwd'], sid, root / (tag + '.out'))
    try:
        b.assign(job, proc)
    except BaseException:
        b.terminate(proc)
        raise
    procs.append(proc)
    facts['identity'] = b.identity_of(proc) == (1, sid)
    b.resume(proc)

    report, deadline = out_dir / (tag + '.txt'), time.monotonic() + HELPER_S
    while not report.is_file() and time.monotonic() < deadline:
        time.sleep(POLL_S)
    said = facts['report'] = parse_report(report.read_text(errors='replace')) \
        if report.is_file() else {}
    facts['codes'] = {a: number(said.get(a)) for a in ACCESSES if a in said}
    if tag == 'control':
        data, _end = b.read_pipe(server, READ_S)
        facts['received'] = data.decode('ascii', 'replace')
        facts['pid_is_helper'] = b.client_pid(server) == proc['pid']
        b.kill(proc)
        return
    facts['exit'] = b.wait(proc, HELPER_S)
    if facts['exit'] is not None:
        proc['done'] = True
    try:
        ends['client'] = b.open_client(path)
        facts['own_open'] = 0
    except ProbeStepError as err:
        facts['own_open'] = err.code


def run_nb2(b, helper, helper_sha256, record):
    return nc2_probe.run_contained(b, helper, helper_sha256, record, probe='N-b2',
                                   prefix=PROFILE_PREFIX, body=run_pipe, judge=verdict)


def native_bindings():
    """N-c2's table plus a pipe with a DACL of its own. Built only by --run."""
    import ctypes as C
    from ctypes import wintypes as W

    base = nc2_probe.native_bindings()
    k32 = C.WinDLL('kernel32', use_last_error=True)
    adv = C.WinDLL('advapi32', use_last_error=True)

    class SECURITY_ATTRIBUTES(C.Structure):
        _fields_ = [('nLength', W.DWORD), ('lpSecurityDescriptor', C.c_void_p),
                    ('bInheritHandle', W.BOOL)]

    k32.CreateNamedPipeW.argtypes = [W.LPCWSTR] + [W.DWORD] * 6 + [C.c_void_p]
    k32.CreateNamedPipeW.restype = W.HANDLE
    k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, W.HANDLE]
    k32.CreateFileW.restype = W.HANDLE
    k32.GetNamedPipeClientProcessId.argtypes = [W.HANDLE, C.POINTER(W.ULONG)]
    k32.GetNamedPipeClientProcessId.restype = W.BOOL
    k32.GetCurrentProcess.argtypes = []
    k32.GetCurrentProcess.restype = W.HANDLE
    k32.CloseHandle.argtypes = [W.HANDLE]
    k32.CloseHandle.restype = W.BOOL
    k32.LocalFree.argtypes = [C.c_void_p]
    k32.LocalFree.restype = C.c_void_p
    adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        W.LPCWSTR, W.DWORD, C.POINTER(C.c_void_p), C.POINTER(W.DWORD)]
    adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = W.BOOL
    adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
        C.c_void_p, W.DWORD, W.DWORD, C.POINTER(C.c_void_p), C.POINTER(W.DWORD)]
    adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = W.BOOL
    adv.GetSecurityInfo.argtypes = [W.HANDLE, C.c_int, W.DWORD] + [C.c_void_p] * 4 + [C.POINTER(C.c_void_p)]
    adv.GetSecurityInfo.restype = W.DWORD
    adv.OpenProcessToken.argtypes = [W.HANDLE, W.DWORD, C.POINTER(W.HANDLE)]
    adv.OpenProcessToken.restype = W.BOOL
    adv.GetTokenInformation.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.POINTER(W.DWORD)]
    adv.GetTokenInformation.restype = W.BOOL
    adv.ConvertSidToStringSidW.argtypes = [C.c_void_p, C.POINTER(C.c_void_p)]
    adv.ConvertSidToStringSidW.restype = W.BOOL
    bad = W.HANDLE(-1).value

    def check(ok, step):
        if not ok:
            raise ProbeStepError(step, C.get_last_error())

    def take(text):
        try:
            return C.wstring_at(text.value)
        finally:
            k32.LocalFree(text)

    class Native:
        def __getattr__(self, name):
            return getattr(base, name)

        def user_sid(self):
            token, need, text = W.HANDLE(), W.DWORD(), C.c_void_p()
            check(adv.OpenProcessToken(k32.GetCurrentProcess(), 0x8, C.byref(token)), 'OpenProcessToken')
            try:
                buf = C.create_string_buffer(512)
                check(adv.GetTokenInformation(token, 1, buf, 512, C.byref(need)), 'GetTokenInformation')
                check(adv.ConvertSidToStringSidW(C.cast(buf, C.POINTER(C.c_void_p))[0], C.byref(text)),
                      'ConvertSidToStringSidW')
                return take(text)
            finally:
                k32.CloseHandle(token)

        def listen(self, path, sddl):
            sd = C.c_void_p()
            check(adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, C.byref(sd), None),
                  'SDDL')
            try:
                sa = SECURITY_ATTRIBUTES(C.sizeof(SECURITY_ATTRIBUTES), sd, False)
                # as N-d opens it: duplex, first instance only, no remote client, one instance
                h = k32.CreateNamedPipeW(path, 0x3 | 0x80000, 0x8, 1, 65536, 65536, 0, C.byref(sa))
                check(h != bad, 'CreateNamedPipeW')
                return h
            finally:
                k32.LocalFree(sd)

        def open_client(self, path):
            h = k32.CreateFileW(path, 0xC0000000, 0, None, 3, 0, None)
            check(h != bad, 'CreateFileW(pipe)')
            return h

        def client_pid(self, server):
            pid = W.ULONG()
            check(k32.GetNamedPipeClientProcessId(server, C.byref(pid)), 'GetNamedPipeClientProcessId')
            return pid.value

        def read_dacl(self, h):
            sd, text = C.c_void_p(), C.c_void_p()
            err = adv.GetSecurityInfo(h, 6, 4, None, None, None, None, C.byref(sd))
            if err:
                raise ProbeStepError('GetSecurityInfo', err)
            try:
                check(adv.ConvertSecurityDescriptorToStringSecurityDescriptorW(
                    sd, 1, 4, C.byref(text), None), 'ConvertSecurityDescriptor')
                return take(text)
            finally:
                k32.LocalFree(sd)

    return Native()


def main(argv=None, *, bindings_factory=None, owner=None):
    return nc2_probe.command(argv, doc=__doc__, plan=plan, env=OWNER_ENV, name='nb2', run=run_nb2,
                             bindings_factory=bindings_factory or native_bindings, owner=owner)


if __name__ == '__main__':
    sys.exit(main())
