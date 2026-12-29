"""The context audit names prompt habits that current models no longer need."""

import pytest

from claude_sessions import ctxaudit


@pytest.mark.parametrize('text,says', [
    ('IMPORTANT: a\nYou MUST b\nNEVER c', ['3 words in capitals (IMPORTANT, MUST, NEVER)']),
    ('NEVER push to main. ALWAYS sign.', []),
    ('Think hard about the plan.', ['"think hard"']),
    ('I think hardware matters.', []),
    ('```\nMUST MUST MUST ultrathink\n```\nuse `NEVER` and `ALWAYS` and `MUST`', []),
    ('', [])])
def test_only_shouting_and_think_hard_are_named(text, says):
    got = ctxaudit.dated_habits(text)
    assert len(got) == len(says)
    assert all(g.startswith(s) for g, s in zip(got, says))


def test_the_audit_puts_the_warning_on_the_file_that_holds_it(tmp_path, monkeypatch):
    from claude_sessions import workspace
    shout = 'MUST a. NEVER b. ALWAYS c.\n'
    project, folder = tmp_path / 'p', tmp_path / 'f'
    (project / '.claude' / 'rules').mkdir(parents=True)
    folder.mkdir()
    (project / 'CLAUDE.md').write_text('# Compact instructions\n' + shout, encoding='utf-8')
    (project / '.claude' / 'rules' / 'r.md').write_text(shout, encoding='utf-8')
    (folder / 'system-prompt.txt').write_text('calm\n', encoding='utf-8')
    (tmp_path / 'global.md').write_text(shout, encoding='utf-8')
    monkeypatch.setattr(workspace, '_global_md_paths',
                        lambda: [('default', str(tmp_path / 'global.md'))])
    items = ctxaudit.audit_items(str(project), str(folder), settings={})
    named = [i['label'] for i in items if any('in capitals' in w for w in i['warnings'])]
    assert named == ['CLAUDE.md · manual content', 'global ~/.claude/CLAUDE.md', 'rule r.md']
