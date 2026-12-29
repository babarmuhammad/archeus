import pytest

from claude_sessions import config as _c
from claude_sessions import ctxaudit, hooks, mcp, workspace


def test_fyq875_a_fence_around_a_machine_block_is_counted_once(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [])
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {})
    monkeypatch.setattr(mcp, '_mcp_ready', False, raising=False)
    monkeypatch.setattr(mcp, '_mcp_error', False, raising=False)
    monkeypatch.setattr(ctxaudit, 'tokens_estimate', lambda s: len(s))
    block = f'{_c._AUTOGEN_START}\n' + 'r' * 300 + f'\n{_c._AUTOGEN_END}\n'
    text = ('prose\n' + f'{_c._KEEP_START}\n# Deploy\n' + block + 'more\n'
            + f'{_c._KEEP_END}\n' + 'end\n')
    (tmp_path / 'CLAUDE.md').write_text(text, encoding='utf-8')
    by = {i['label']: i for i in ctxaudit.audit_items(str(tmp_path), None, {})}
    total = (by['CLAUDE.md · manual content']['tokens']
             + by['CLAUDE.md · protected (1 fenced)']['tokens']
             + by['CLAUDE.md · autogen (repos/commits)']['tokens'])
    assert total == len(text)


@pytest.mark.xfail(strict=True, reason='OWNER: the editor "Your prose" row counts fenced text and '
                   'the audit "manual content" row does not; owner picks one meaning, recommend the '
                   'audit meaning (prose outside KEEP fences) with the editor showing both')
def test_fyq875_owner_editor_prose_and_audit_manual_row_agree(tmp_path, monkeypatch):
    from claude_sessions import gui_api, memory
    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [])
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {})
    monkeypatch.setattr(mcp, '_mcp_ready', False, raising=False)
    monkeypatch.setattr(mcp, '_mcp_error', False, raising=False)
    monkeypatch.setattr(ctxaudit, 'tokens_estimate', lambda s: len(s))
    monkeypatch.setattr(memory, 'tokens_estimate', lambda s: len(s))
    monkeypatch.setattr(gui_api, '_known_project', lambda raw: str(tmp_path))
    (tmp_path / 'CLAUDE.md').write_text(f'prose\n{_c._KEEP_START}\n# Deploy\nfenced\n{_c._KEEP_END}\n',
                                        encoding='utf-8')
    prose = next(b for b in gui_api.api_claude_md_get({'path': str(tmp_path)}, None)['blocks']
                 if b['key'] == 'manual')
    audit = {i['label']: i for i in ctxaudit.audit_items(str(tmp_path), None, {})}
    assert prose['tokens'] == audit['CLAUDE.md · manual content']['tokens']
