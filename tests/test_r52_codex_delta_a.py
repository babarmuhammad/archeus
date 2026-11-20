"""R52 Codex delta probes (CODEX-REVIEW-r52-int29-delta2 findings 2, 3, 4).

Each probe states the correct behaviour and is a strict xfail until its fix
lands. Everything runs under tmp_path or Sandbox; no account home is read and
set_domain is pointed at tmp_path with no tracked files.
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))

from harness import Sandbox  # noqa: E402
from claude_sessions import sessions, skills  # noqa: E402
from tools import set_domain as SD  # noqa: E402


def _write_skill(folder, body):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'SKILL.md').write_text('---\nname: %s\ndescription: x\n---\n%s\n'
                                     % (folder.name, body), encoding='utf-8')
    return folder


# ── finding 2: updating an installed skill named 'previous' ─────────────────

@pytest.mark.xfail(strict=True, reason="F2: install_skill backs the old copy up to staged/'previous', "
                   "which is the staged new copy of a skill named 'previous', so os.replace fails "
                   "and install returns ''")
def test_f2_updating_an_installed_skill_named_previous_succeeds(tmp_path):
    src = _write_skill(tmp_path / 'src' / 'previous', 'NEW')
    root = tmp_path / 'root'
    _write_skill(root / 'previous', 'OLD')
    dest = skills.install_skill(str(src), str(root))
    assert dest == str(root / 'previous')
    assert (root / 'previous' / 'SKILL.md').read_text(encoding='utf-8').endswith('NEW\n')


# ── finding 3: punycode hostnames (consecutive interior hyphens) ─────────────

@pytest.fixture
def repo(monkeypatch, tmp_path):
    monkeypatch.setattr(SD, 'ROOT', str(tmp_path))
    monkeypatch.setattr(SD, 'SKIP', set())
    monkeypatch.setattr(SD, 'tracked_text_files', lambda: [])
    return tmp_path


@pytest.mark.xfail(strict=True, reason="F3: set_domain's host regex allows only single interior hyphens, "
                   "so xn--bcher-kva.de exits 2 with 'does not look like a bare hostname'")
def test_f3_punycode_host_with_double_hyphen_is_accepted(repo, capsys):
    assert SD.main(['set_domain.py', 'xn--bcher-kva.de']) != 2


# ── finding 4: metadata of a repeated response block ─────────────────────────

def _block(msg_id, block_ts, text):
    return {'type': 'assistant', 'timestamp': block_ts,
            'message': {'id': msg_id, 'role': 'assistant', 'model': 'claude-sonnet-5',
                        'usage': {'input_tokens': 1, 'output_tokens': 100,
                                  'cache_read_input_tokens': 0, 'cache_creation_input_tokens': 0},
                        'content': [{'type': 'text', 'text': text}]}}


@pytest.mark.xfail(strict=True, reason="F4: _parse_session skips the second block of a response before "
                   "_fold_claude sees it, so last_ts stays at the first block's 23:59")
def test_f4_repeated_response_block_moves_last_ts_to_its_own_timestamp(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    f = tmp_path / 'split-day.jsonl'
    rows = [_block('msg_day', '2026-11-18T23:59:00Z', 'first'),
            _block('msg_day', '2026-11-19T00:01:00Z', 'second')]
    f.write_text('\n'.join(json.dumps(r) for r in rows) + '\n', encoding='utf-8')
    stats = sessions._parse_session(str(f))
    assert stats['last_ts'] == sessions._iso_to_epoch('2026-11-19T00:01:00Z')
    assert stats['usage_by_model']['claude-sonnet-5']['out'] == 100
