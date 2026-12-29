"""T-3523 — a style file with a second hard link disappears from the listing.

_parse (claude_sessions/outputstyles.py) refused a file with more than one
name by returning None, so the row vanished without a trace, while every
other refusal there returns an unreadable stub that at least shows the user
the file is there and why it is not read. A hard-linked style must appear as
unreadable with its own short reason, and its bytes must never be read.

Coverage:
  1. a hard-linked style is listed: unreadable, with its hard-link reason, and
     its body text is nowhere in the row;
  2. _parse returns the stub without calling read() on the file at all
     (the spy open raises if anything reads it), and the stub body is empty;
  3. control: a normal (single-name) style parses exactly as before.

The link is created with os.link; the test skips where the file system has
no hard links. No real config dir, settings file or environment value is
read: cfgdir points at tmp_path.
"""

import builtins
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import outputstyles  # noqa: E402


def _styles_dir(cfgdir):
    d = os.path.join(cfgdir, 'output-styles')
    os.makedirs(d, exist_ok=True)
    return d


def _hardlinked_style(tmp_path, body='---\nname: Tied\ndescription: desc\n---\n\nsecret body text\n'):
    """(cfg, style_path) with the style hard-linked to a second name outside the styles dir."""
    cfg = str(tmp_path / 'cfg')
    d = _styles_dir(cfg)
    style = os.path.join(d, 'Tied.md')
    with open(style, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(body)
    other = os.path.join(str(tmp_path), 'outside.md')
    try:
        os.link(style, other)
    except OSError as e:  # a file system without hard links (skip, per the card)
        pytest.skip(f'os.link unavailable here: {e}')
    assert os.lstat(style).st_nlink > 1  # the premise, or the test proves nothing
    return cfg, style


def test_hardlinked_style_is_listed_as_unreadable_with_its_reason(tmp_path):
    cfg, _style = _hardlinked_style(tmp_path)
    rows = [s for s in outputstyles.listing(cfgdir=cfg) if s['name'] == 'Tied']
    assert rows, 'hard-linked style vanished from the listing'
    row = rows[0]
    assert row.get('unreadable') is True
    assert 'hard' in row.get('reason', '').lower()
    assert row.get('lines') == 0
    # the file's text never reaches the row
    assert 'secret body text' not in repr(row)


def test_hardlinked_style_text_is_never_read(tmp_path, monkeypatch):
    cfg, style = _hardlinked_style(tmp_path)
    real_open = builtins.open

    class _NoRead:
        """Wraps a real file: fileno/close work through __getattr__, read is refused."""

        def __init__(self, fh):
            object.__setattr__(self, '_fh', fh)

        def read(self, *a, **kw):
            raise AssertionError('_parse read the text of a hard-linked style')

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self._fh.close()
            return False

        def __getattr__(self, k):
            return getattr(self._fh, k)

    with monkeypatch.context() as patch:        # not past the call: teardown opens files too
        patch.setattr('builtins.open', lambda *a, **kw: _NoRead(real_open(*a, **kw)))
        stub = outputstyles._parse(style)
    assert stub is not None
    assert stub['unreadable'] is True
    assert stub['body'] == ''
    assert 'secret body text' not in repr(stub)
    # the refusal came from the link check, not from an encoding error
    assert 'hard' in stub.get('reason', '').lower()
    assert cfg  # keep the fixture's cfg referenced (listing dir for the other test)


def test_normal_style_is_unchanged(tmp_path):
    cfg = str(tmp_path / 'cfg')
    d = _styles_dir(cfg)
    with open(os.path.join(d, 'Plain.md'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('---\nname: Plain\ndescription: a normal style\n---\n\none\ntwo\n')
    parsed = outputstyles._parse(os.path.join(d, 'Plain.md'))
    assert parsed['name'] == 'Plain'
    assert parsed['description'] == 'a normal style'
    assert parsed['body'] == 'one\ntwo'
    assert parsed['lines'] == 3  # body.count('\n')+1 on the un-stripped body, as before
    assert parsed.get('unreadable') is None
    assert parsed.get('unreadable') is None
    rows = [s for s in outputstyles.listing(cfgdir=cfg) if s['name'] == 'Plain']
    assert len(rows) == 1
    assert rows[0].get('unreadable') is None
    assert rows[0]['lines'] == 3
