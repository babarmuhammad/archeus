"""The native AppContainer bindings (fyq1790). No test here reaches Windows: api() is a recorder
that raises on a function it was not told about, the three Job and pid readings go to a recording
boundary (or to isolation's own bindings, each replaced), and WinDLL refuses."""
import contextlib
import ctypes as c
import errno
import importlib
import inspect
import sys
import types
import weakref

import pytest

from archeus.core.domain import ids
from archeus.infra.paths import VERIFY_KEY
from archeus.node import appcontainer_native as N
from archeus.node import isolation, win32_mxc
from archeus.node import win32_appcontainer as w32

from .test_appcontainer_launch import Fake

REAL_BOUNDARY = isolation.WindowsBoundary    # before any fixture replaces it
REAL_API = w32.api
EXE = 'C:\\app\\claude.exe'
NAME = isolation.profile_name(ids.new_id('execution'))
SID = 'S-1-15-2-1'
HR_EXISTS, HR_ABSENT, HR_DENIED = 0x800700B7, 0x80070002, 0x80070005
CONTRACT = ('create_profile', 'delete_profile', 'profile_exists', 'create_suspended', 'is_in_job',
            'resume', 'wait', 'terminate', 'close_process', 'terminate_job',
            'job_active_processes', 'process_started')


def signed(hr):
    return c.c_long(hr).value


def val(x):
    return getattr(x, 'value', x)


class Boom(Exception):
    pass


class Windows:
    """What the calls would have made. `broken[i]` breaks the i-th call: 'refuse' makes it
    answer as a failing Windows call, 'raise' raises (a release still happens first)."""

    def __init__(self):
        self.calls, self.broken, self.answers, self.error = [], {}, {}, 0
        self.open, self.memory, self.lists, self.wrong = set(), {}, set(), []
        self.next, self.running, self.seen, self.keep = 100, False, {}, []

    # ── resources ──
    def handle(self):
        self.next += 1
        self.open.add(self.next)
        return self.next

    def alloc(self, how, text=''):
        buffer = c.create_unicode_buffer(text or 'x')
        self.keep.append(buffer)
        self.memory[c.addressof(buffer)] = how
        return c.addressof(buffer)

    def free(self, how, address):
        if self.memory.pop(address, None) != how:
            self.wrong.append('%s of what it did not give' % how)

    def close(self, handle):
        if handle not in self.open:
            self.wrong.append('closed twice or never opened: %r' % handle)
        self.open.discard(handle)

    # ── the recorder ──
    def __getattr__(self, name):
        do = getattr(type(self), 'do_' + name, None)
        if do is None:
            raise AssertionError('not told about %s' % name)

        def call(*args):
            how = self.broken.get(len(self.calls))
            self.calls.append((name, tuple(val(a) if isinstance(a, int) else a.__class__.__name__
                                           for a in args)))
            release = name in ('CloseHandle', 'FreeSid', 'LocalFree', 'CoTaskMemFree',
                               'DeleteProcThreadAttributeList')
            if how == 'raise' and not release:
                raise Boom(name)
            result = do(self, how == 'refuse', *args)
            if how == 'raise':
                raise Boom(name)
            return result
        return call

    @property
    def names(self):
        return [name for name, _ in self.calls]

    def do_CreateAppContainerProfile(self, refuse, name, display, text, caps, count, sid):
        self.seen['profile'] = (name, display, text, caps, count)
        hr = self.answers.get('create', HR_DENIED if refuse else 0)
        if hr == 0:
            sid._obj.value = self.alloc('FreeSid')
        return signed(hr)

    def do_DeriveAppContainerSidFromAppContainerName(self, refuse, name, sid):
        if refuse:
            return signed(HR_DENIED)
        sid._obj.value = self.alloc('FreeSid')
        return 0

    def do_ConvertSidToStringSidW(self, refuse, sid, out):
        if refuse:
            return 0
        out._obj.value = self.alloc('LocalFree', SID)
        return 1

    def do_GetAppContainerFolderPath(self, refuse, sid, out):
        assert sid == SID
        hr = self.answers.get('folder', HR_DENIED if refuse else 0)
        if hr == 0:
            address = self.alloc('CoTaskMemFree', 'C:\\profile')
            c.cast(c.pointer(out._obj), c.POINTER(c.c_void_p))[0] = address
        return signed(hr)

    def do_DeleteAppContainerProfile(self, refuse, name):
        return signed(HR_DENIED if refuse else self.answers.get('delete', 0))

    def do_ConvertStringSidToSidW(self, refuse, text, out):
        self.seen['sid_text'] = text
        if refuse:
            return 0
        out._obj.value = self.seen['psid'] = self.alloc('LocalFree')
        return 1

    def do_FreeSid(self, refuse, sid):
        self.free('FreeSid', val(sid))

    def do_LocalFree(self, refuse, pointer):
        self.free('LocalFree', val(pointer))

    def do_CoTaskMemFree(self, refuse, pointer):
        self.free('CoTaskMemFree', c.cast(pointer, c.c_void_p).value)

    def do_CreatePipe(self, refuse, read, write, security, size):
        assert security is None                 # born not inheritable
        if refuse:
            return 0
        read._obj.value, write._obj.value = self.handle(), self.handle()
        self.seen.setdefault('pipes', []).append((read._obj.value, write._obj.value))
        return 1

    def do_SetHandleInformation(self, refuse, handle, mask, flags):
        if refuse:
            return 0
        self.seen.setdefault('inheritable', []).append((handle, mask, flags))
        return 1

    def do_InitializeProcThreadAttributeList(self, refuse, buffer, count, flags, size):
        self.seen['count'] = count
        if buffer is None:
            self.error, size._obj.value = (5 if refuse else 122), 64
            return 0
        if refuse:
            return 0
        self.lists.add(c.addressof(buffer))
        self.seen['list'] = weakref.ref(buffer)
        return 1

    def do_UpdateProcThreadAttribute(self, refuse, buffer, flags, attribute, value, size, *_):
        if refuse:
            return 0
        target = getattr(value, '_obj', value)
        self.seen.setdefault('entries', []).append(
            (attribute, c.string_at(c.addressof(target), size), size, weakref.ref(target)))
        return 1

    def do_DeleteProcThreadAttributeList(self, refuse, buffer):
        if c.addressof(buffer) not in self.lists:
            self.wrong.append('list deleted twice or never made')
        self.lists.discard(c.addressof(buffer))
        self.seen['alive_at_delete'] = [
            ref() is not None and c.string_at(c.addressof(ref()), size) == data
            for _, data, size, ref in self.seen.get('entries', [])]
        self.seen['psid_alive_at_delete'] = self.seen.get('psid') in self.memory

    def do_CreateProcessW(self, refuse, application, command, pa, ta, inherit, flags, env, cwd,
                          startup, info):
        si = startup._obj
        self.seen['process'] = dict(
            application=application, command=command.value, security=(pa, ta), inherit=inherit,
            flags=flags, env=bytes(memoryview(env)), cwd=cwd, cb=si.startup.cb,
            startup_flags=si.startup.flags, list=si.attributes,
            std=(si.startup.stdin, si.startup.stdout, si.startup.stderr))
        if refuse:
            return 0
        pi = info._obj
        pi.process, pi.thread, pi.pid = self.handle(), self.handle(), 4242
        self.seen['child'] = (pi.process, pi.thread)
        self.running = True
        return 1

    def do_GetProcessTimes(self, refuse, process, created, *rest):
        self.seen['times_of'] = process
        if refuse:
            return 0
        created._obj.high, created._obj.low = 0x01DB0000, 0x89ABCDEF
        return 1

    def used(self, handle):
        if handle not in self.open:
            self.wrong.append('used after its close: %r' % handle)

    def do_TerminateProcess(self, refuse, process, code):
        self.used(process)
        if refuse:
            return 0
        self.running = False
        return 1

    def do_WaitForSingleObject(self, refuse, process, ms):
        self.used(process)
        self.seen['wait_ms'] = ms
        return 0xFFFFFFFF if refuse else self.answers.get('wait', 0)

    def do_GetExitCodeProcess(self, refuse, process, code):
        code._obj.value = 3
        return 0 if refuse else 1

    def do_IsProcessInJob(self, refuse, process, job, result):
        self.seen['in_job'] = (process, job)
        result._obj.value = self.answers.get('in_job', 1)
        return 0 if refuse else 1

    def do_ResumeThread(self, refuse, thread):
        self.seen['resumed'] = thread
        return 0xFFFFFFFF if refuse else self.answers.get('resume', 1)

    def do_CloseHandle(self, refuse, handle):
        self.close(handle)
        return 0 if refuse else 1

    # the stream seam, counted as a call like the others
    def open_stream(self, api, handle, mode):
        how = self.broken.get(len(self.calls))
        self.calls.append(('open_stream', (handle, mode)))
        if how:
            self.close(handle)
            raise Boom('open_stream')
        world = self

        class Stream:
            closed = False

            def close(self):
                if not self.closed:
                    self.closed = True
                    world.close(handle)
        stream = Stream()
        stream.handle, stream.mode = handle, mode
        return stream

    def assert_nothing_left(self):
        assert (self.open, self.memory, self.lists, self.wrong) == (set(), {}, set(), [])


class Boundary:
    log = []

    def terminate_job(self, job):
        self.log.append(('terminate_job', job))

    def job_active_processes(self, job):
        self.log.append(('job_active_processes', job))
        return 2

    def process_started(self, pid):
        self.log.append(('process_started', pid))
        return 77


def refuse_dll(name, **_):
    raise AssertionError('a DLL was loaded: %s' % name)


@pytest.fixture
def world(monkeypatch):
    fake = Windows()
    Boundary.log = []
    monkeypatch.setattr(c, 'WinDLL', refuse_dll, raising=False)
    monkeypatch.setattr(c, 'get_last_error', lambda: fake.error, raising=False)
    monkeypatch.setattr(w32, 'api', lambda: fake)
    monkeypatch.setattr(isolation, 'WindowsBoundary', Boundary)
    monkeypatch.setattr(N, '_open_stream', fake.open_stream)
    return fake


ENV = {'b': '2', 'A': '1'}


def create(env=ENV, argv=(EXE, '-p', 'a b'), job=55, cwd='C:\\work', **extra):
    return N.NativeBindings().create_suspended(job, argv, env, cwd, SID, **extra)


# ── the launch ──

GOOD = (['ConvertStringSidToSidW']
        + ['CreatePipe', 'SetHandleInformation'] * 3
        + ['InitializeProcThreadAttributeList'] * 2
        + ['UpdateProcThreadAttribute'] * 3
        + ['CreateProcessW', 'GetProcessTimes']
        + ['open_stream'] * 3
        + ['DeleteProcThreadAttributeList']
        + ['CloseHandle'] * 3
        + ['LocalFree'])


def test_a_good_launch_makes_these_calls_in_this_order(world, monkeypatch):
    monkeypatch.setenv('HOST_ONLY_MARKER', 'x')
    child = create()
    assert world.names == GOOD
    assert 'HOST_ONLY_MARKER'.encode('utf-16-le' if c.sizeof(c.c_wchar) == 2 else 'utf-32-le') \
        not in world.seen['process']['env']
    (in_r, in_w), (out_r, out_w), (err_r, err_w) = world.seen['pipes']
    assert world.seen['inheritable'] == [(in_r, 1, 1), (out_w, 1, 1), (err_w, 1, 1)]
    made = world.seen['process']
    assert made['application'] == EXE
    assert made['command'] == 'C:\\app\\claude.exe -p "a b"'
    assert made['std'] == (in_r, out_w, err_w) and made['cwd'] == 'C:\\work'
    assert made['security'] == (None, None) and made['inherit'] is True
    assert world.seen['sid_text'] == SID
    assert [(s.handle, s.mode) for s in (child.stdin, child.stdout, child.stderr)] == [
        (in_w, 'wb'), (out_r, 'rb'), (err_r, 'rb')]
    assert world.open == {in_w, out_r, err_r, *world.seen['child']}
    assert (world.memory, world.lists, world.wrong) == ({}, set(), [])
    assert child.pid == 4242 and world.running


def test_the_creation_flags_and_start_up(world):
    create()
    made = world.seen['process']
    # suspended | unicode environment | extended start-up | no window; nothing else
    assert made['flags'] == 0x00000004 | 0x00000400 | 0x00080000 | 0x08000000
    assert not made['flags'] & 0x01000000           # CREATE_BREAKAWAY_FROM_JOB
    assert made['cb'] == c.sizeof(win32_mxc.StartupInfoEx) and made['startup_flags'] == 0x100
    assert made['list']


def test_the_attribute_list_names_sid_job_and_three_handles_and_outlives_nothing(world):
    create()
    assert world.seen['count'] == 3
    (caps, job, handles) = world.seen['entries']
    assert [caps[0], job[0], handles[0]] == [0x00020009, 0x0002000D, 0x00020002]
    security = w32.SECURITY_CAPABILITIES.from_buffer_copy(caps[1])
    assert (security.AppContainerSid, security.Capabilities, security.CapabilityCount,
            security.Reserved) == (world.seen['psid'], None, 0, 0)
    assert caps[2] == c.sizeof(w32.SECURITY_CAPABILITIES)
    assert list((win32_mxc.HANDLE * 1).from_buffer_copy(job[1])) == [55]
    assert list((win32_mxc.HANDLE * 3).from_buffer_copy(handles[1])) == list(
        world.seen['process']['std'])
    assert (job[2], handles[2]) == (c.sizeof(c.c_void_p), 3 * c.sizeof(c.c_void_p))
    assert world.seen['alive_at_delete'] == [True, True, True]
    assert world.seen['psid_alive_at_delete'] is True


@pytest.mark.parametrize('env, block', [(ENV, 'A=1\0b=2\0\0\0'), ({}, '\0\0\0')])
def test_the_environment_block_is_the_given_one_sorted_and_unicode(world, env, block):
    create(env=env)
    wide = 'utf-16-le' if c.sizeof(c.c_wchar) == 2 else 'utf-32-le'
    assert world.seen['process']['env'] == block.encode(wide)


@pytest.mark.parametrize('bad', [
    dict(argv=('claude.exe',)), dict(argv=('C:\\app\\claude.cmd',)),
    dict(argv=(EXE, 'a\0b')), dict(cwd='C:\\w\0x'), dict(job=None), dict(env={'=C:': 'x'})])
def test_a_refused_argument_makes_no_call(world, bad):
    with pytest.raises(ValueError):
        create(**bad)
    assert world.calls == []


RELEASES = ('DeleteProcThreadAttributeList', 'CloseHandle', 'LocalFree', 'FreeSid',
            'CoTaskMemFree')
BREAKS = ([(i, 'raise') for i in range(len(GOOD))]
          + [(i, 'refuse') for i, name in enumerate(GOOD) if name not in RELEASES + ('open_stream',)])


@pytest.mark.parametrize('at, how', BREAKS, ids=['%d-%s-%s' % (i, GOOD[i], h) for i, h in BREAKS])
def test_a_failure_at_any_call_leaves_no_process_and_no_handle(world, at, how):
    world.broken[at] = how
    with pytest.raises((Boom, win32_mxc.Win32Error)):
        create()
    world.assert_nothing_left()                     # and nothing released twice
    assert not world.running
    if 'child' in world.seen:
        assert world.names.index('TerminateProcess') < world.names.index('WaitForSingleObject')
        assert world.seen['wait_ms'] == 5000


@pytest.mark.parametrize('answer', [0x102, 0xFFFFFFFF])
def test_a_child_that_cannot_be_stopped_is_named_in_the_error(world, answer):
    world.broken[GOOD.index('GetProcessTimes')] = 'refuse'
    world.broken[GOOD.index('GetProcessTimes') + 1] = 'refuse'      # TerminateProcess
    world.answers['wait'] = answer
    with pytest.raises(RuntimeError, match='process 4242 .* left'):
        create()
    world.assert_nothing_left()                     # no handle; the process ends with the Job


def test_the_creation_time_is_read_from_the_childs_own_handle(world):
    child = create()
    assert world.seen['times_of'] == world.seen['child'][0]
    assert child.create_time == 0x01DB0000 << 32 | 0x89ABCDEF
    assert Boundary.log == []                       # never looked up by pid


# ── the extra handle: Core's end of the execution's pipe (fyq1792) ──

EXTRA = 900
BEFORE = GOOD.index('CreateProcessW')
WITH_EXTRA = (GOOD[:BEFORE] + ['SetHandleInformation', 'CreateProcessW', 'SetHandleInformation']
              + GOOD[BEFORE + 1:])


def test_the_extra_handle_is_the_fourth_and_inheritable_for_the_creation_only(world):
    world.open.add(EXTRA)
    create(extra=EXTRA)
    assert world.names == WITH_EXTRA
    handles = world.seen['entries'][2]
    assert list((win32_mxc.HANDLE * 4).from_buffer_copy(handles[1])) == [
        *world.seen['process']['std'], EXTRA]
    assert handles[2] == 4 * c.sizeof(c.c_void_p)
    assert [x for x in world.seen['inheritable'] if x[0] == EXTRA] == [(EXTRA, 1, 1),
                                                                     (EXTRA, 1, 0)]
    assert EXTRA in world.open                      # the caller's: never closed here


def test_without_the_option_the_child_gets_three_and_nothing_else_changes(world):
    create()
    assert world.seen['entries'][2][2] == 3 * c.sizeof(c.c_void_p)


@pytest.mark.parametrize('bad', [0, -1, True, '7', 7.0])
def test_a_bad_extra_handle_makes_no_call(world, bad):
    with pytest.raises(ValueError):
        create(extra=bad)
    assert world.calls == []


EXTRA_BREAKS = ([(i, 'raise') for i in range(len(WITH_EXTRA))]
                + [(i, 'refuse') for i, name in enumerate(WITH_EXTRA)
                   if name not in RELEASES + ('open_stream',)])


@pytest.mark.parametrize('at, how', EXTRA_BREAKS,
                         ids=['%d-%s-%s' % (i, WITH_EXTRA[i], h) for i, h in EXTRA_BREAKS])
def test_a_failure_with_the_extra_handle_leaves_it_private_and_open(world, at, how):
    world.open.add(EXTRA)
    world.broken[at] = how
    with pytest.raises((Boom, win32_mxc.Win32Error)):
        create(extra=EXTRA)
    assert world.open == {EXTRA} and not world.running
    assert (world.memory, world.lists, world.wrong) == ({}, set(), [])
    # a restore Windows refuses (or a recorder that raises before it) is the one way the
    # flag stays: then the call fails, the child is ended and the caller closes the handle
    if at != BEFORE + 2:
        flags = [f for h, _, f in world.seen.get('inheritable', []) if h == EXTRA]
        assert not flags or flags[-1] == 0


@pytest.mark.parametrize('refused', [None, BEFORE + 2])
def test_the_pair_closes_the_lent_handle_exactly_once(world, refused):
    from archeus.node import appcontainer_pipe
    world.open.update({EXTRA, 901})
    pair = appcontainer_pipe.PipePair(world, 901, EXTRA)
    if refused:
        world.broken[refused] = 'refuse'            # the restore
    with contextlib.suppress(win32_mxc.Win32Error):
        with pair.client() as handle:
            create(extra=handle)
    pair.close()
    pair.close()
    assert [a for n, a in world.calls if n == 'CloseHandle' and a[0] in (EXTRA, 901)] == [
        (EXTRA,), (901,)]
    assert not world.wrong


# ── the child ──

def test_resume_happens_once_on_the_childs_thread(world):
    bindings = N.NativeBindings()
    child = create()
    bindings.resume(child)
    assert world.seen['resumed'] == world.seen['child'][1]
    with pytest.raises(RuntimeError, match='already'):
        bindings.resume(child)
    assert world.names.count('ResumeThread') == 1


@pytest.mark.parametrize('count, error', [(0, RuntimeError), (2, RuntimeError),
                                          (0xFFFFFFFF, win32_mxc.Win32Error)])
def test_a_suspend_count_other_than_one_is_an_error(world, count, error):
    child = create()
    world.answers['resume'] = count
    with pytest.raises(error):
        N.NativeBindings().resume(child)


@pytest.mark.parametrize('timeout, ms', [(None, 0xFFFFFFFF), (0, 0), (1.5, 1500), (0.0001, 1),
                                         (-1, 0), (10 ** 9, 0xFFFFFFFE)])
def test_wait_converts_the_timeout_and_reads_the_exit_code(world, timeout, ms):
    child = create()
    assert N.NativeBindings().wait(child, timeout) == 3
    assert world.seen['wait_ms'] == ms


def test_wait_answers_none_while_it_runs_and_raises_when_it_cannot_tell(world):
    bindings, child = N.NativeBindings(), create()
    world.answers['wait'] = 0x102
    assert bindings.wait(child, 1) is None
    world.answers['wait'] = 0xFFFFFFFF
    with pytest.raises(win32_mxc.Win32Error):
        bindings.wait(child, 1)
    world.answers['wait'] = 0
    world.broken[len(world.calls) + 1] = 'refuse'   # GetExitCodeProcess
    with pytest.raises(win32_mxc.Win32Error):
        bindings.wait(child, 1)


def test_no_job_is_not_a_question_about_a_job(world):
    child, before = create(), len(world.calls)      # Windows would answer for any Job
    with pytest.raises(ValueError):
        N.NativeBindings().is_in_job(None, child)
    assert len(world.calls) == before


def test_terminate_in_job_and_their_failures(world):
    bindings, child = N.NativeBindings(), create()
    assert bindings.is_in_job(55, child) is True
    assert world.seen['in_job'] == (world.seen['child'][0], 55)
    world.answers['in_job'] = 0
    assert bindings.is_in_job(55, child) is False
    bindings.terminate(child)
    assert not world.running
    for call in (lambda: bindings.terminate(child), lambda: bindings.is_in_job(55, child)):
        world.broken[len(world.calls)] = 'refuse'
        with pytest.raises(win32_mxc.Win32Error):
            call()


def test_close_process_closes_every_handle_once(world):
    bindings, child = N.NativeBindings(), create()
    bindings.close_process(child)
    bindings.close_process(child)
    world.assert_nothing_left()
    for call in (lambda: bindings.wait(child, 0), lambda: bindings.terminate(child),
                 lambda: bindings.resume(child), lambda: bindings.is_in_job(55, child)):
        before = len(world.calls)
        with pytest.raises(RuntimeError, match='closed'):
            call()
        assert len(world.calls) == before


@pytest.mark.parametrize('at', [0, 1])
def test_a_failed_close_skips_no_other_handle(world, at):
    bindings, child = N.NativeBindings(), create()
    world.broken[len(world.calls) + at] = 'refuse'
    with pytest.raises(win32_mxc.Win32Error):
        bindings.close_process(child)
    world.assert_nothing_left()


@pytest.mark.parametrize('number, raises', [(errno.EPIPE, False), (errno.EINVAL, False),
                                            (errno.EIO, True)])
def test_unsent_input_to_an_ended_child_is_not_a_failed_close(world, number, raises):
    bindings, child = N.NativeBindings(), create()
    stream = child.stdin

    def close():
        world.close(stream.handle)
        raise OSError(number, 'flush')

    stream.close = close
    if raises:
        with pytest.raises(OSError):
            bindings.close_process(child)
    else:
        bindings.close_process(child)
    world.assert_nothing_left()


# ── the profile ──

def test_create_profile_returns_sid_and_root_and_frees_what_windows_gave(world):
    assert N.NativeBindings().create_profile(NAME) == (SID, 'C:\\profile')
    assert world.seen['profile'] == (NAME, NAME, NAME, None, 0)
    world.assert_nothing_left()


def test_an_existing_profile_is_refused_and_never_deleted(world):
    world.answers['create'] = HR_EXISTS
    with pytest.raises(win32_mxc.Win32Error) as err:
        N.NativeBindings().create_profile(NAME)
    assert err.value.code == hex(HR_EXISTS)
    assert world.names == ['CreateAppContainerProfile']
    world.assert_nothing_left()


PROFILE_CALLS = {
    'create_profile': ['CreateAppContainerProfile', 'ConvertSidToStringSidW', 'LocalFree',
                       'GetAppContainerFolderPath', 'CoTaskMemFree', 'FreeSid'],
    'derive_sid': ['DeriveAppContainerSidFromAppContainerName', 'ConvertSidToStringSidW',
                   'LocalFree', 'FreeSid'],
    'profile_exists': ['DeriveAppContainerSidFromAppContainerName', 'ConvertSidToStringSidW',
                       'LocalFree', 'FreeSid', 'GetAppContainerFolderPath', 'CoTaskMemFree'],
}
PROFILE_BREAKS = [(method, i, how) for method, order in PROFILE_CALLS.items()
                  for i, name in enumerate(order) for how in ('raise', 'refuse')
                  if how == 'raise' or name not in RELEASES]   # a release cannot report


@pytest.mark.parametrize('method, at, how', PROFILE_BREAKS)
def test_a_failure_at_any_profile_call_frees_everything_and_leaves_no_profile(world, method, at, how):
    world.broken[at] = how
    with pytest.raises((Boom, win32_mxc.Win32Error)):
        getattr(N.NativeBindings(), method)(NAME)
    world.assert_nothing_left()
    # only what this very call made is deleted: after its own successful create
    made = method == 'create_profile' and at > 0
    assert world.names.count('DeleteAppContainerProfile') == made


def test_a_profile_that_could_not_be_deleted_again_is_named(world):
    world.broken[1] = 'refuse'                      # ConvertSidToStringSidW
    world.broken[3] = 'refuse'                      # DeleteAppContainerProfile, after FreeSid
    with pytest.raises(RuntimeError, match='profile .* left'):
        N.NativeBindings().create_profile(NAME)
    assert world.names[2:] == ['FreeSid', 'DeleteAppContainerProfile']
    world.assert_nothing_left()


@pytest.mark.parametrize('method', PROFILE_CALLS)
def test_the_profile_calls_are_the_ones_broken_above(world, method):
    getattr(N.NativeBindings(), method)(NAME)
    assert world.names == PROFILE_CALLS[method]


def test_derive_sid_only_derives(world):
    assert N.NativeBindings().derive_sid(NAME) == SID
    assert world.names == PROFILE_CALLS['derive_sid']
    world.assert_nothing_left()


@pytest.mark.parametrize('hr, answer', [(0, True), (HR_ABSENT, False)])
def test_profile_exists_answers_only_from_the_folder_of_its_sid(world, hr, answer):
    world.answers['folder'] = hr
    assert N.NativeBindings().profile_exists(NAME) is answer
    assert 'CreateAppContainerProfile' not in world.names
    world.assert_nothing_left()


@pytest.mark.parametrize('hr', [HR_DENIED, 0x80070490, 0x80070003, 0x80070539, 0x80004005, 1])
def test_profile_exists_raises_on_any_other_answer(world, hr):
    world.answers['folder'] = hr
    with pytest.raises(win32_mxc.Win32Error):
        N.NativeBindings().profile_exists(NAME)
    world.assert_nothing_left()


def test_delete_profile_raises_when_windows_refuses(world):
    N.NativeBindings().delete_profile(NAME)
    world.broken[1] = 'refuse'
    with pytest.raises(win32_mxc.Win32Error):
        N.NativeBindings().delete_profile(NAME)


def test_deleting_a_profile_that_is_already_gone_is_not_a_failure(world):
    world.answers['delete'] = 0x80070490
    N.NativeBindings().delete_profile(NAME)
    assert world.names == ['DeleteAppContainerProfile']


@pytest.mark.parametrize('name', [
    'somebody.elses.profile', NAME + '\0x', '', 'archeus.exec.', NAME.upper(), NAME + '\\..\\b',
    NAME + '\n', NAME + '.0', 'archeus.exec.e1', 'archeus.verify.' + NAME.rpartition('.')[2] + '.0'])
@pytest.mark.parametrize('method', ['create_profile', 'delete_profile'])
def test_only_an_archeus_profile_is_created_or_deleted(world, method, name):
    with pytest.raises(ValueError):
        getattr(N.NativeBindings(), method)(name)
    assert world.calls == []


def test_a_verifiers_profile_is_archeuss_too(world):
    key = '%s%s.2' % (VERIFY_KEY, ids.new_id('verification'))
    N.NativeBindings().delete_profile(isolation.profile_name(key))
    assert world.names == ['DeleteAppContainerProfile']


# ── the Job and the pid ──

def test_the_job_and_pid_readings_are_the_boundarys_own(world):
    bindings = N.NativeBindings()
    bindings.terminate_job(9)
    assert bindings.job_active_processes(9) == 2
    assert bindings.process_started(4242) == 77
    assert Boundary.log == [('terminate_job', 9), ('job_active_processes', 9),
                            ('process_started', 4242)]
    assert world.calls == []


@pytest.fixture
def pids(monkeypatch):
    """isolation's own process_started over replaced bindings, so no call reaches Windows."""
    if sys.platform != 'win32':
        pytest.skip('isolation defines WindowsBoundary on Windows only')
    state = types.SimpleNamespace(handle=0x51, error=0, exit_ok=1, exit=259, closed=[],
                                  high=0x01DB0000, low=0x89ABCDEF)

    def trip(*a):
        raise AssertionError('a Windows call')

    for name in list(vars(isolation)):
        if name.startswith('_') and isinstance(getattr(isolation, name), c._CFuncPtr):
            monkeypatch.setattr(isolation, name, trip)

    def exit_code(handle, out):
        out._obj.value = state.exit
        return state.exit_ok

    def times(handle, created, *rest):
        created._obj.dwHighDateTime, created._obj.dwLowDateTime = state.high, state.low
        return 1

    monkeypatch.setattr(isolation, '_OpenProcess', lambda *a: state.handle)
    monkeypatch.setattr(isolation, '_GetExitCodeProcess', exit_code)
    monkeypatch.setattr(isolation, '_GetProcessTimes', times)
    monkeypatch.setattr(isolation, '_CloseHandle', state.closed.append)
    monkeypatch.setattr(isolation, '_err', lambda: state.error)
    bindings = N.NativeBindings.__new__(N.NativeBindings)
    bindings._jobs = REAL_BOUNDARY()
    return bindings, state


def test_a_present_pid_reads_as_the_childs_creation_time(world, pids):
    bindings, state = pids
    assert bindings.process_started(4242) == create().create_time
    assert state.closed == [0x51]


def test_an_absent_or_exited_pid_reads_as_none(pids):
    bindings, state = pids
    state.exit = 0
    assert bindings.process_started(4242) is None
    state.handle, state.error = 0, 87
    assert bindings.process_started(4242) is None


@pytest.mark.parametrize('change', [dict(handle=0, error=5), dict(handle=0, error=31),
                                    dict(exit_ok=0)])
def test_a_denied_or_unknown_pid_raises(pids, change):
    bindings, state = pids
    vars(state).update(change)
    with pytest.raises(isolation.IsolationUnavailable):
        bindings.process_started(4242)


# ── the module ──

def test_the_contract_has_the_fakes_names_and_signatures():
    for name in CONTRACT:
        ours = inspect.signature(getattr(N.NativeBindings, name)).parameters.values()
        fakes = inspect.signature(getattr(Fake, name)).parameters.values()
        assert [(p.name, p.kind, p.default) for p in ours] == [
            (p.name, p.kind, p.default) for p in fakes], name
        assert ('%s(' % name) in importlib.import_module(
            'archeus.node.appcontainer_launch').__doc__
    public = {n for n in vars(N.NativeBindings) if not n.startswith('_')}
    assert public == set(CONTRACT) | {'derive_sid'}     # the boundary's call, not the launch's


def test_off_windows_the_class_raises_one_plain_error(world, monkeypatch):
    monkeypatch.setattr(isolation, 'WindowsBoundary', None)
    with pytest.raises(RuntimeError, match='need Windows'):
        N.NativeBindings()
    assert world.calls == []


def test_import_and_collection_load_no_dll_through_api(monkeypatch):
    # no test calls the real api(): every one replaces it, so its cache stays empty
    assert REAL_API.cache_info().currsize == 0
    monkeypatch.setattr(c, 'WinDLL', refuse_dll, raising=False)
    monkeypatch.setattr(w32, 'api', lambda: pytest.fail('api() at import'))
    monkeypatch.delitem(sys.modules, N.__name__)
    monkeypatch.setattr(sys.modules['archeus.node'], 'appcontainer_native', N)
    assert importlib.import_module(N.__name__) is not N


def test_the_stream_takes_the_handle_and_closes_it_when_it_cannot(monkeypatch):
    real = N._open_stream
    closed, fds = [], []
    api = types.SimpleNamespace(CloseHandle=closed.append)
    msvcrt = types.SimpleNamespace(open_osfhandle=lambda handle, flags: handle + 1)
    monkeypatch.setitem(sys.modules, 'msvcrt', msvcrt)
    fake_os = types.SimpleNamespace(fdopen=lambda fd, mode: (fd, mode), close=fds.append)
    monkeypatch.setattr(N, 'os', fake_os)
    assert real(api, 7, 'rb') == (8, 'rb') and (closed, fds) == ([], [])

    def broken(*a):
        raise OSError('no')

    fake_os.fdopen = broken
    with pytest.raises(OSError):
        real(api, 7, 'rb')
    assert (closed, fds) == ([], [8])               # the fd owns the handle: closed once
    msvcrt.open_osfhandle = broken
    with pytest.raises(OSError):
        real(api, 9, 'rb')
    assert (closed, fds) == ([9], [8])
