from claude_sessions import ctxaudit
from claude_sessions.config import _KEEP_START, _KEEP_END


def test_protect_section_ignores_a_heading_inside_a_fence(tmp_path):
    """A `# comment` line inside a fenced block is code, not a heading, so the
    section is not split at it and the KEEP fence never lands inside the block."""
    md = tmp_path / 'CLAUDE.md'
    md.write_text('# proj\n\n## Deployment\nrun the deploy script\n```bash\n'
                  '# install deps\npip install x\n```\nthen tag\n\n## Other\nunrelated\n',
                  encoding='utf-8')
    assert ctxaudit.protect_section(str(md), 'deploy script') is True
    out = md.read_text(encoding='utf-8')
    body = out[out.index(_KEEP_START):out.index(_KEEP_END)]
    assert '```bash\n# install deps\npip install x\n```' in body
    assert 'then tag' in body
    assert '## Other' not in body
    assert ctxaudit.keep_regions(out) == 1
