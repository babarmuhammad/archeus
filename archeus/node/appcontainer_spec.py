"""Launch and pipe spec for one AppContainer execution, as plain data.

Nothing here creates a profile, opens a pipe, changes an ACL or launches a process.
The native side reads these values later (ADR-0054 slices 4 and up).
"""
import ntpath
import os

from archeus.node import broker

CAPABILITIES = ()
#: the three home folders: without them Windows refuses to start the container (error 203,
#: N-a run 1). The caller points them into the container's own profile folder
ENV_ALLOWLIST = ('PATH', 'SYSTEMROOT', 'TEMP', 'TMP', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA')


def pipe_path(b, nonce):
    return '\\\\.\\pipe\\' + broker.pipe_name(b, nonce)


def pipe_acl():
    return {'admit': "this execution's AppContainer SID (derived, not built here)",
            'deny': 'everyone else'}


def launch_spec(argv, cwd, env):
    if isinstance(argv, str):
        raise TypeError('argv is a sequence of arguments, not a string')
    if not argv:
        raise ValueError('argv names no program')
    if not isinstance(cwd, (str, os.PathLike)) or not ntpath.isabs(os.fspath(cwd)):
        raise ValueError('cwd must be an absolute path: None would inherit the Core working directory')
    return {
        'argv': tuple(argv),
        'cwd': cwd,
        'env': {k: v for k, v in env.items() if k.upper() in ENV_ALLOWLIST},
        'job': 'kill_on_close',
        'start_suspended': True,
        'order': ('assign_to_job', 'resume'),
    }
