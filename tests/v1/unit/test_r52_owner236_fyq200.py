"""R52 owner question 236: tools/verify_model_routing.py with no argument must not read the
newest transcript under the account home. CONFIG_PROJECTS is pointed at a temp dir here,
so the real account home is never opened, before or after the fix.
"""

import json
import sys

import pytest

from tools import verify_model_routing as V


@pytest.mark.xfail(strict=True, reason="owner question 236: main() with no argument reads the newest transcript")
def test_no_argument_never_reads_a_transcript(monkeypatch, capsys, tmp_path):
    projects = tmp_path / 'projects'
    projects.mkdir()
    (projects / 'only.jsonl').write_text(
        json.dumps({'type': 'assistant', 'message': {'model': 'deepseek-v3'}}) + '\n', encoding='utf-8')
    monkeypatch.setattr(V, 'CONFIG_PROJECTS', str(projects), raising=False)
    monkeypatch.setattr(sys, 'argv', ['verify'])
    with pytest.raises(SystemExit) as exc:
        V.main()
    out = capsys.readouterr().out
    assert exc.value.code not in (0, None), out
    assert 'TRANSCRIPT:' not in out
