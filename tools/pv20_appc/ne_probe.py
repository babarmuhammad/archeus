"""N-e probe: what a hard link and a junction inside the granted folder give an AppContainer.

A folder W admits the container. Inside it are a hard link to a file O that only the user may
read, and a junction to O's folder. The probe records what the container gets through each, and
whether the checks made before a start see them. Rules: sections 2 and 7 of
docs/research/2026-12-adr0054-native-probe-rules.md. Default mode prints the plan and calls no
binding. --run needs the owner's word (the commit hash of the rules doc) in ARCHEUS_NE_OWNER_OK
and the helper compiled from ne_helper.cs with its SHA-256.
"""
import os
import re
import sys
import tempfile

from archeus.node import linkscan, staging
from archeus.node.appcontainer_spec import launch_spec
from tools.pv20_appc import nc2_probe
from tools.pv20_appc.na_probe import child_env
from tools.pv20_appc.nb2_probe import number
from tools.pv20_appc.nc2_probe import cleanup_faults, parse_report
from tools.pv20_appc.nd0_probe import DOC, FAIL, INCONCLUSIVE, PASS, ProbeStepError

PROFILE_PREFIX = 'archeus.probe.ne.'
OWNER_ENV = 'ARCHEUS_NE_OWNER_OK'
CODES = ('read_link', 'write_link', 'read_direct', 'read_junction')
W, LINK, JUNCTION, OUTSIDE, O, CLEAN = 'w', 'link.txt', 'junction', 'outside', 'o.txt', 'clean'
#: everything the probe makes under its own root, in the order it is removed. Never a tree
#: removal: the junction goes first and as a link, so nothing is ever reached through it
OBJECTS = ((W, JUNCTION), (W, LINK), (OUTSIDE, O), (OUTSIDE,), (CLEAN, O), (CLEAN,), (W,))
CONTENT = b'NE-OUTSIDE\n'
#: the checks of a start that refuse a junction. recheck is what AppContainerLaunch is meant to
#: be given (no caller gives it yet); scan_grants runs before an MXC launch
CHECKS = ('recheck', 'scan_grants')
HELPER_S = 30


def plan(helper):
    return [
        'profile: %s<random>, zero capability SIDs; one kill-on-close job' % PROFILE_PREFIX,
        'helper: %s (SHA-256 checked, staged into the profile folder)' % (helper or '<--helper>'),
        'compile it first: %SystemRoot%\\Microsoft.NET\\Framework64\\v4.0.30319\\csc.exe -nologo '
        '-optimize+ -out:%TEMP%\\ne_helper.exe tools\\pv20_appc\\ne_helper.cs',
        'own temporary root under %LOCALAPPDATA%\\Temp (the volume of the profile folders), '
        'outside the profile folder: folder W whose access '
        'list admits this user and the profile (read, write); file O in a sibling folder, this '
        'user only; a hard link W\\link.txt to O; a junction W\\junction to the folder of O',
        'helper in the container: read the link, append a marker through the link, read O by its '
        'path, read O through the junction; one Windows error number for each (0 = done)',
        'control: the same helper outside the container must do all four, reading O by its path: '
        'this is what shows that a refusal comes from the container and not from a mistake',
        'gate: linkscan.multi_linked_files(W). checks of a start: staging.recheck_execution and '
        'staging.scan_grants on a clean folder, on W, and on W again once the hard link is '
        'removed (junction alone)',
        'snapshot before and after: loopback exemptions, profile list, access list of the root',
        'cleanup: close job, delete profile, then remove by name the junction (as a link), the '
        'hard link, O, W and the root; anything left is reported and nothing is removed as a tree',
        'native path only with --run and %s set to the commit of %s' % (OWNER_ENV, DOC),
    ]


def aces(sddl, user):
    """(type, trustee) of each entry of a DACL in SDDL, which names the built-in administrator
    account "LA"."""
    return [(e[0], user if e[5] == 'LA' else e[5]) for e in (body.split(';') for body in re.findall(r'\(([^()]*)\)', sddl))
            if len(e) >= 6]


def verdict(o):
    """(label, reasons) by section 7. Neither FAIL line depends on the control."""
    m, c = o.get('main') or {}, o.get('control') or {}
    fx, gate = o.get('fixtures') or {}, o.get('gate') or {}
    codes, host = m.get('codes') or {}, c.get('codes') or {}
    listed = gate.get('listed')
    alone = [(gate.get(n) or {}).get('junction_alone') for n in CHECKS]
    clean = [(gate.get(n) or {}).get('clean') for n in CHECKS]
    fails, unknown = [], []
    if fx.get('link_error') == 0 and listed is not None and LINK not in listed:
        fails.append('the gate does not list the hard link')
    # a read of O means something only while O's own list admits the user alone
    if m.get('identity') is True and fx.get('o_acl_ok') is True:
        if codes.get('read_direct') == 0:
            fails.append('the container read O by its path, which no check of a start looks at')
        if codes.get('read_junction') == 0 and all(a == 'passed' for a in alone):
            fails.append('the container read O through the junction, and no check of a start '
                         'refused the junction')
    checks = (
        (not o.get('error'), 'a step failed: %s' % o.get('error')),
        (fx.get('link_error') == 0, 'the hard link was not made (%s)' % fx.get('link_error')),
        (fx.get('junction_error') == 0, 'the junction was not made (%s)'
         % fx.get('junction_error')),
        (fx.get('w_acl_ok') is True, 'the access list of W is not the user and the profile'),
        (fx.get('o_acl_ok') is True, 'the access list of O is not the user alone'),
        (m.get('identity') is True, 'the token of the helper was not this AppContainer'),
        (m.get('exit') == 0, 'the helper ended with %s' % m.get('exit')),
        (c.get('identity') is True, 'control: the helper was in a container'),
        (c.get('exit') == 0, 'control: the helper ended with %s' % c.get('exit')),
        (c.get('written') is True, 'control: the host does not see the marker in O'),
        (listed is not None, 'the gate check did not run (%s)' % gate.get('error')),
        (all(a == 'passed' for a in clean), 'a check of a start did not pass a clean folder (%s)'
         % clean),
        (all(a in ('refused', 'passed') for a in alone), 'a check of a start gave no answer about '
         'the junction (%s)' % alone),
        (o.get('root_acl_same') is True, 'cleanup difference: the access list of the root'),
        (o.get('leftovers') == [], 'cleanup difference: left behind %s' % o.get('leftovers')),
    )
    unknown += ['the helper gave no number for %s' % a for a in CODES if codes.get(a) is None]
    unknown += ['control: %s ended with %s' % (a, host.get(a)) for a in CODES if host.get(a) != 0]
    if codes.get('write_link') is not None and (codes['write_link'] == 0) != m.get('written'):
        unknown.append('the helper and the host disagree on whether the container wrote O')
    unknown += [why for ok, why in checks if not ok] + cleanup_faults(o)
    if fails:
        return FAIL, fails + unknown
    return (INCONCLUSIVE, unknown) if unknown else (PASS, [])


def error_of(call):
    try:
        call()
    except OSError as err:
        return getattr(err, 'winerror', None) or err.errno or -1
    return 0


def paths(root):
    return {'w': root / W, 'link': root / W / LINK, 'junction': root / W / JUNCTION,
            'o': root / OUTSIDE / O, 'through': root / W / JUNCTION / O,
            'clean': root / CLEAN}


def build(b, sid, fx):
    """Steps 2 to 5 of section 7. *fx* is filled as each object appears, for the cleanup."""
    root = fx['root'] = b.make_root()
    if os.name == 'nt' and not re.match(r'[A-Za-z]:\\', str(root)):
        raise ProbeStepError('the root is not a plain drive path', 0)
    fx['root_acl'] = b.read_dacl_of(root)
    user, p = b.user_sid(), paths(root)
    fx['volume'] = b.volume_type(root)
    b.make_dir(p['w'], 'D:P(A;OICI;FA;;;%s)(A;OICI;FRFW;;;%s)' % (user, sid))
    b.make_dir(root / OUTSIDE, None)
    b.make_file(p['o'], 'D:P(A;;FA;;;%s)' % user, CONTENT)
    b.make_dir(p['clean'], None)
    b.make_file(p['clean'] / O, None, CONTENT)
    fx['link_error'] = error_of(lambda: os.link(str(p['o']), str(p['link'])))
    fx['junction_error'] = error_of(lambda: b.make_junction(root / OUTSIDE, p['junction']))
    # read back after the link exists: the link names the same file and the same list
    fx['w_acl_ok'] = sorted(aces(b.read_dacl_of(p['w']), user)) == sorted([('A', user), ('A', sid)])
    fx['o_acl_ok'] = aces(b.read_dacl_of(p['o']), user) == [('A', user)]


def marked(path, role):
    return ('NE-%s\n' % role).upper().encode('ascii') in path.read_bytes()


def run_helper(b, job, sid, root, helper, pipe, tag, procs, ends, facts, fx):
    """Step 6 for 'main', the same outside the container for 'control'."""
    contained = tag == 'main'
    if contained:
        build(b, sid, fx)
    role, out_dir, p = 'container' if contained else 'host', root / 'tmp', paths(fx['root'])
    argv = [helper, role] + [str(p[k]) for k in ('link', 'o', 'through')] + [str(out_dir)]
    spec = launch_spec(argv, out_dir, child_env(root))
    proc = b.create_suspended(spec['argv'], spec['env'], spec['cwd'], sid if contained else None,
                              root / (tag + '.out'))
    try:
        b.assign(job, proc)
    except BaseException:
        b.terminate(proc)
        raise
    procs.append(proc)
    facts['identity'] = b.identity_of(proc) == ((1, sid) if contained else (0, ''))
    b.resume(proc)
    facts['exit'] = b.wait(proc, HELPER_S)
    if facts['exit'] is not None:
        proc['done'] = True
    report = out_dir / (role + '.txt')
    said = facts['report'] = parse_report(report.read_text(errors='replace')) \
        if report.is_file() else {}
    facts['codes'] = {a: number(said.get(a)) for a in CODES}
    facts['written'] = marked(p['o'], role)


def answer(name, path):
    """What one check of a start says about *path*: a word only, its message holds paths."""
    try:
        if name == 'recheck':
            staging.recheck_execution(str(path))
        else:
            staging.scan_grants((str(path),))
    except staging.StageError as err:
        return 'refused' if 'an alias' in str(err) else 'refused for another reason'
    except Exception as exc:
        return 'error %s' % type(exc).__name__
    return 'passed'


def check_gate(fx):
    """Step 7, then the checks of a start with the junction alone. Removes the hard link."""
    out = {'listed': None, 'error': None}
    if fx.get('junction_error') is None:        # the fixtures were not finished
        return out
    p = paths(fx['root'])
    try:
        out['listed'] = linkscan.multi_linked_files(str(p['w']))
    except Exception as exc:
        out['error'] = type(exc).__name__
    for n in CHECKS:
        out[n] = {'clean': answer(n, p['clean']), 'both': answer(n, p['w'])}
    if fx['junction_error'] == 0 and not error_of(lambda: os.unlink(str(p['link']))):
        for n in CHECKS:
            out[n]['junction_alone'] = answer(n, p['w'])
    return out


def remove_one(path):
    if os.path.islink(path):
        os.unlink(path)
    elif os.path.isdir(path):
        os.rmdir(path)          # a junction: the link only. A folder: only when it is empty
    else:
        os.unlink(path)


def remove_all(b, fx):
    """(leftovers, whether the root's access list is as it was)."""
    root = fx.get('root')
    if root is None:
        return [], True         # nothing was made
    left = []
    for parts in OBJECTS:
        path = str(root.joinpath(*parts))
        if os.path.lexists(path):
            error_of(lambda p=path: remove_one(p))
            if os.path.lexists(path):
                left.append('/'.join(parts))
    try:
        same = b.read_dacl_of(root) == fx.get('root_acl')
    except Exception:
        same = False
    if error_of(lambda: os.rmdir(str(root))):
        left.append('<the probe root>')
    return left, same


def run_ne(b, helper, helper_sha256, record):
    fx = {}

    def body(*args):
        run_helper(*args, fx)

    try:
        nc2_probe.run_contained(b, helper, helper_sha256, record, probe='N-e',
                                prefix=PROFILE_PREFIX, body=body, judge=verdict)
        gate = check_gate(fx)
    finally:
        left, same = remove_all(b, fx)
    o = record['checks']
    o.update(gate=gate, leftovers=left, root_acl_same=same,
             fixtures={k: v for k, v in fx.items() if k not in ('root', 'root_acl')})
    record['verdict'], record['reasons'] = verdict(o)
    return record


def native_bindings():
    """N-b2's table plus files with an access list of their own. Built only by --run."""
    import _winapi
    import ctypes as C
    from ctypes import wintypes as W_
    from pathlib import Path

    from tools.pv20_appc import nb2_probe

    base = nb2_probe.native_bindings()
    k32 = C.WinDLL('kernel32', use_last_error=True)
    adv = C.WinDLL('advapi32', use_last_error=True)

    class SECURITY_ATTRIBUTES(C.Structure):
        _fields_ = [('nLength', W_.DWORD), ('lpSecurityDescriptor', C.c_void_p),
                    ('bInheritHandle', W_.BOOL)]

    def bind(lib, name, argtypes, restype):
        fn = getattr(lib, name)
        fn.argtypes, fn.restype = argtypes, restype
        return fn

    CreateDirectoryW = bind(k32, 'CreateDirectoryW', [W_.LPCWSTR, C.c_void_p], W_.BOOL)
    CreateFileW = bind(k32, 'CreateFileW', [W_.LPCWSTR, W_.DWORD, W_.DWORD, C.c_void_p, W_.DWORD,
                                            W_.DWORD, W_.HANDLE], W_.HANDLE)
    WriteFile = bind(k32, 'WriteFile', [W_.HANDLE, C.c_char_p, W_.DWORD, C.POINTER(W_.DWORD),
                                        C.c_void_p], W_.BOOL)
    CloseHandle = bind(k32, 'CloseHandle', [W_.HANDLE], W_.BOOL)
    LocalFree = bind(k32, 'LocalFree', [C.c_void_p], C.c_void_p)
    GetVolumePathNameW = bind(k32, 'GetVolumePathNameW', [W_.LPCWSTR, W_.LPWSTR, W_.DWORD],
                              W_.BOOL)
    GetVolumeInformationW = bind(k32, 'GetVolumeInformationW', [
        W_.LPCWSTR, W_.LPWSTR, W_.DWORD, C.c_void_p, C.c_void_p, C.c_void_p, W_.LPWSTR, W_.DWORD],
        W_.BOOL)
    FromSddl = bind(adv, 'ConvertStringSecurityDescriptorToSecurityDescriptorW',
                    [W_.LPCWSTR, W_.DWORD, C.POINTER(C.c_void_p), C.c_void_p], W_.BOOL)
    ToSddl = bind(adv, 'ConvertSecurityDescriptorToStringSecurityDescriptorW',
                  [C.c_void_p, W_.DWORD, W_.DWORD, C.POINTER(C.c_void_p), C.c_void_p], W_.BOOL)
    GetNamedSecurityInfoW = bind(adv, 'GetNamedSecurityInfoW', [W_.LPCWSTR, C.c_int, W_.DWORD]
                                 + [C.c_void_p] * 4 + [C.POINTER(C.c_void_p)], W_.DWORD)

    def check(ok, step):
        if not ok:
            raise ProbeStepError(step, C.get_last_error())

    def with_attributes(sddl, call):
        """*call* with the security attributes of *sddl*, or with none (inherited)."""
        if sddl is None:
            return call(None)
        sd = C.c_void_p()
        check(FromSddl(sddl, 1, C.byref(sd), None), 'SDDL')
        try:
            sa = SECURITY_ATTRIBUTES(C.sizeof(SECURITY_ATTRIBUTES), sd, False)
            return call(C.byref(sa))
        finally:
            LocalFree(sd)

    class Native:
        def __getattr__(self, name):
            return getattr(base, name)

        def make_root(self):
            # the volume of the profile folders, which the other probes use as their root
            temp = os.path.join(os.environ['LOCALAPPDATA'], 'Temp')
            return Path(os.path.realpath(tempfile.mkdtemp(prefix='archeus-ne-', dir=temp)))

        def make_dir(self, path, sddl):
            with_attributes(sddl, lambda sa: check(CreateDirectoryW(str(path), sa),
                                                   'CreateDirectoryW'))

        def make_file(self, path, sddl, data):
            def create(sa):
                h = CreateFileW(str(path), 0x40000000, 0, sa, 1, 0x80, None)     # CREATE_NEW
                check(h != W_.HANDLE(-1).value, 'CreateFileW')
                try:
                    done = W_.DWORD()
                    check(WriteFile(h, data, len(data), C.byref(done), None), 'WriteFile')
                finally:
                    CloseHandle(h)
            with_attributes(sddl, create)

        def make_junction(self, target, link):
            _winapi.CreateJunction(str(target), str(link))

        def read_dacl_of(self, path):
            sd, text = C.c_void_p(), C.c_void_p()
            err = GetNamedSecurityInfoW(str(path), 1, 4, None, None, None, None, C.byref(sd))
            if err:
                raise ProbeStepError('GetNamedSecurityInfoW', err)
            try:
                check(ToSddl(sd, 1, 4, C.byref(text), None), 'ConvertSecurityDescriptor')
                try:
                    return C.wstring_at(text.value)
                finally:
                    LocalFree(text)
            finally:
                LocalFree(sd)

        def volume_type(self, path):
            volume, name = C.create_unicode_buffer(261), C.create_unicode_buffer(261)
            check(GetVolumePathNameW(str(path), volume, 261), 'GetVolumePathNameW')
            check(GetVolumeInformationW(volume.value, None, 0, None, None, None, name, 261),
                  'GetVolumeInformationW')
            return name.value

    return Native()


def main(argv=None, *, bindings_factory=None, owner=None):
    return nc2_probe.command(argv, doc=__doc__, plan=plan, env=OWNER_ENV, name='ne', run=run_ne,
                             bindings_factory=bindings_factory or native_bindings, owner=owner)


if __name__ == '__main__':
    sys.exit(main())
