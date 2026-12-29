"""fyq770: clientstate.prompt_history redacts the typed prompt before the cut,
the same order as automode.record and claude_md's preview lines."""
import json

from archeus.core.redact import redact
from claude_sessions import clientstate


def test_prompt_history_redacts_a_token_typed_into_a_prompt(tmp_path):
    secret = 'ghp_' + 'A' * 36
    assert redact(secret) != secret                 # the pattern is one redact knows
    row = {'display': 'deploy with ' + secret, 'project': 'p', 'sessionId': 's', 'timestamp': 1}
    (tmp_path / 'history.jsonl').write_text(json.dumps(row) + '\n', encoding='utf-8')
    got = clientstate.prompt_history(cfgdir=str(tmp_path))
    assert got and secret not in got[0]['text']
