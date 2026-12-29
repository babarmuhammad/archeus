"""T-3187: append_compact_section publishes CLAUDE.md through config.write_atomic,
reading it strictly with newline='' (as protect_section does), so a failed write
leaves the file byte-for-byte alone and CRLF and non-ASCII bytes survive. The
two-writer race (both pass the heading check) is not probed here: no lock is added."""

from claude_sessions import config as _c
from claude_sessions import ctxaudit
from claude_sessions.config import _MEMORY_END, _MEMORY_START

#: copied verbatim from append_compact_section: the card pins this text
SECTION = (f"\n{ctxaudit.COMPACT_HEADING}\n\n"
           "When compacting, preserve: the current task and its state, recent "
           "code changes with file paths, test results, and decisions made. "
           "Drop: exploration dead-ends, old tool output, and resolved errors.\n")

#: a manual line plus a memory sentinel block, the shape
#: tests/test_ctxaudit.py:169-179 seeds (written here directly, no Sandbox).
SEEDED = f"# alpha\nnotes\n{_MEMORY_START}\nd\n{_MEMORY_END}\n"


def _seed(tmp_path, text=SEEDED):
    """Write the user's CLAUDE.md ourselves, byte-exact (`newline=''`: no
    platform translation on either side of the test)."""
    md_path = tmp_path / 'CLAUDE.md'
    with open(str(md_path), 'w', encoding='utf-8', newline='') as f:
        f.write(text)
    return md_path


def _spy(monkeypatch, result):
    """Stand in for the atomic publisher and record what it was handed. A
    False return IS the full-disk / crash-mid-write case: `write_atomic`
    returns False and the target keeps its old bytes."""
    calls = []

    def fake(path, text, *args, **kwargs):
        calls.append((path, text))
        return result

    monkeypatch.setattr(_c, 'write_atomic', fake)
    return calls


# ── 1: a failed publish leaves the user's file alone ───────────────────────

def test_failed_publish_leaves_the_users_file_byte_for_byte_alone(monkeypatch,
                                                                  tmp_path):
    md_path = _seed(tmp_path)
    calls = _spy(monkeypatch, False)
    assert ctxaudit.append_compact_section(str(tmp_path)) is False
    assert len(calls) == 1                    # it reached the atomic writer
    assert md_path.read_bytes() == SEEDED.encode('utf-8')


# ── 2: the splice it must publish ──────────────────────────────────────────

def test_publish_is_seeded_text_plus_the_pinned_section_with_crlf_kept(monkeypatch,
                                                                        tmp_path):
    seeded = SEEDED.replace('\n', '\r\n')      # written with newline='' above
    md_path = _seed(tmp_path, seeded)
    calls = _spy(monkeypatch, True)
    assert ctxaudit.append_compact_section(str(tmp_path)) is True
    assert len(calls) == 1
    path, text = calls[0]
    assert path == str(md_path)
    assert text == seeded + SECTION            # the whole file, spliced
    head = text[:len(text) - len(SECTION)]
    assert '\r\n' in head                      # newline='' read: CRLF survived
    assert '# alpha\r\nnotes\r\n' in head


# ── 3: unknown bytes are not ours to rewrite ───────────────────────────────

def test_invalid_utf8_is_refused_and_the_file_is_untouched(monkeypatch, tmp_path):
    raw = (b'# alpha\nnotes caf\xe9\n' + _MEMORY_START.encode('utf-8')
           + b'\nd\n' + _MEMORY_END.encode('utf-8') + b'\n')
    md_path = tmp_path / 'CLAUDE.md'
    md_path.write_bytes(raw)
    calls = _spy(monkeypatch, True)
    assert ctxaudit.append_compact_section(str(tmp_path)) is False
    assert calls == []                         # never reached the publisher
    assert md_path.read_bytes() == raw


# ── 4: still green, unchanged behaviour ────────────────────────────────────

def test_absent_claude_md_returns_false_without_writing(tmp_path):
    assert ctxaudit.append_compact_section(str(tmp_path)) is False
    assert not (tmp_path / 'CLAUDE.md').exists()


def test_empty_claude_md_returns_false_without_writing(monkeypatch, tmp_path):
    md_path = tmp_path / 'CLAUDE.md'
    md_path.write_bytes(b'')
    calls = _spy(monkeypatch, True)
    assert ctxaudit.append_compact_section(str(tmp_path)) is False
    assert calls == []
    assert md_path.read_bytes() == b''


def test_existing_compact_heading_is_refused_case_insensitively(monkeypatch,
                                                                tmp_path):
    seeded = '# alpha\n# COMPACT INSTRUCTIONS\nkeep this\n'
    md_path = _seed(tmp_path, seeded)
    calls = _spy(monkeypatch, True)
    assert ctxaudit.append_compact_section(str(tmp_path)) is False
    assert calls == []
    assert md_path.read_bytes() == seeded.encode('utf-8')


def test_successful_call_keeps_sentinels_and_manual_text_and_is_idempotent(tmp_path):
    seeded = f'# alpha\nmy own prose\n{_MEMORY_START}\nd\n{_MEMORY_END}\n'
    md_path = _seed(tmp_path, seeded)
    assert ctxaudit.append_compact_section(str(tmp_path)) is True   # real publisher
    out = md_path.read_bytes()
    assert out == (seeded + SECTION).encode('utf-8')
    text = out.decode('utf-8')
    assert f'{_MEMORY_START}\nd\n{_MEMORY_END}' in text             # sentinels
    assert 'my own prose' in text                                    # manual text
    assert ctxaudit.append_compact_section(str(tmp_path)) is False   # second call
    assert md_path.read_bytes() == out
