"""output.read redacts the tail itself, whatever the adapter hands it (M22 of tools/mutate_p16.py).

The harness adapter already redacts every string it reads (base.read_stream), so the seams
test passes with output.read's own redact_json removed. This test feeds raw, unredacted
events through a fake adapter, so only output.read can mask the secret.
"""

import json
import os

from archeus.core.domain import entities, ids
from archeus.core.execution import output
from archeus.harnesses import base
from archeus.infra.paths import ExecPaths


class RawAdapter:
    def inspect(self, handle, offset=0):
        with open(ExecPaths(handle.execution_id).stream, 'rb') as f:
            f.seek(offset)
            data = f.read()
        end = data.rfind(b'\n') + 1
        events = [json.loads(line) for line in data[:end].splitlines() if line.strip()]
        return base.Snapshot(tuple(events), offset + end)


def test_the_tail_read_masks_a_secret_the_adapter_did_not_redact(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    exe = entities.Execution(id=ids.new_id('execution'), task_id=ids.new_id('task'),
                             mission_id=ids.new_id('mission'), harness_id='fake',
                             pid=os.getpid(), create_time=1.0)
    secret = 'sk-' + 'q' * 24
    p = ExecPaths(exe.id)
    os.makedirs(p.dir, exist_ok=True)
    with open(p.stream, 'w', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'text', 'text': 'plain words ' + secret + ' tail'}) + '\n')
        f.write(json.dumps({'type': 'text', 'text': 'nothing to hide here'}) + '\n')

    got = output.read(exe, RawAdapter())

    assert got['available'] and len(got['events']) == 2
    assert secret not in json.dumps(got)
    assert got['events'][0]['text'] == 'plain words [redacted] tail'
    assert got['events'][1]['text'] == 'nothing to hide here'
