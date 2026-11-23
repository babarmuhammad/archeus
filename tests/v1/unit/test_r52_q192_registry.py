"""Q192: a corrupt line in the process registry is skipped, counted in the log,
and the e-stop still ends the valid entries (owner decision, round 52)."""
import json
import logging

from archeus.node import local
from archeus.node.local import LocalNode


def _spawn(execution_id, pid):
    return json.dumps({'op': 'spawn', 'execution_id': execution_id, 'process_seq': 1,
                       'pid': pid, 'create_time': 1.0}, sort_keys=True)


def test_a_corrupt_registry_line_is_skipped_counted_and_the_estop_kills_the_rest(
        monkeypatch, tmp_path, caplog):
    reg = tmp_path / 'processes.jsonl'
    reg.write_text('\n'.join([_spawn('exe_a', 11), '{"op": "spawn", "execution_id": ',
                              _spawn('exe_b', 22)]) + '\n', encoding='utf-8')
    monkeypatch.setattr(local, 'processes_registry', lambda: str(reg))
    monkeypatch.setattr(LocalNode, 'engage_estop', staticmethod(lambda: None))
    killed_pids = []
    monkeypatch.setattr(local.proc, 'kill_pid_tree',
                        lambda pid, create_time: killed_pids.append(pid) or True)
    caplog.set_level(logging.WARNING, logger=local.__name__)

    killed, gone = LocalNode.estop_without_core()

    assert sorted(killed_pids) == [11, 22] and gone == []
    assert [x['execution_id'] for x in killed] == ['exe_a', 'exe_b']
    assert any('1 corrupt line' in r.getMessage() for r in caplog.records)
