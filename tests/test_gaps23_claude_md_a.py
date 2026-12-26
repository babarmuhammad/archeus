"""Round-26 gap probes for claude_md (card T-1729).

Outside-the-block rule, checked on raw bytes: upsert_block must leave every byte
that is not part of its own sentinel block untouched, across marker spellings,
line endings, BOMs, fences and failed writes. Only the CR-only xfail is a source
defect; the rest pass today and pin the rule.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import claude_md as cm
from claude_sessions import config as _cfg

MS = '<!-- ARCHEUS:MEMORY:START -->'
ME = '<!-- ARCHEUS:MEMORY:END -->'
BOM = b'\xef\xbb\xbf'


def _section(body):
    return f"{MS}\n## Project memory\n{body}\n{ME}\n"


def _write(path, data):
    with open(path, 'wb') as fh:
        fh.write(data)


def _read(path):
    with open(path, 'rb') as fh:
        return fh.read()


def _refresh(project, body, filename='CLAUDE.md'):
    return cm.upsert_block(str(project), MS, ME, _section(body), filename=filename)


def test_lowercase_marker_spelling_is_prose_and_the_original_bytes_survive_an_append(tmp_path):
    original = (b"# p\r\n<!-- archeus:memory:start -->\r\nmine\r\n"
                b"<!-- archeus:memory:end -->\r\n\r\nnotes\r\n")
    _write(tmp_path / 'CLAUDE.md', original)

    ok, _old, _new = _refresh(tmp_path, 'fresh')

    assert ok
    updated = _read(tmp_path / 'CLAUDE.md')
    assert updated.startswith(original)
    assert b'fresh' in updated[len(original):]


def test_trailing_spaces_on_both_markers_do_not_leak_into_the_bytes_around_the_block(tmp_path):
    original = (b"before\n" + MS.encode() + b"   \nold digest\n" + ME.encode()
                + b"  \nafter\n")
    _write(tmp_path / 'CLAUDE.md', original)

    _refresh(tmp_path, 'new digest')

    updated = _read(tmp_path / 'CLAUDE.md')
    assert updated.startswith(b"before\n")
    assert updated.endswith(b"after\n")
    assert b'old digest' not in updated
    assert b'new digest' in updated


def test_empty_file_removal_writes_nothing_and_leaves_no_temp_file(tmp_path):
    _write(tmp_path / 'CLAUDE.md', b'')

    ok, old, new = cm.upsert_block(str(tmp_path), MS, ME, '', filename='CLAUDE.md')

    assert (ok, old, new) == (True, '', '')
    assert _read(tmp_path / 'CLAUDE.md') == b''
    assert sorted(os.listdir(tmp_path)) == ['CLAUDE.md']


def test_file_that_is_only_markers_without_final_newline_refreshes_cleanly(tmp_path):
    _write(tmp_path / 'CLAUDE.md', MS.encode() + b"\nstale\n" + ME.encode())

    _refresh(tmp_path, 'fresh')

    updated = _read(tmp_path / 'CLAUDE.md')
    assert updated.startswith(MS.encode())
    assert updated.endswith(ME.encode())
    assert b'stale' not in updated
    assert b'fresh' in updated


@pytest.mark.xfail(strict=True, reason='OWNER: fyq1450 refuses a CLAUDE.md whose archeus markers are not exactly one START then one END (owner r52:345); this pin expects the old repair. Recommend: keep the refusal and retire or rewrite this pin.')
def test_nested_start_keeps_the_stray_outer_start_line_and_the_text_after_the_block(tmp_path):
    original = (b"A\n" + MS.encode() + b"\nB\n" + MS.encode() + b"\nold\n"
                + ME.encode() + b"\nC\n")
    _write(tmp_path / 'CLAUDE.md', original)

    _refresh(tmp_path, 'new')

    updated = _read(tmp_path / 'CLAUDE.md')
    assert updated.startswith(b"A\n" + MS.encode() + b"\nB\n")
    assert updated.endswith(b"C\n")
    assert b'old' not in updated


def test_example_block_inside_a_tilde_fence_is_prose_and_the_real_block_after_it_is_replaced(tmp_path):
    fenced = (b"intro\n~~~md\n" + MS.encode() + b"\nexample\n" + ME.encode()
              + b"\n~~~\n\n")
    real = MS.encode() + b"\nstale\n" + ME.encode() + b"\n"
    _write(tmp_path / 'CLAUDE.md', fenced + real + b"tail\n")

    _refresh(tmp_path, 'fresh')

    updated = _read(tmp_path / 'CLAUDE.md')
    assert updated.startswith(fenced)
    assert updated.endswith(b"tail\n")
    assert b'stale' not in updated
    assert b'fresh' in updated


def test_bom_file_without_a_block_keeps_its_bom_and_refresh_is_idempotent(tmp_path):
    original = BOM + b"# proj\n\nprose\n"
    _write(tmp_path / 'CLAUDE.md', original)

    _refresh(tmp_path, 'digest')
    first = _read(tmp_path / 'CLAUDE.md')
    _refresh(tmp_path, 'digest')
    second = _read(tmp_path / 'CLAUDE.md')

    assert first.startswith(original)
    assert first.startswith(BOM)
    assert second == first


def test_a_write_that_dies_midway_leaves_the_original_bytes_and_no_temp_file(tmp_path, monkeypatch):
    original = b"# proj\r\n\r\n" + MS.encode() + b"\r\nold\r\n" + ME.encode() + b"\r\nprose\r\n"
    _write(tmp_path / 'CLAUDE.md', original)
    real_fdopen = os.fdopen

    class _Torn:
        def __init__(self, fh):
            self._fh = fh

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self._fh.close()
            return False

        def write(self, text):
            self._fh.write(text[:len(text) // 2])
            self._fh.flush()
            raise OSError(28, 'disk full')

    monkeypatch.setattr(_cfg.os, 'fdopen', lambda fd, *a, **k: _Torn(real_fdopen(fd, *a, **k)))

    ok, old, new = _refresh(tmp_path, 'new digest')

    assert ok is False
    assert old == new == original.decode('utf-8')
    assert _read(tmp_path / 'CLAUDE.md') == original
    assert sorted(os.listdir(tmp_path)) == ['CLAUDE.md']


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/claude_md.py:_markers splits on '\\n' only, so a CR-only file "
    "(classic Mac endings) has no detectable block: upsert_block:106 finds none and "
    "appends a second block, and the original stale block is never replaced "
    "(see also claude_md.py:113 for the same LF-only assumption)"))
def test_a_cr_only_file_block_is_replaced_in_place_not_left_stale(tmp_path):
    original = (b"# p\r" + MS.encode() + b"\rstale\r" + ME.encode() + b"\rprose\r")
    _write(tmp_path / 'CLAUDE.md', original)

    _refresh(tmp_path, 'fresh')

    updated = _read(tmp_path / 'CLAUDE.md')
    assert b'stale' not in updated
    assert updated.count(MS.encode()) == 1


def test_bom_then_block_on_line_one_without_final_newline_keeps_bom_and_ends_on_the_end_marker(tmp_path):
    _write(tmp_path / 'CLAUDE.md', BOM + MS.encode() + b"\r\nold\r\n" + ME.encode())

    _refresh(tmp_path, 'fresh')

    updated = _read(tmp_path / 'CLAUDE.md')
    assert updated.startswith(BOM + MS.encode())
    assert updated.endswith(ME.encode())
    assert b'old' not in updated
    assert b'fresh' in updated
