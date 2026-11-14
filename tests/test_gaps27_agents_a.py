"""T-1780 · Probe the frontmatter, BOM, library-ref and listing branches of claude_sessions/agents.py.

Source lines (claude_sessions/agents.py at branch pv20-fxm7):
 1. :36-52    a UTF-8 BOM before the opening fence hides all frontmatter     (xfail)
 2. :862-878  apply_descriptions_dir rewrites a BOM file and duplicates its frontmatter (xfail)
 3. :475-481  find_library_agent resolves '..' inside the name part          (xfail)
 4. :596-640  sync_project_agents copies a file reached by a traversal ref   (xfail)
 5. :72-84    list_agents lists a directory named *.md as an agent           (xfail)
 6. :82       list_agents keeps an empty name: field instead of the file stem (xfail)
 7. :36-52    a CRLF agent file parses to LF metadata and an LF body         (pass)
 8. :39       non-UTF-8 bytes are dropped and the valid metadata survives    (pass)

Everything is written under tmp_path through harness.Sandbox, which repoints the
config root, the user profile and the library. No real home is read or written.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from harness import Sandbox
from claude_sessions import agents

BOM = b'\xef\xbb\xbf'
AGENT_TEXT = '---\nname: bom-agent\ndescription: Use when x.\n---\n\nBody.\n'


def _proj(tmp_path):
    p = tmp_path / 'proj'
    p.mkdir()
    return p


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/agents.py:39-43 parse_agent opens with '
                          'plain utf-8, keeps the BOM, and startswith(---) is False')
def test_a_bom_prefixed_agent_keeps_its_frontmatter(monkeypatch, tmp_path):
    """agents.py:39-43 — PowerShell 5.1 `Set-Content -Encoding utf8` writes a BOM,
    and the house tools use it. parse_agent opens with plain utf-8, so the BOM
    stays in the text, `startswith('---')` is False, and every field is lost."""
    Sandbox(monkeypatch, tmp_path)
    p = tmp_path / 'bom.md'
    p.write_bytes(BOM + AGENT_TEXT.encode('utf-8'))

    meta, body = agents.parse_agent(str(p))

    assert meta == {'name': 'bom-agent', 'description': 'Use when x.'}, meta
    assert body == 'Body.\n', repr(body)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/agents.py:874-877 apply_descriptions_dir '
                          'calls parse_agent (:39-43 drops the frontmatter of a BOM file), '
                          'so write_agent re-emits only description and the original '
                          'frontmatter is pushed into the body')
def test_rewriting_a_description_in_a_bom_file_keeps_its_name(monkeypatch, tmp_path):
    """agents.py:862-878 — the docstring promises a bad rewrite damages one field.
    On a BOM file the name is dropped from the frontmatter and the old block is
    left inside the body, so the agent loses its identity."""
    Sandbox(monkeypatch, tmp_path)
    d = tmp_path / 'lib'
    d.mkdir()
    p = d / 'bom-agent.md'
    p.write_bytes(BOM + AGENT_TEXT.encode('utf-8'))

    done = agents.apply_descriptions_dir(str(d), {'bom-agent': 'New description here.'})

    assert done == ['bom-agent'], done
    meta, _body = agents._parse_md(p.read_text(encoding='utf-8'))
    assert meta.get('name') == 'bom-agent', meta
    assert meta.get('description') == 'New description here.', meta


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/agents.py:477-481 find_library_agent '
                          'joins the name part after split(/) with no containment check, '
                          'so cat/../../x resolves to a file outside the library')
def test_a_traversal_ref_does_not_resolve_outside_the_library(monkeypatch, tmp_path):
    """agents.py:475-481 — a ref is 'category/name'. The name part must stay inside
    the category folder. Refs come from the session agent API (gui_api.py:1893)."""
    sb = Sandbox(monkeypatch, tmp_path)
    (sb.agents_lib / 'cat').mkdir(parents=True)
    (tmp_path / 'secret.md').write_text('---\nname: secret\n---\nsecret\n', encoding='utf-8')

    assert agents.find_library_agent('cat/../../secret') is None


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/agents.py:477-481 and :633-635 copy a '
                          'file that a traversal ref names outside the library into '
                          'the project .claude/agents')
def test_syncing_a_traversal_ref_copies_nothing_from_outside(monkeypatch, tmp_path):
    """agents.py:596-640 — sync_project_agents copies whatever find_library_agent
    returns, under its basename. A ref cannot be allowed to pull a foreign .md
    into a project."""
    sb = Sandbox(monkeypatch, tmp_path)
    (sb.agents_lib / 'cat').mkdir(parents=True)
    (tmp_path / 'secret.md').write_text('---\nname: secret\n---\nsecret\n', encoding='utf-8')
    proj = _proj(tmp_path)

    n = agents.sync_project_agents(str(proj), ['cat/../../secret'], routed=False)

    assert n == 0, n
    assert not (proj / '.claude' / 'agents' / 'secret.md').exists()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/agents.py:78-83 list_agents does not '
                          'check that a *.md entry is a file, so a directory is listed')
def test_a_directory_named_like_an_agent_is_not_listed(monkeypatch, tmp_path):
    """agents.py:72-84 — parse_agent treats a directory as not-an-agent (see the
    existing test that pins parse_agent(dir) == ({}, '')), so the listing must not
    report it either."""
    Sandbox(monkeypatch, tmp_path)
    scope = tmp_path / 'scope'
    scope.mkdir()
    (scope / 'ghost.md').mkdir()

    assert agents.list_agents(str(scope)) == [], agents.list_agents(str(scope))


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/agents.py:82 list_agents uses '
                          "meta.get('name', stem), so an empty `name:` gives '' while "
                          'build_agents_json (:555) falls back to the stem with `or`')
def test_an_empty_name_field_falls_back_to_the_file_stem(monkeypatch, tmp_path):
    """agents.py:82 — an agent written as `name:` with no value must be listed under
    its file stem, the same way build_agents_json treats it."""
    Sandbox(monkeypatch, tmp_path)
    scope = tmp_path / 'scope'
    scope.mkdir()
    (scope / 'stem.md').write_text('---\nname:\ndescription: Use when y.\n---\n\nBody\n',
                                   encoding='utf-8')

    listed = agents.list_agents(str(scope))

    assert [name for name, *_ in listed] == ['stem'], listed


def test_a_crlf_agent_file_parses_to_plain_metadata_and_body(monkeypatch, tmp_path):
    """agents.py:36-52 — Windows checkouts and editors write CRLF. Plain-text open
    translates the line endings, so the fence search and the body split still work."""
    Sandbox(monkeypatch, tmp_path)
    p = tmp_path / 'crlf.md'
    p.write_bytes(b'---\r\nname: crlf\r\ndescription: Use when z.\r\ntools: Read, Grep\r\n'
                  b'---\r\n\r\nBody line.\r\n')

    meta, body = agents.parse_agent(str(p))

    assert meta == {'name': 'crlf', 'description': 'Use when z.', 'tools': 'Read, Grep'}, meta
    assert body == 'Body line.\n', repr(body)


def test_non_utf8_bytes_are_dropped_and_valid_metadata_survives(monkeypatch, tmp_path):
    """agents.py:39 — errors='ignore' is the reader's contract: a stray byte in a
    description must not hide the name or raise out of the agents menu."""
    Sandbox(monkeypatch, tmp_path)
    p = tmp_path / 'latin.md'
    p.write_bytes(b'---\nname: lat\ndescription: caf\xe9 ok\n---\nBody\n')

    meta, body = agents.parse_agent(str(p))

    assert meta['name'] == 'lat', meta
    assert 'ok' in meta['description'] and '�' not in meta['description'], meta
    assert body == 'Body\n', repr(body)
