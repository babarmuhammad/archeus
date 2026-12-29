import pytest

from claude_sessions import config as _c
from claude_sessions import ctxaudit, mcp, statusline, workspace, hooks


@pytest.fixture
def quiet(monkeypatch):
    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [])
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {})
    monkeypatch.setattr(mcp, '_mcp_ready', False, raising=False)
    monkeypatch.setattr(mcp, '_mcp_error', False, raising=False)
    monkeypatch.setattr(ctxaudit, 'tokens_estimate', lambda s: len(s))


def _by(items):
    return {i['label']: i for i in items}


def test_fenced_text_is_counted_once(tmp_path, quiet):
    text = (f'prose line\n{_c._KEEP_START}\n{"k" * 300}\n{_c._KEEP_END}\nmore prose\n')
    (tmp_path / 'CLAUDE.md').write_text(text, encoding='utf-8')
    by = _by(ctxaudit.audit_items(str(tmp_path), None, {}))
    fenced = by['CLAUDE.md · protected (1 fenced)']['tokens']
    assert by['CLAUDE.md · manual content']['tokens'] + fenced == len(text)


def test_mcp_row_stays_while_the_check_is_unanswered(tmp_path, quiet):
    rows = [i for i in ctxaudit.audit_items(str(tmp_path), None, {})
            if i['label'].startswith('MCP')]
    assert rows and rows[0]['tokens'] is None


def test_mcp_row_stays_when_the_check_failed(tmp_path, quiet, monkeypatch):
    monkeypatch.setattr(mcp, '_mcp_ready', True, raising=False)
    monkeypatch.setattr(mcp, '_mcp_error', True, raising=False)
    rows = [i for i in ctxaudit.audit_items(str(tmp_path), None, {})
            if i['label'].startswith('MCP')]
    assert rows and rows[0]['tokens'] is None


def test_rule_label_is_cleaned_like_the_hook_rows(tmp_path, quiet):
    rules = tmp_path / '.claude' / 'rules'
    rules.mkdir(parents=True)
    try:
        (rules / 'ev‮il.md').write_text('x', encoding='utf-8')
    except OSError:
        pytest.skip('filesystem refuses the bidi override in a file name')
    labels = [i['label'] for i in ctxaudit.audit_items(str(tmp_path), None, {})
              if i['label'].startswith('rule ')]
    assert labels and all('‮' not in l for l in labels)


def test_effort_level_is_cleaned_before_it_is_shown():
    out = statusline._mode_bit({'effort': {'level': 'x\x1b]0;evil\x07y'}})
    assert 'evil' not in out
    assert '\x07' not in out
