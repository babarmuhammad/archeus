"""fyq190 hunt probes for claude_sessions hooks, mcp, connections, agents, skills,
lessons, stats and usage. Every file lives under tmp_path; no account home, no
credential file, no network."""
import pytest


@pytest.mark.xfail(strict=True, reason="agents.write_agent_raw with a category re-emits the frontmatter "
                   "through parse/write_agent, which drops block-list tools and folded description lines")
def test_category_filing_keeps_block_list_tools_and_folded_description(monkeypatch, tmp_path):
    from claude_sessions import agents
    agents_dir = str(tmp_path / 'agents')
    monkeypatch.setattr(agents, 'user_agents_dir', lambda: agents_dir)
    md = ('---\nname: rev\ndescription: >\n  Reviews diffs for\n  security issues\n'
          'tools:\n  - Read\n  - Grep\nmodel: sonnet\n---\n\nBody line\n')

    r = agents.write_agent_raw(md, 'rev', scope='user', category='Review')

    assert r['ok'] is True, r
    with open(r['path'], encoding='utf-8') as f:
        text = f.read()
    assert 'Reviews diffs for' in text and 'security issues' in text
    assert '  - Read' in text and '  - Grep' in text
    assert 'category: Review' in text
