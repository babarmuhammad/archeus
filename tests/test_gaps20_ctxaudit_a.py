"""T-1638: claude_sessions/ctxaudit.py lines 259-334 (audit_total,
append_compact_section, audit_screen).

Selected probes, not measured coverage. Closest existing tests:
tests/test_ctxaudit.py::test_audit_items_labels_tokens_lazy (audit_total as an
expression only), test_audit_screen_smoke_and_prune_flow (real files, confirm
yes), test_append_compact_section (exact heading, idempotent second call).
"""

import builtins
import os

from claude_sessions import claude_md
from claude_sessions import ctxaudit
from claude_sessions import render
from claude_sessions import ui


def _md(tmp_path, text=None):
    if text is not None:
        (tmp_path / 'CLAUDE.md').write_bytes(text)
    return str(tmp_path)


def test_compact_section_missing_or_empty_file_is_untouched(tmp_path):
    assert ctxaudit.append_compact_section(str(tmp_path)) is False
    assert not os.path.exists(tmp_path / 'CLAUDE.md')

    project = _md(tmp_path, b'')
    assert ctxaudit.append_compact_section(project) is False
    assert (tmp_path / 'CLAUDE.md').read_bytes() == b''


def test_compact_section_case_insensitive_idempotent(tmp_path):
    original = b'# alpha\n# COMPACT INSTRUCTIONS\nkeep this\n'
    project = _md(tmp_path, original)
    assert ctxaudit.append_compact_section(project) is False
    assert (tmp_path / 'CLAUDE.md').read_bytes() == original


def test_compact_section_appends_after_text_without_trailing_newline(tmp_path):
    project = _md(tmp_path, b'# alpha\nnotes')
    assert ctxaudit.append_compact_section(project) is True
    out = (tmp_path / 'CLAUDE.md').read_text(encoding='utf-8')
    assert out.startswith('# alpha\nnotes\n# Compact instructions\n')
    assert out.endswith('recent code changes with file paths, test results, '
                        'and decisions made. Drop: exploration dead-ends, old tool '
                        'output, and resolved errors.\n')


def test_compact_section_write_failure_returns_false(monkeypatch, tmp_path):
    project = _md(tmp_path, b'# alpha\nnotes\n')
    real_open = builtins.open
    target = os.path.join(project, 'CLAUDE.md')

    def failing_open(file, mode='r', *args, **kwargs):
        if os.fspath(file) == target and 'a' in mode:
            raise PermissionError('denied')
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, 'open', failing_open)
    assert ctxaudit.append_compact_section(project) is False
    assert (tmp_path / 'CLAUDE.md').read_bytes() == b'# alpha\nnotes\n'


def test_audit_total_skips_lazy_and_unknown_tokens():
    items = [
        {'tokens': 100, 'lazy': False},
        {'tokens': 50, 'lazy': True},
        {'tokens': None, 'lazy': False},
        {'tokens': 0, 'lazy': False},
    ]
    assert ctxaudit.audit_total(items) == 100


def _scripted_screen(monkeypatch, keys, rows=None, confirm_answer=False):
    events = iter(keys)
    flashes = []
    prunes = []
    monkeypatch.setattr(ctxaudit, 'audit_items', lambda *a, **k: rows or [])
    monkeypatch.setattr(render, 'render_frame', lambda frame: None)
    monkeypatch.setattr(ui, 'wait_event', lambda: next(events))
    monkeypatch.setattr(ui, 'confirm', lambda *a, **k: confirm_answer)
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: flashes.append((msg, k)))
    monkeypatch.setattr(claude_md, 'prune_claude_md',
                        lambda *a, **k: prunes.append(a) or (100, 40))
    return flashes, prunes


def test_audit_screen_prune_needs_confirm(monkeypatch, tmp_path):
    flashes, prunes = _scripted_screen(
        monkeypatch, [('char', 'p'), ('esc', None)], confirm_answer=False)
    ctxaudit.audit_screen(str(tmp_path), None, 'proj')
    assert prunes == []
    assert flashes == []


def test_audit_screen_i_on_empty_file_leaves_file_unchanged(monkeypatch, tmp_path):
    (tmp_path / 'CLAUDE.md').write_bytes(b'')
    flashes, _ = _scripted_screen(monkeypatch, [('char', 'i'), ('esc', None)])
    ctxaudit.audit_screen(str(tmp_path), None, 'proj')
    assert (tmp_path / 'CLAUDE.md').read_bytes() == b''
    assert len(flashes) == 1
    assert flashes[0][1].get('ok') is False
