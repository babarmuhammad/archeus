"""T-1310: the highest-risk uncovered branches of archeus claude_sessions/mcp.py,
the card slice 171-200 inclusive at tip 51f4af3f — `update_global_claude_md_mcp`
(its `def` at line 176 and its `return _c.write_atomic(...)` at line 217 in this
checkout, 483f141; the card tip numbers 171-200 name the same statements, the
citations below are the lines of THIS tree, verified against the source).

The ten selected branches, denial and fail-closed first, then boundaries, then
error paths (card probe number first):

 1. mcp.py:194-200  an existing file that cannot be read (PermissionError) is
                    refused: no write_atomic call at all, bytes unchanged
 2. mcp.py:199-200  any other read exception (EIO here) is refused the same way,
                    never replaced by an empty context
 3. mcp.py:207-209  two complete same-name pairs: safe refusal — the update
                    returns False, writes nothing, and no stale duplicate
                    managed section survives (card probe 5)
 4. mcp.py:204-205  END before START is refused and the manual text is preserved
                    byte-for-byte (card probe 4)
 5. mcp.py:204-205  START without END is refused and nothing is appended
                    (odd marker count, card probe 6)
 6. mcp.py:204-205  END without START is refused and the manual bytes survive
                    (orphan-END marker count, card probe 7)
 7. mcp.py:193-194, 214-215, 217  a missing file gets the header plus one
                    complete named section, through the atomic writer only
                    (card probe 3)
 8. mcp.py:206-211  one well-ordered pair is replaced with prefix and suffix,
                    including an adjacent other MCP section, untouched and
                    byte-exact outside the pair (card probe 8)
 9. mcp.py:184-191, 212-213  an empty tools doc and a non-ASCII (\\w) name
                    produce one matching sentinel pair, and a repeated update
                    leaves one pair with the surrounding prose intact
                    (card probe 10)
10. mcp.py:217     a False from the atomic writer is returned as False, with no
                    fallback plain write (card probe 9)

Every probe is a fake or a tmp_path file: the global CLAUDE.md is pointed at a
path under tmp_path through `config.global_claude_md_for`, the read-error probes
replace `builtins.open` for that one path only, and the write probes spy
`config.write_atomic` (whose real body uses os.open/os.replace, not open). No
real user home, no credential file, no subprocess, no network, no Windows-only
API. These probes target named branches of this slice; they are not a coverage
measurement.
"""
import builtins
import errno
import os

import pytest

from claude_sessions import config as _c
from claude_sessions import mcp as mcp_mod


_REAL_OPEN = builtins.open


def _start(name):
    return f'<!-- MCP:{name}:START -->'


def _end(name):
    return f'<!-- MCP:{name}:END -->'


@pytest.fixture
def md(tmp_path, monkeypatch):
    """The one global CLAUDE.md this module may touch, under tmp_path."""
    path = str(tmp_path / 'home' / 'CLAUDE.md')
    os.makedirs(os.path.dirname(path))
    monkeypatch.setattr(_c, 'global_claude_md_for', lambda cfgdir=None: path)
    return path


def _write(path, text):
    with _REAL_OPEN(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def _read(path):
    with _REAL_OPEN(path, encoding='utf-8') as f:
        return f.read()


def _fail_reads_of(path, exc):
    target = os.path.normcase(os.path.abspath(path))

    def fake_open(file, *a, **k):
        if os.path.normcase(os.path.abspath(str(file))) == target:
            raise exc
        return _REAL_OPEN(file, *a, **k)
    return fake_open


def _spy_writes(monkeypatch):
    writes = []

    def spy(path, text, mode=None):
        writes.append((path, text))
        return _REAL_WRITE(path, text, mode)
    monkeypatch.setattr(_c, 'write_atomic', spy)
    return writes


_REAL_WRITE = _c.write_atomic


def test_an_unreadable_existing_file_is_refused_and_left_as_it_was(md, monkeypatch):
    """Branch: mcp.py:194-200 (card probe 1) with PermissionError. The file's
    text is unknown, so
    it is not ours to replace: no write, and the bytes stay exactly the same."""
    original = '# Mine\nKEEP THIS\n'
    _write(md, original)
    writes = _spy_writes(monkeypatch)
    monkeypatch.setattr(builtins, 'open',
                        _fail_reads_of(md, PermissionError(errno.EACCES, 'synthetic')))
    assert mcp_mod.update_global_claude_md_mcp('svc', 'NEW DOC', os.path.dirname(md)) is False
    monkeypatch.setattr(builtins, 'open', _REAL_OPEN)
    assert writes == []
    assert _read(md) == original


def test_any_other_read_error_refuses_and_never_substitutes_an_empty_context(md, monkeypatch):
    """Branch: mcp.py:199-200 `except Exception:` / `return False` (card probe 2).
    A read that fails for any other
    reason must not be treated as an empty file, which would overwrite it."""
    original = '# Mine\nKEEP THIS TOO\n'
    _write(md, original)
    writes = _spy_writes(monkeypatch)
    monkeypatch.setattr(builtins, 'open',
                        _fail_reads_of(md, OSError(errno.EIO, 'synthetic')))
    assert mcp_mod.update_global_claude_md_mcp('svc', 'NEW DOC', os.path.dirname(md)) is False
    monkeypatch.setattr(builtins, 'open', _REAL_OPEN)
    assert writes == []
    assert _read(md) == original


def test_a_missing_file_gets_the_header_and_one_complete_section(md, monkeypatch):
    """Branch: mcp.py:193-194, 214-215, 217 (card probe 3). No file yet: the
    header plus exactly one named
    section, written through the atomic writer."""
    writes = _spy_writes(monkeypatch)
    assert mcp_mod.update_global_claude_md_mcp('svc', 'NEW DOC', os.path.dirname(md)) is True
    assert len(writes) == 1 and writes[0][0] == md
    text = writes[0][1]
    assert text.startswith('# Global Claude Context\n')
    assert text.count(_start('svc')) == 1 and text.count(_end('svc')) == 1
    assert text.index(_start('svc')) < text.index('NEW DOC') < text.index(_end('svc'))
    assert _read(md) == text


def test_end_before_start_is_refused_and_the_manual_text_is_preserved(md, monkeypatch):
    """Branch: mcp.py:204-205 `if not well_formed(...): return False` (card
    probe 4). The markers are out of order, so the
    rewrite is refused: the manual lines keep their order and nothing is added."""
    original = (f'MANUAL-A\n{_end("svc")}\nMANUAL-B\n{_start("svc")}\n'
                f'MANUAL-C\n')
    _write(md, original)
    writes = _spy_writes(monkeypatch)
    assert mcp_mod.update_global_claude_md_mcp('svc', 'NEW DOC', os.path.dirname(md)) is False
    assert writes == []
    assert _read(md) == original


def test_two_complete_same_name_pairs_never_leave_a_stale_duplicate(md, monkeypatch):
    """Branch: mcp.py:207-209 `if block_span(existing[span[1]:], ...): return
    False`. Two complete pairs with the same name are ambiguous — which one is
    ours? — so the source refuses: the file is not ours to rewrite any more than
    an unreadable one is. The verified contract of this tree is the strict one:
    False, zero write_atomic calls, bytes untouched. Removing or narrowing the
    207-209 guard would replace the first pair and leave the second stale pair
    (two STARTs) or otherwise rewrite the file, and this probe fails then."""
    original = (f'{_start("svc")}\n## MCP: svc\nSTALE ONE\n{_end("svc")}\n'
                f'GAP\n'
                f'{_start("svc")}\n## MCP: svc\nSTALE TWO\n{_end("svc")}\n')
    _write(md, original)
    writes = _spy_writes(monkeypatch)
    ok = mcp_mod.update_global_claude_md_mcp('svc', 'NEW DOC', os.path.dirname(md))
    assert ok is False, 'an ambiguous duplicate same-name pair must be refused, ok=%r' % (ok,)
    assert writes == [], 'the ambiguous duplicate pair was rewritten, not refused'
    assert _read(md) == original, 'a stale duplicate managed section did not survive intact'


def test_start_without_end_is_refused_and_nothing_is_appended(md, monkeypatch):
    """Branch: mcp.py:204-205 well_formed, odd marker count (card probe 6). A
    START with no END is a malformed block. The file is
    not rewritten: no second START and no appended section."""
    original = f'MANUAL-A\n{_start("svc")}\nHALF BLOCK\nMANUAL-B\n'
    _write(md, original)
    writes = _spy_writes(monkeypatch)
    assert mcp_mod.update_global_claude_md_mcp('svc', 'NEW DOC', os.path.dirname(md)) is False
    assert writes == []
    assert _read(md) == original


def test_end_without_start_is_refused_and_the_manual_bytes_survive(md, monkeypatch):
    """Branch: mcp.py:204-205 well_formed, orphan-END marker count (card probe
    7). An orphan END is refused. The manual bytes survive
    exactly and no section is appended after them."""
    original = f'MANUAL-A\n{_end("svc")}\nMANUAL-B'
    _write(md, original)
    writes = _spy_writes(monkeypatch)
    assert mcp_mod.update_global_claude_md_mcp('svc', 'NEW DOC', os.path.dirname(md)) is False
    assert writes == []
    assert _read(md) == original


OTHER_SECTION = f'{_start("other")}\n## MCP: other\nOTHER DOC\n{_end("other")}\n'


def _one_pair_file():
    return (f'PROSE-BEFORE\n{_start("svc")}\n## MCP: svc\nOLD DOC\n'
            f'{_end("svc")}\n{OTHER_SECTION}PROSE-AFTER\n')


def test_one_well_ordered_pair_is_replaced_and_the_neighbour_section_survives(md):
    """Branch: mcp.py:206-211 `existing[:span[0]] + section + existing[span[1]:]`
    (card probe 8). The prose before, the prose after, and an adjacent other MCP
    section keep
    their content; only the svc doc changes."""
    _write(md, _one_pair_file())
    assert mcp_mod.update_global_claude_md_mcp('svc', 'NEW DOC', os.path.dirname(md)) is True
    text = _read(md)
    assert text.startswith('PROSE-BEFORE\n')
    assert text.endswith('PROSE-AFTER\n')
    assert text.count(OTHER_SECTION) == 1
    assert 'NEW DOC' in text and 'OLD DOC' not in text
    assert text.count(_start('svc')) == 1 and text.count(_end('svc')) == 1


def test_one_well_ordered_pair_replacement_is_byte_exact_outside_the_pair(md):
    """Branch: mcp.py:211 `existing[span[1]:]` (card probe 8, byte-exact half).
    Everything outside the pair must
    be byte-identical after the replacement."""
    _write(md, _one_pair_file())
    assert mcp_mod.update_global_claude_md_mcp('svc', 'NEW DOC', os.path.dirname(md)) is True
    expected = (f'PROSE-BEFORE\n{_start("svc")}\n## MCP: svc\nNEW DOC\n'
                f'{_end("svc")}\n{OTHER_SECTION}PROSE-AFTER\n')
    assert _read(md) == expected


def test_a_refused_atomic_write_returns_false_with_no_fallback_write(md, monkeypatch):
    """Branch: mcp.py:217 `return _c.write_atomic(...)` (card probe 9). A False
    from the atomic
    writer is the answer; there is no second, plain write that could leave a
    truncated file."""
    original = '# Mine\nKEEP\n'
    _write(md, original)
    calls = []
    monkeypatch.setattr(_c, 'write_atomic', lambda path, text, mode=None: calls.append(path) or False)
    plain = []
    monkeypatch.setattr(builtins, 'open', _spy_open(md, plain))
    assert mcp_mod.update_global_claude_md_mcp('svc', 'NEW DOC', os.path.dirname(md)) is False
    monkeypatch.setattr(builtins, 'open', _REAL_OPEN)
    assert calls == [md]
    assert plain == []
    assert _read(md) == original


def _spy_open(path, log):
    target = os.path.normcase(os.path.abspath(path))

    def fake_open(file, mode='r', *a, **k):
        if os.path.normcase(os.path.abspath(str(file))) == target and 'w' in mode:
            log.append(mode)
        return _REAL_OPEN(file, mode, *a, **k)
    return fake_open


def test_an_empty_doc_and_a_non_ascii_name_keep_one_pair_across_updates(md):
    """Branch: mcp.py:184-191 sentinel construction (card probe 10) and 206-211
    re-tag. An empty
    doc still produces a matching START/END pair, a non-ASCII name matches
    itself, and a repeated update replaces the pair instead of adding one,
    keeping the prose around it."""
    name = 'svc-é'
    _write(md, 'PROSE-BEFORE\nPROSE-AFTER\n')
    assert mcp_mod.update_global_claude_md_mcp(name, '', os.path.dirname(md)) is True
    first = _read(md)
    assert first.count(_start(name)) == 1 and first.count(_end(name)) == 1
    assert 'PROSE-BEFORE' in first and 'PROSE-AFTER' in first

    assert mcp_mod.update_global_claude_md_mcp(name, 'DOC-é', os.path.dirname(md)) is True
    second = _read(md)
    assert second.count(_start(name)) == 1 and second.count(_end(name)) == 1
    assert 'DOC-é' in second and 'PROSE-BEFORE' in second and 'PROSE-AFTER' in second
