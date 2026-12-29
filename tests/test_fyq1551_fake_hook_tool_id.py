"""fyq1551 (Qwen T-2757 F2): the fake agent is the in-tree producer of hook payloads; it must send
the tool call's id as tool_use_id, as a real agent does, so the exact-id path Core closes denied
calls by (manager._named) runs end to end in every fake-agent test."""
import json
from types import SimpleNamespace

from archeus.harnesses import fake_agent


def test_the_fake_agent_hook_payload_names_the_tool_call(monkeypatch):
    sent = []

    def run(cmd, input=None, **kw):
        sent.append(json.loads(input))
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    monkeypatch.setattr(fake_agent.subprocess, 'run', run)
    fake_agent.hook(['hook'], {'type': 'tool', 'id': 'toolu_7', 'name': 'Read',
                               'input': {'file_path': 'a.txt'}})
    assert sent[0]['tool_use_id'] == 'toolu_7'
