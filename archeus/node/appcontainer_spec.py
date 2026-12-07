"""Launch and pipe spec for one AppContainer execution, as plain data.

Nothing here creates a profile, opens a pipe, changes an ACL or launches a process.
The native side reads these values later (ADR-0054 slices 4 and up).
"""
from archeus.node import broker

CAPABILITIES = ()
ENV_ALLOWLIST = ('PATH', 'SYSTEMROOT', 'TEMP', 'TMP')


def pipe_path(b, nonce):
    return '\\\\.\\pipe\\' + broker.pipe_name(b, nonce)


def pipe_acl():
    return {'admit': "this execution's AppContainer SID (derived, not built here)",
            'deny': 'everyone else'}


def launch_spec(argv, cwd, env):
    return {
        'argv': tuple(argv),
        'cwd': cwd,
        'env': {k: v for k, v in env.items() if k.upper() in ENV_ALLOWLIST},
        'job': 'kill_on_close',
        'start_suspended': True,
        'order': ('assign_to_job', 'resume'),
    }
