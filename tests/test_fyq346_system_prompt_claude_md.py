from claude_sessions import system_prompt


def test_claude_md_context_is_read_and_capped_at_3000_chars(tmp_path):
    (tmp_path / 'CLAUDE.md').write_text('a' * 5000 + 'TAIL', encoding='utf-8')

    assert system_prompt._read_claude_md(str(tmp_path)) == 'a' * 3000


def test_missing_claude_md_reads_as_empty(tmp_path):
    assert system_prompt._read_claude_md(str(tmp_path)) == ''
