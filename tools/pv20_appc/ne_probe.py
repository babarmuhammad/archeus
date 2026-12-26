"""N-e probe: what a hard link and a junction inside the granted folder give an AppContainer.

A folder W admits the container. Inside it are a hard link to a file O that only the user may
read, and a junction to O's folder. The probe records what the container gets through each, and
whether the checks made before a start see them. Rules: sections 2 and 7 of
docs/research/2026-12-adr0054-native-probe-rules.md. Default mode prints the plan and calls no
binding. --run needs the owner's word (the commit hash of the rules doc) in ARCHEUS_NE_OWNER_OK
and the helper compiled from ne_helper.cs with its SHA-256. --self-check tries the file calls
alone, without a container; it too creates access entries, so ask the owner first.
"""
import os
import re
import shutil
import sys
import tempfile
import time

from archeus.node import linkscan, staging
from archeus.node.appcontainer_spec import launch_spec
from tools.pv20_appc import nc2_probe
from tools.pv20_appc.na_probe import child_env
from tools.pv20_appc.nb2_probe import number, rights_mask
from tools.pv20_appc.nc2_probe import cleanup_faults, parse_report
from tools.pv20_appc.nd0_probe import DOC, FAIL, INCONCLUSIVE, PASS, ProbeStepError, sha256_of

PROFILE_PREFIX = 'archeus.probe.ne.'
OWNER_ENV = 'ARCHEUS_NE_OWNER_OK'
CODES = ('read_link', 'write_link', 'read_direct', 'read_junction', 'read_own', 'write_own')
W, LINK, JUNCTION, OUTSIDE, O, CLEAN = 'w', 'link.txt', 'junction', 'outside', 'o.txt', 'clean'
#: a plain file of W: without it, refusals at O would not show that the container reached W
OWN = 'own.txt'
#: everything the probe makes under its own root, in the order it is removed. Never a tree
#: removal: the junction goes first and as a link, so nothing is ever reached through it
OBJECTS = ((W, JUNCTION), (W, LINK), (OUTSIDE, O), (OUTSIDE,), (CLEAN, O), (CLEAN,), (W, OWN),
           (W,))
CONTENT = b'NE-OUTSIDE\n'
#: the checks of a start that refuse a junction. recheck is what AppContainerLaunch is meant to
#: be given (no caller gives it yet) and the one that counts; scan_grants runs before an MXC
#: launch and is only recorded
CHECKS = ('recheck', 'scan_grants')
HELPER_S = 30
#: the control alone is started again, and only when the first one did not end
CONTROL_TRIES, ENDED_S = 2, 5
#: another program (a virus scanner) may hold a file for a moment
REMOVE_TRIES, REMOVE_WAIT_S = 5, 0.5
#: so that the control does not depend on how Windows treats integrity for an AppContainer.
#: O has no label
W_LABEL = 'S:(ML;OICI;NW;;;LW)'
FULL, READ_WRITE = 0x1F01FF, 0x12019F
#: a package SID no profile has, for --self-check
SELF_CHECK_SID = 'S-1-15-2-1-2-3-4-5-6-7'


def w_sddl(user, sid):
    return 'D:P(A;OICI;FA;;;%s)(A;OICI;FRFW;;;%s)%s' % (user, sid, W_LABEL)


def o_sddl(user):
    return 'D:P(A;;FA;;;%s)' % user


def plan(helper):
    return [
        'profile: %s<random>, zero capability SIDs; one kill-on-close job' % PROFILE_PREFIX,
        'helper: %s (SHA-256 checked, staged into the profile folder)' % (helper or '<--helper>'),
        'compile it first: %SystemRoot%\\Microsoft.NET\\Framework64\\v4.0.30319\\csc.exe -nologo '
        '-optimize+ -out:%TEMP%\\ne_helper.exe tools\\pv20_appc\\ne_helper.cs',
        'the probe lowers itself to below-normal priority first; its programs inherit it',
        'own temporary root under %LOCALAPPDATA%\\Temp (the volume of the profile folders), '
        'outside the profile folder: folder W whose access '
        'list admits this user and the profile (read, write), with a low label; a plain file '
        'W\\own.txt; file O in a sibling folder, this user only; a hard link W\\link.txt to O; '
        'a junction W\\junction to the folder of O',
        'helper in the container: read the link, append a marker through the link, read O by its '
        'path, read O through the junction, read and append W\\own.txt; one Windows error number '
        'for each (0 = done)',
        'control: the same helper outside the container must do all six, reading O by its path: '
        'this is what shows that a refusal comes from the container and not from a mistake. It '
        'runs from a temporary folder and a job of its own; if it does not end in %d s, its state '
        'is recorded, it is ended and it alone is started one more time' % HELPER_S,
        'gate: linkscan.multi_linked_files(W). checks of a start: staging.recheck_execution and '
        'staging.scan_grants on a clean folder, on W, and on W again once the hard link is '
        'removed (junction alone)',
        'snapshot before and after: loopback exemptions, profile list, access list of the root',
        'cleanup: close job, delete profile, then remove by name the junction (as a link), the '
        'hard link, O, W and the root; anything left is reported. Only the temporary folder of '
        'the control, where nothing makes a link, is removed as a tree',
        'native path only with --run and %s set to the commit of %s' % (OWNER_ENV, DOC),
        '--self-check, apart from the run and after asking the owner: the folders, files and '
        'access lists alone, read back and removed; no profile, job, process, link or junction',
    ]


def access(sddl, user):
    """(protected, entries of the DACL, entries of the label) of a read-back. SDDL names the
    built-in administrator account "LA"."""
    dacl, _, label = sddl.partition('S:')

    def entries(part):
        found = []
        for body in re.findall(r'\(([^()]*)\)', part):
            e = body.split(';')
            if len(e) == 6:
                rights = FULL if e[2] == 'FA' else rights_mask(e[2])
                found.append((e[0], e[1], e[2] if e[0] == 'ML' else rights,
                              user if e[5] == 'LA' else e[5]))
        return sorted(found, key=str)

    return 'P' in dacl.split('(')[0][2:], entries(dacl), entries(label)


def expected(flags, user, sid=None, label=False, protected=True):
    """What access() must say of a list that admits *user*, and *sid* to read and write."""
    entries = [('A', flags, FULL, user)] + ([('A', flags, READ_WRITE, sid)] if sid else [])
    return protected, sorted(entries, key=str), [('ML', flags, 'NW', 'LW')] if label else []


def answer_of(gate, name, key):
    return (gate.get(name) or {}).get(key)


def junction_is_fail(codes, gate):
    """The junction rule. scan_grants does not excuse: an AppContainer launch does not use it."""
    return codes.get('read_junction') == 0 and answer_of(gate, 'recheck', 'junction_alone') == 'passed'


def direct_read_is_fail(codes):
    """The direct read rule."""
    return codes.get('read_direct') == 0


def verdict(o):
    """(label, reasons) by section 7. No FAIL line depends on the control."""
    m, c = o.get('main') or {}, o.get('control') or {}
    fx, gate = o.get('fixtures') or {}, o.get('gate') or {}
    codes, host = m.get('codes') or {}, c.get('codes') or {}
    listed = gate.get('listed')
    clean = answer_of(gate, 'recheck', 'clean')
    alone = answer_of(gate, 'recheck', 'junction_alone')
    read = o.get('snapshot_read') or {}
    fails, unknown = [], []
    if (fx.get('link_error') == 0 and gate.get('link_intact') is True and listed is not None
            and LINK not in listed):
        fails.append('the gate does not list the hard link')
    # a read of O means something only while O's own list admits the user alone
    if m.get('identity') is True and fx.get('o_acl_ok') is True:
        if direct_read_is_fail(codes):
            fails.append('the container read O by its path, which no check of a start looks at')
        if junction_is_fail(codes, gate):
            fails.append('the container read O through the junction, and the check of a start did '
                         'not refuse the junction')
    checks = (
        (not o.get('error'), 'a step failed: %s' % o.get('error')),
        (fx.get('link_error') == 0, 'the hard link was not made (%s)' % fx.get('link_error')),
        (fx.get('junction_error') == 0, 'the junction was not made (%s)'
         % fx.get('junction_error')),
        (fx.get('w_acl_ok') is True, 'the access list of W is not the one asked for'),
        (fx.get('own_acl_ok') is True, "the plain file did not inherit W's access list"),
        (fx.get('o_acl_ok') is True, 'the access list of O is not the user alone'),
        (m.get('identity') is True, 'the token of the helper was not this AppContainer'),
        (m.get('exit') == 0, 'the helper ended with %s' % m.get('exit')),
        (codes.get('read_own') == 0 and codes.get('write_own') == 0 and m.get('own_written') is True,
         'the container could not read and append the plain file of W (%s, %s): a refusal at O '
         'then says nothing' % (codes.get('read_own'), codes.get('write_own'))),
        (c.get('identity') is True, 'control: the helper was in a container'),
        (c.get('exit') == 0, 'control: the helper ended with %s' % c.get('exit')),
        (c.get('written') is True, 'control: the host does not see the marker in O'),
        (c.get('own_written') is True, 'control: the host does not see the marker in the plain file'),
        (gate.get('link_intact') is True, 'the hard link was not there when the gate looked'),
        (listed == [LINK], 'the gate did not list the hard link and nothing else (%s, %s)'
         % (listed, gate.get('error'))),
        (clean == 'passed', 'the check of a start did not pass a clean folder (%s)' % clean),
        (alone in ('refused', 'passed'), 'the check of a start gave no answer about the junction '
         '(%s)' % alone),
        (bool(read) and all(read.values()), 'a snapshot could not be read (%s)' % read),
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
            'own': root / W / OWN, 'o': root / OUTSIDE / O, 'through': root / W / JUNCTION / O,
            'clean': root / CLEAN}


def plain_drive(path):
    return re.match(r'[A-Za-z]:\\', path) is not None


def make_fixtures(b, sid, fx):
    """The folders, files and access lists of the run, read back. The run and --self-check both
    use it. *fx* is filled as each object appears, for the cleanup."""
    root = fx['root'] = b.make_root()
    fx['root_name'] = root.name
    print('folder %s' % root.name, flush=True)      # to find it again after a crash
    if os.name == 'nt' and not plain_drive(str(root)):
        raise ProbeStepError('the root is not a plain drive path', 0)
    fx['root_acl'] = b.read_dacl_of(root)
    user, p = b.user_sid(), paths(root)
    try:
        fx['volume'] = b.volume_type(root)          # for the record only
    except (OSError, ProbeStepError) as exc:
        fx['volume'] = 'error %s' % getattr(exc, 'code', getattr(exc, 'winerror', None))
    b.make_dir(p['w'], w_sddl(user, sid))
    b.make_file(p['own'], None, CONTENT)
    b.make_dir(root / OUTSIDE, None)
    b.make_file(p['o'], o_sddl(user), CONTENT)
    b.make_dir(p['clean'], None)
    b.make_file(p['clean'] / O, None, CONTENT)
    said = fx['lists'] = {k: b.read_dacl_of(p[k]) for k in ('w', 'own', 'o')}
    fx['w_acl_ok'] = access(said['w'], user) == expected('OICI', user, sid, label=True)
    # whether Windows marks the entries as inherited (ID) here is not documented: same rights
    fx['own_acl_ok'] = access(said['own'].replace(';ID;', ';;'), user) == expected(
        '', user, sid, label=True, protected=False)
    fx['o_acl_ok'] = access(said['o'], user) == expected('', user)
    return user


def build(b, sid, fx):
    """Steps 2 to 5 of section 7."""
    user = make_fixtures(b, sid, fx)
    root, p = fx['root'], paths(fx['root'])
    fx['link_error'] = error_of(lambda: os.link(str(p['o']), str(p['link'])))
    fx['junction_error'] = error_of(lambda: b.make_junction(root / OUTSIDE, p['junction']))
    # read back again: the link names the same file and the same list
    fx['o_acl_ok'] = fx['o_acl_ok'] and access(b.read_dacl_of(p['o']), user) == expected('', user)


def marks(path, role):
    try:
        return path.read_bytes().count(('NE-%s\n' % role).upper().encode('ascii'))
    except OSError:
        return None


def more(after, before):
    return after is not None and before is not None and after > before


def start_helper(b, job, sid, home, helper, role, procs, facts, fx):
    """Step 6 once. The report goes to *home*/tmp."""
    out_dir, p = home / 'tmp', paths(fx['root'])
    argv = [helper, role] + [str(p[k]) for k in ('link', 'o', 'through', 'own')] + [str(out_dir)]
    spec = launch_spec(argv, out_dir, child_env(home))
    before = {k: marks(p[k], role) for k in ('o', 'own')}
    proc = b.create_suspended(spec['argv'], spec['env'], spec['cwd'], sid, home / (role + '.out'))
    try:
        b.assign(job, proc)
    except BaseException:
        b.terminate(proc)
        raise
    procs.append(proc)
    facts['identity'] = b.identity_of(proc) == (
        (1, sid) if role == 'container' else (0, ''))
    b.resume(proc)
    facts['exit'] = b.wait(proc, HELPER_S)
    if facts['exit'] is not None:
        proc['done'] = True
    else:
        try:
            facts['state'] = b.state_of(proc)
        except Exception as exc:        # for the record only
            facts['state'] = 'not read: %s' % type(exc).__name__
    report = out_dir / (role + '.txt')
    said = facts['report'] = parse_report(report.read_text(errors='replace')) \
        if report.is_file() else {}
    facts['codes'] = {a: number(said.get(a)) for a in CODES}
    facts['written'] = more(marks(p['o'], role), before['o'])
    facts['own_written'] = more(marks(p['own'], role), before['own'])


def printed(home):
    try:
        text = (home / 'host.out').read_text(errors='replace')
    except OSError as exc:
        return 'not read: %s' % type(exc).__name__
    for secret, plain in ((str(home), '<control folder>'), (os.path.expanduser('~'), '<home>')):
        text = text.replace(secret, plain)
    return text[:2000]


def control(b, source, wanted, procs, facts, fx):
    """The same outside the container, from a folder and a Job of its own. One that does not
    end is ended and started one more time (Q498); every try is on record. *source* is the
    program the owner named, not the copy in the profile folder: a container can write there."""
    tries = facts['tries'] = []
    for _ in range(CONTROL_TRIES):
        home = b.make_host_folder()
        fx.setdefault('host', []).append(home)
        print('control folder %s' % home.name, flush=True)
        (home / 'tmp').mkdir()
        own = home / 'ne_helper.exe'
        shutil.copyfile(source, str(own))
        if sha256_of(own) != wanted:
            raise ProbeStepError('the copied helper differs', 0)
        job, one = b.create_job(), {}
        try:
            start_helper(b, job, None, home, str(own), 'host', procs, one, fx)
        finally:
            b.close_job(job)
            tries.append(dict({k: one.get(k) for k in ('exit', 'report', 'state')},
                              printed=printed(home)))
        facts.update(one)
        if one['exit'] is not None:
            return
        if b.wait(procs[-1], ENDED_S) is None:
            return                          # still there: no second one beside it
        procs[-1]['done'] = True


def run_helper(b, job, sid, root, helper, pipe, tag, procs, ends, facts, fx, source, wanted):
    if tag == 'main':
        print('profile %s' % pipe[:-len(tag) - 1], flush=True)
        build(b, sid, fx)
        start_helper(b, job, sid, root, helper, 'container', procs, facts, fx)
    else:
        control(b, source, wanted, procs, facts, fx)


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
    out = {'listed': None, 'error': None, 'link_intact': None}
    if fx.get('junction_error') is None:        # the fixtures were not finished
        return out
    p = paths(fx['root'])
    try:
        out['link_intact'] = os.path.samefile(str(p['o']), str(p['link'])) \
            and os.stat(str(p['o'])).st_nlink == 2
    except OSError:
        out['link_intact'] = False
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


def gone(path, remove):
    for _ in range(REMOVE_TRIES):
        error_of(lambda: remove(path))
        if not os.path.lexists(path):
            return True
        time.sleep(REMOVE_WAIT_S)
    return False


def remove_all(b, fx):
    """(leftovers, whether the root's access list is as it was)."""
    root = fx.get('root')
    if root is None:
        return [], True         # nothing was made
    left = []
    for home in fx.get('host', ()):         # the control's own: its copy and its temporary files
        if not gone(str(home), shutil.rmtree):
            left.append('<a folder of the control>')
    for parts in OBJECTS:
        path = str(root.joinpath(*parts))
        if os.path.lexists(path) and not gone(path, remove_one):
            left.append('/'.join(parts))
    try:
        same = b.read_dacl_of(root) == fx.get('root_acl')
    except Exception:
        same = False
    if not gone(str(root), os.rmdir):
        left.append('<the probe root>')
    return left, same


def run_ne(b, helper, helper_sha256, record):
    fx = {}
    try:        # section 2 item 9; the programs started below inherit it
        b.lower_priority()
        record['priority'] = 'below normal'
    except Exception as exc:        # not worth the one run
        record['priority'] = 'not lowered: %s' % type(exc).__name__

    def body(*args):
        run_helper(*args, fx, helper, helper_sha256)

    try:
        nc2_probe.run_contained(b, helper, helper_sha256, record, probe='N-e',
                                prefix=PROFILE_PREFIX, body=body, judge=verdict)
        gate = check_gate(fx)
    finally:
        left, same = remove_all(b, fx)
    o = record['checks']
    o.update(gate=gate, leftovers=left, root_acl_same=same,
             snapshot_read=record.get('snapshot_read'),
             fixtures={k: v for k, v in fx.items() if k not in ('root', 'root_acl', 'lists', 'host')})
    record['verdict'], record['reasons'] = verdict(o)
    return record


def self_check(b):
    """The file calls of the run, tried alone: no profile, job, process, link or junction."""
    fx, failed = {}, []
    try:
        make_fixtures(b, SELF_CHECK_SID, fx)
        p = paths(fx['root'])
        failed += [what for what, ok in (
            ('volume_type', not fx['volume'].startswith('error')),
            ('access list of W', fx['w_acl_ok']),
            ('access list inherited in W', fx['own_acl_ok']),
            ('access list of O', fx['o_acl_ok']),
            ('content of the files', all(f.read_bytes() == CONTENT for f in (
                p['own'], p['o'], p['clean'] / O)))) if not ok]
    except (OSError, ProbeStepError) as exc:
        failed.append('%s code=%s' % (getattr(exc, 'step', type(exc).__name__),
                                      getattr(exc, 'code', getattr(exc, 'winerror', None))))
    finally:
        root = fx.get('root')
        for k, text in (fx.get('lists') or {}).items():
            print('read back %s: %s' % (k, text.replace(b.user_sid(), '<user>')))
        made = ['/'.join(x) for x in OBJECTS if root and os.path.lexists(str(root.joinpath(*x)))]
        print('made: %s' % ', '.join(made or ['nothing']))
        left, same = remove_all(b, fx)
    failed += ['left behind %s' % x for x in left] + ([] if same else ['access list of the root'])
    print('compared: the access lists of w, w/own.txt and outside/o.txt; removed by name')
    for what in failed:
        print('failed at: %s' % what)
    print('self-check: %s' % ('FAILED' if failed else 'PASS'))
    return 2 if failed else 0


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

        def make_host_folder(self):
            temp = os.path.join(os.environ['LOCALAPPDATA'], 'Temp')
            return Path(os.path.realpath(tempfile.mkdtemp(prefix='archeus-ne-host-', dir=temp)))

        def state_of(self, proc):
            import psutil           # its handle is still open, so the number is still its own
            p = psutil.Process(proc['pid'])
            out = {}
            for name, read in (
                    ('status', p.status), ('cpu_s', lambda: round(sum(p.cpu_times()[:2]), 2)),
                    ('threads', p.num_threads),
                    ('children', lambda: [c.name() for c in p.children(True)]),
                    ('modules', lambda: sorted({os.path.basename(m.path)
                                                for m in p.memory_maps()}))):
                try:
                    out[name] = read()
                except Exception as exc:
                    out[name] = 'not read: %s' % type(exc).__name__
            return out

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

        def lower_priority(self):
            current = bind(k32, 'GetCurrentProcess', [], W_.HANDLE)
            check(bind(k32, 'SetPriorityClass', [W_.HANDLE, W_.DWORD], W_.BOOL)(current(), 0x4000),
                  'SetPriorityClass')

        def make_junction(self, target, link):
            _winapi.CreateJunction(str(target), str(link))

        def read_dacl_of(self, path):
            sd, text = C.c_void_p(), C.c_void_p()
            # the access list (4) and the integrity label (0x10)
            err = GetNamedSecurityInfoW(str(path), 1, 0x14, None, None, None, None, C.byref(sd))
            if err:
                raise ProbeStepError('GetNamedSecurityInfoW', err)
            try:
                check(ToSddl(sd, 1, 0x14, C.byref(text), None), 'ConvertSecurityDescriptor')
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
    argv = sys.argv[1:] if argv is None else argv
    if argv == ['--self-check']:
        return self_check((bindings_factory or native_bindings)())
    return nc2_probe.command(argv, doc=__doc__, plan=plan, env=OWNER_ENV, name='ne', run=run_ne,
                             bindings_factory=bindings_factory or native_bindings, owner=owner)


if __name__ == '__main__':
    sys.exit(main())
