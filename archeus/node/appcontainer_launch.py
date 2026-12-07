"""AppContainer launch order: create suspended, assign to Job, verify, resume.

Every Win32 call goes through the injected bindings; this module makes none itself.
"""


class LaunchError(RuntimeError):
    pass


class AppContainerLauncher:
    def __init__(self, bindings):
        self._b = bindings

    def run(self, launch, profile):
        sid, _root = self._b.create_profile(profile)
        job = None
        try:
            job = self._b.create_job()
            proc = self._b.create_suspended(launch['argv'], launch['env'], launch['cwd'], sid)
            try:
                self._b.assign(job, proc)
                if self._b.is_in_job(job, proc) is not True:
                    raise LaunchError('child not in Job, not resumed')
                self._b.resume(proc)
                return self._b.wait(proc)
            except BaseException:
                self._b.terminate(proc)
                raise
        finally:
            try:
                if job is not None:
                    self._b.close_job(job)
            finally:
                # a failed close_job must not leave the AppContainer profile behind
                self._b.delete_profile(profile)
