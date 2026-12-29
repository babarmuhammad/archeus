import ast
import pathlib
import types

from archeus.node import appcontainer_spec as spec
from archeus.node import broker, isolation, mxc

BINDING = types.SimpleNamespace(core_instance='core1', execution_id='exec1', process_seq=3)
SPEC_SOURCE = pathlib.Path(spec.__file__)
FORBIDDEN_KEYS = {'proxy_url', 'networkProxy', 'hostLoopback'}


def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _keys(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _keys(v)


def test_pipe_path_is_local_pipe_from_broker_name():
    path = spec.pipe_path(BINDING, 'n0nce')
    assert path == '\\\\.\\pipe\\' + broker.pipe_name(BINDING, 'n0nce')
    name = path[len('\\\\.\\pipe\\'):]
    assert name.startswith('archeus.pv20.broker.')
    assert ':' not in path
    assert '127.0.0.1' not in path
    assert not name.isdigit()


def test_the_pipe_admits_core_s_user_only_never_the_containers_sid():
    assert spec.pipe_acl() == {'allow': (('core-user', 0x12019F),), 'inherit': False}
    assert spec.pipe_sddl('S-1-5-21-1') == 'D:P(A;;GRGW;;;S-1-5-21-1)'


def test_capabilities_are_empty_and_no_internet_client():
    assert spec.CAPABILITIES == ()
    assert 'internetClient' not in repr(spec.pipe_acl())
    assert 'internetClient' not in repr(spec.launch_spec(['cli'], 'C:/w', {}))


def test_launch_spec_has_no_proxy_or_loopback_keys():
    launch = spec.launch_spec(['cli', '--x'], 'C:/w', {'PATH': 'p', 'SECRET': 's'})
    assert FORBIDDEN_KEYS.isdisjoint(set(_keys(launch)))
    assert FORBIDDEN_KEYS.isdisjoint(set(_keys(spec.pipe_acl())))


def test_launch_spec_is_job_suspended_and_env_allowlisted():
    launch = spec.launch_spec(['cli'], 'C:/w', {'PATH': 'p', 'SECRET': 's'})
    assert launch['argv'] == ('cli',)
    assert launch['cwd'] == 'C:/w'
    assert launch['env'] == {'PATH': 'p'}
    assert launch['job'] == 'kill_on_close'
    assert launch['start_suspended'] is True
    assert launch['order'] == ('assign_to_job', 'resume')


def test_module_imports_no_native_or_socket_modules():
    tree = ast.parse(SPEC_SOURCE.read_text(encoding='utf-8'))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or '')
            names.update(f'{node.module}.{a.name}' if node.module else a.name for a in node.names)
    for name in names:
        assert name not in ('socket', 'ctypes'), name
        assert not name.startswith(('socket.', 'ctypes.', 'archeus.node.win32')), name


def test_native_run_and_a4_stay_closed():
    assert mxc.NATIVE_RUN_ENABLED is False
    assert isolation.A4_ENFORCED is False
