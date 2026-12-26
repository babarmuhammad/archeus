"""Killing tests for the R52 eighth-wave mutants (tools/mutate_r52_i.py) that no
probe file kills: a non-string model id, a model offer with no window, a response
id that cannot be a set member, a stats cache from an older schema, and an operand
no OS can open on a held file command. Plain tests, Sandbox where a profile is read.
"""

import json
import os
from types import SimpleNamespace

from harness import Sandbox
from archeus.core.execution import canonical as C
from claude_sessions import config, sessions
from v1.unit.test_gaps27_core_execution_manager_a import _bare


def _assistant(msg_id, out_tokens):
    return {'type': 'assistant', 'timestamp': '2026-11-18T10:00:00Z',
            'message': {'id': msg_id, 'role': 'assistant', 'model': 'claude-sonnet-5',
                        'usage': {'input_tokens': 10, 'output_tokens': out_tokens,
                                  'cache_read_input_tokens': 0,
                                  'cache_creation_input_tokens': 0},
                        'content': [{'type': 'text', 'text': 'x'}]}}


def test_r52_hunt_r2_a_model_with_no_window_is_not_the_smallest_window():
    m = _bare()
    models = [SimpleNamespace(id='small', context_window=None),
              SimpleNamespace(id='big', context_window=200)]
    adapter = SimpleNamespace(capabilities=lambda ref: SimpleNamespace(models=models))
    e = SimpleNamespace(account_id=None, harness_id='h', model='other')
    assert m._window(e, adapter) == (200, 'harness_smallest')


def test_r52_hunt_r2_b_a_non_string_extra_model_id_is_not_listed(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    ids, _labels = config.models(5)
    assert 5 not in ids and '5' not in ids


def test_r52_hunt_r2_c_a_non_string_response_id_does_not_break_the_count(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    f = tmp_path / 'list-id.jsonl'
    f.write_text('\n'.join(json.dumps(_assistant(['msg_1'], 40)) for _ in range(2)) + '\n',
                 encoding='utf-8')
    stats = sessions._parse_session(str(f))
    assert stats['usage_by_model']['claude-sonnet-5']['out'] == 80


def test_r52_hunt_r2_d_a_stats_cache_from_an_older_schema_is_not_served(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    f = tmp_path / 'old-schema.jsonl'
    f.write_text(json.dumps(_assistant('msg_9', 40)) + '\n', encoding='utf-8')
    st = os.stat(f)
    stale = dict(sessions._EMPTY_STATS, count=999, usage_by_model={}, models=[])
    monkeypatch.setitem(sessions._info_cache, str(f), ((st.st_mtime_ns, st.st_size, 2), stale))
    assert sessions._parse_session(str(f))['count'] != 999


def test_r52_hunt_r2_e_an_operand_no_os_can_open_keeps_the_held_action(tmp_path):
    ctx = {'workdir': str(tmp_path), 'cwd': str(tmp_path), 'branch': None}
    (action,), unclassified = C.canonicalise_hook('Bash', {'command': 'rm ' + 'a' * 256}, ctx)[0]
    assert unclassified is False
    assert action.paths is None
