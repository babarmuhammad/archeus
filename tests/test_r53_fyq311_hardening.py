"""R53 owner decisions built on branch pv20-fyq311: one red test per triaged defect."""

import pytest

from claude_sessions import config as _c


def test_a_cyclic_structure_is_refused_with_the_json_error_not_a_recursion_error(tmp_path):
    cyc = {'a': 1}
    cyc['self'] = cyc
    with pytest.raises(ValueError) as info:
        _c.write_json_atomic(str(tmp_path / 's.json'), cyc)
    assert not isinstance(info.value, RecursionError)
    assert 'Circular reference' in str(info.value)
    assert list(tmp_path.iterdir()) == []


def test_a_non_finite_dict_key_keeps_the_original_error_not_an_unnamed_key(tmp_path):
    with pytest.raises(ValueError) as info:
        _c.write_json_atomic(str(tmp_path / 's.json'), {float('nan'): 1})
    assert 'unnamed key' not in str(info.value)
    assert 'not JSON compliant' in str(info.value)


def test_workspace_without_status_is_refused_and_never_opens_the_tui(monkeypatch, capsys):
    import sys
    from claude_sessions import cli
    from claude_sessions import main as main_mod
    reached = []
    monkeypatch.setattr(main_mod, 'run', lambda: reached.append(1))
    monkeypatch.setattr(sys, 'argv', ['archeus', 'workspace', 'statuss'])
    with pytest.raises(SystemExit) as info:
        cli.dispatch(sys.argv)
    assert info.value.code == 2
    assert reached == []
    assert 'workspace' in capsys.readouterr().err


def test_a_non_ascii_verb_is_printed_on_an_ascii_stderr_without_a_crash(monkeypatch):
    import io
    import sys
    from claude_sessions import cli
    stderr = io.TextIOWrapper(io.BytesIO(), encoding='ascii')
    monkeypatch.setattr(sys, 'stderr', stderr)
    monkeypatch.setattr(sys, 'argv', ['archeus', 'caf\u00e9'])
    with pytest.raises(SystemExit) as info:
        cli.dispatch(sys.argv)
    assert info.value.code == 2
    stderr.flush()
    assert 'caf\\xe9' in stderr.buffer.getvalue().decode('ascii')


def _slow_probe(monkeypatch, calls, cost):
    import time
    from claude_sessions import omniroute

    def fake(base_url, mid, api_key='', timeout=20):
        calls.append(mid)
        time.sleep(min(cost, timeout))
        return False, None, 'boom'
    monkeypatch.setattr(omniroute, 'test_live', fake)
    monkeypatch.setattr(omniroute, 'load_alive', lambda: {})
    return omniroute


def test_no_probe_starts_when_the_budget_cannot_cover_the_one_second_floor(monkeypatch):
    calls = []
    omniroute = _slow_probe(monkeypatch, calls, 0.05)
    omniroute.probe_models('http://probe.invalid', ['a', 'b', 'c'], budget=0.06,
                           workers=1, skip={})
    assert calls == []


def test_a_wave_started_inside_the_budget_does_not_run_past_it(monkeypatch):
    import time
    calls = []
    omniroute = _slow_probe(monkeypatch, calls, 0.8)
    t = time.time()
    omniroute.probe_models('http://probe.invalid', ['a', 'b', 'c'], budget=1.0,
                           workers=1, skip={})
    assert time.time() - t < 1.25


def _relation():
    from archeus.core.domain import entities as E, ids
    return E.Relation(id=ids.new_id('relation'), src_kind='knowledge_item',
                      src_id=ids.new_id('knowledge_item'), rel='learned_from',
                      dst_kind='knowledge_item', dst_id=ids.new_id('knowledge_item'))


def test_rebuilt_relation_refuses_an_end_id_of_another_kind():
    from archeus.core.domain import entities as E, ids
    with pytest.raises(ValueError):
        E.rebuilt(_relation(), dst_id=ids.new_id('mission'))


def test_rebuilt_relation_refuses_a_malformed_end_id():
    from archeus.core.domain import entities as E
    with pytest.raises(ValueError):
        E.rebuilt(_relation(), dst_id='kno_not-a-ulid')


def test_a_glob_with_too_many_wildcards_is_refused_at_validation():
    from archeus.core.automation import matcher
    trig = {'kind': 'event', 'type': 'file.changed', 'where': {'path': {'glob': '*a' * 12 + 'b'}}}
    with pytest.raises(matcher.Invalid):
        matcher.validate_trigger(trig, {'file.changed'})


def test_a_long_payload_value_is_matched_on_its_whole_length():
    from archeus.core.automation import matcher
    trig = {'kind': 'event', 'type': 't', 'where': {'x': {'glob': 'a' * 200}}}
    assert matcher.matches(trig, 't', {'x': 'a' * 200})[0] is True
    assert matcher.matches(trig, 't', {'x': 'a' * 300})[0] is False


def test_create_project_refuses_an_unbounded_root_list_before_discovery(tmp_path, monkeypatch):
    from archeus.core.application import world
    from archeus.core.world import inspection

    def discover_reached(roots):
        raise AssertionError('discover walked %d roots' % len(roots))
    monkeypatch.setattr(inspection, 'discover', discover_reached)
    roots = [str(tmp_path / ('r%d' % n)) for n in range(2000)]
    with pytest.raises(ValueError, match='root'):
        world.create_project(None, actor=None, name='p', root_paths=roots)


def test_a_check_that_raises_becomes_a_problem_not_an_escape():
    from archeus.core import calls

    def broken(parsed):
        return parsed['missing']['key']
    assert calls._problems({'a': 1}, None, broken) == ['check raised KeyError']


def test_a_model_event_without_a_model_name_does_not_stop_the_tail():
    import time
    from archeus.core.execution import manager as M

    class Snap:
        events = [{'type': 'model'}]
        offset = 3

    class Adapter:
        def inspect(self, handle, offset):
            return Snap()
    mgr = M.ExecutionManager.__new__(M.ExecutionManager)
    p = {'adapter': Adapter(), 'handle': None, 'offset': 0, 'events': 0, 'lines': [],
         'reported': time.monotonic(), 'served': None}
    mgr._tail(None, p)
    assert p['offset'] == 3


def test_a_tick_pass_survives_one_execution_that_raises():
    from types import SimpleNamespace as NS
    from archeus.core.execution import manager as M
    mgr = M.ExecutionManager.__new__(M.ExecutionManager)
    bad, good = NS(id='exe_bad', mission_id=None), NS(id='exe_good', mission_id=None)
    mgr.node = NS(disarmed=lambda: False)
    mgr.broker = None
    mgr.usage = None
    mgr._clock = {k: __import__('time').monotonic() + 1e9 for k in ('accounts', 'usage', 'isolation')}
    mgr._read = lambda: ([bad, good], {})
    mgr._spend_caps = lambda missions: 0
    mgr._orphans = lambda ids, disarmed: 0

    def step(e, m, disarmed):
        if e is bad:
            raise KeyError('model')
        return True
    mgr._step = step
    assert mgr.tick() == 1


def test_an_os_error_while_resolving_a_cwd_is_not_inside_the_workdir(monkeypatch):
    import os
    from archeus.core.execution import manager as M

    def boom(path):
        raise OSError('no realpath')
    monkeypatch.setattr(os.path, 'realpath', boom)
    assert M._inside('some/cwd', 'some/work') is False
