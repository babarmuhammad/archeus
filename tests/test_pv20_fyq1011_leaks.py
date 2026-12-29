"""P24 triage (Qwen T-2537 F1, T-2540 F5, T-2541 F1): text that leaves the
machine or is matched against secrets must be scrubbed first, everywhere."""
import json
from types import SimpleNamespace

from archeus.core.homes import Homes
from archeus.core.world import status

HOME = '/home/tester/.claude-work'


def test_the_inspection_list_scrubs_the_failure_text(monkeypatch):
    failure = 'cannot read ' + HOME + '/keys'
    insp = SimpleNamespace(entity=SimpleNamespace(failure=failure,
        to_dict=lambda: {'id': 'i1', 'failure': failure}),
        version=1, created_at='t', updated_at='t')
    monkeypatch.setattr(status.rows, 'get', lambda conn, cls, rid: object())
    monkeypatch.setattr(status.rows, 'where', lambda conn, cls, **kw: [insp])
    got = status.inspections(None, 'r1', homes=Homes([HOME], platform='linux'))
    assert HOME not in got[0]['failure']


def test_the_worklog_hook_scrubs_the_transcript_path_it_records(monkeypatch, tmp_path):
    from claude_sessions import events, worklog_hook
    seen = []
    monkeypatch.setattr(events, 'record', lambda *a, **kw: seen.append(kw.get('detail', '')))
    worklog_hook._capture(str(tmp_path), {'transcript_path': '/home/tester/.claude/x.jsonl'})
    assert seen and 'tester' not in seen[0]


def test_prompt_history_does_not_match_secrets_it_hides(tmp_path):
    from claude_sessions import clientstate
    (tmp_path / 'history.jsonl').write_text(
        json.dumps({'display': 'use key sk-abc123secretvalue', 'project': 'p',
                    'sessionId': 's', 'timestamp': 1}) + '\n', encoding='utf-8')
    assert clientstate.prompt_history('sk-abc', cfgdir=str(tmp_path)) == []
