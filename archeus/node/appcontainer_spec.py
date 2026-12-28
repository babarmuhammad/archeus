"""Launch and pipe spec for one AppContainer execution, as plain data.

Nothing here creates a profile, opens a pipe, changes an ACL or launches a process.
The native side reads these values later (ADR-0054 slices 4 and up).
"""
import ntpath
import os

from archeus.node import broker

CAPABILITIES = ()
#: what base._isolated_env and base._verifier_env build, without the broker's three loopback
#: variables (ADR-0054 decision 3) and the fake harness's ARCHEUS_HOOK_CMD. Without the three
#: home folders Windows refuses to start the container (error 203, N-a run 1).
#: appcontainer_boundary checks where the folders point
ENV_ALLOWLIST = ('PATH', 'SYSTEMROOT', 'TEMP', 'TMP', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA',
                 'HOME', 'HOMEDRIVE', 'HOMEPATH', 'CLAUDE_CONFIG_DIR', 'WINDIR', 'SYSTEMDRIVE',
                 'COMSPEC', 'ARCHEUS_EXECUTION_ID', 'ARCHEUS_HOME', 'ARCHEUS_HOOK_TOKEN',
                 'GIT_CONFIG_NOSYSTEM', 'GIT_TERMINAL_PROMPT', 'GIT_ASKPASS',
                 'GIT_CONFIG_COUNT', 'GIT_CONFIG_KEY_0', 'GIT_CONFIG_VALUE_0')

#: what `base.BrokerLaunch.env` sets, kept for a child that has the relay's pipe and no other:
#: the list above drops them
BROKER_ENV = ('ANTHROPIC_BASE_URL', 'ANTHROPIC_AUTH_TOKEN',
              'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC')

#: the relay's exit code when it could not run the program it was given (relay.cs)
RELAY_FAILED = 250

#: FILE_GENERIC_READ | FILE_GENERIC_WRITE: what GR and GW of pipe_sddl are expected to map to
#: on a pipe (from memory; N-b2 compared the SDDL text, not the raw mask)
PIPE_RIGHTS = 0x12019F


def pipe_path(b, nonce):
    return '\\\\.\\pipe\\' + broker.pipe_name(b, nonce)


def pipe_acl():
    """One entry, for Core's own user. The container's SID is not admitted: Core opens both
    ends and hands the client end to one program (owner Q474, Q487; probes N-c2, N-b2)."""
    return {'allow': (('core-user', PIPE_RIGHTS),), 'inherit': False}


def pipe_sddl(user_sid):
    return 'D:P(A;;GRGW;;;%s)' % user_sid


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
