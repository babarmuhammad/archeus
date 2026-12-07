import pytest

from archeus.node import appcontainer_launch as L
from archeus.node import appcontainer_spec as spec

LAUNCH = spec.launch_spec(['claude.exe', '-p'], 'C:/work', {'PATH': 'p', 'SECRET': 's'})
FORBIDDEN = {'proxy_url', 'networkProxy', 'hostLoopback', 'capabilities'}
FULL_OK = ['create_profile', 'create_job', 'create_suspended', 'assign', 'is_in_job',
           'resume', 'wait', 'close_job', 'delete_profile']


class Recording:
    def __init__(self, fail=None, in_job=True):
        self.log, self.fail, self.in_job, self.created = [], fail, in_job, None

    def _hit(self, name):
        self.log.append(name)
        if name == self.fail:
            raise OSError(name + ' failed')

    def create_profile(self, name):
        self._hit('create_profile')
        return 'S-1-15-2-fake', 'root'

    def create_job(self):
        self._hit('create_job')
        return 'job'

    def create_suspended(self, argv, env, cwd, sid):
        self._hit('create_suspended')
        self.created = (argv, env, cwd, sid)
        return 'proc'

    def assign(self, job, proc):
        self._hit('assign')

    def is_in_job(self, job, proc):
        self._hit('is_in_job')
        return self.in_job

    def resume(self, proc):
        self._hit('resume')

    def wait(self, proc):
        self._hit('wait')
        return 0

    def terminate(self, proc):
        self._hit('terminate')

    def close_job(self, job):
        self._hit('close_job')

    def delete_profile(self, name):
        self._hit('delete_profile')


def test_success_runs_create_assign_verify_resume_then_cleanup():
    fb = Recording()
    assert L.AppContainerLauncher(fb).run(LAUNCH, 'probe') == 0
    assert fb.log == FULL_OK
    assert fb.created == (('claude.exe', '-p'), {'PATH': 'p'}, 'C:/work', 'S-1-15-2-fake')


def test_failed_assign_terminates_and_never_resumes():
    fb = Recording(fail='assign')
    with pytest.raises(OSError):
        L.AppContainerLauncher(fb).run(LAUNCH, 'probe')
    assert 'terminate' in fb.log
    assert 'resume' not in fb.log
    assert fb.log[-2:] == ['close_job', 'delete_profile']


def test_child_not_in_job_terminates_and_never_resumes():
    fb = Recording(in_job=False)
    with pytest.raises(L.LaunchError):
        L.AppContainerLauncher(fb).run(LAUNCH, 'probe')
    assert 'terminate' in fb.log
    assert 'resume' not in fb.log
    assert fb.log[-2:] == ['close_job', 'delete_profile']


def test_resume_failure_still_closes_job_and_profile():
    fb = Recording(fail='resume')
    with pytest.raises(OSError):
        L.AppContainerLauncher(fb).run(LAUNCH, 'probe')
    assert 'terminate' in fb.log
    assert fb.log[-2:] == ['close_job', 'delete_profile']


def test_create_suspended_failure_closes_job_without_terminate():
    fb = Recording(fail='create_suspended')
    with pytest.raises(OSError):
        L.AppContainerLauncher(fb).run(LAUNCH, 'probe')
    assert fb.log == ['create_profile', 'create_job', 'create_suspended',
                      'close_job', 'delete_profile']


def test_launch_spec_carries_no_proxy_key_and_zero_capabilities():
    assert spec.CAPABILITIES == ()
    assert FORBIDDEN.isdisjoint(LAUNCH)
    fb = Recording()
    L.AppContainerLauncher(fb).run(LAUNCH, 'probe')
    assert 'internetClient' not in repr(fb.created)


def test_a_close_job_error_is_the_one_raised_when_delete_profile_fails_too():
    class BothFail(Recording):
        def close_job(self, job):
            self._hit('close_job')
            raise OSError('close_job failed')

        def delete_profile(self, name):
            self._hit('delete_profile')
            raise OSError('delete_profile failed')

    with pytest.raises(OSError, match='close_job failed'):
        L.AppContainerLauncher(BothFail()).run(LAUNCH, 'probe')
