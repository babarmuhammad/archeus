"""T-3464 · claude_sessions/versions.py:530 — the banner prints the cached PyPI
version string raw, so a cached value carrying a terminal escape reaches the
terminal verbatim.

Slice under test: `claude_sessions/versions.py:511-532` (`update_notice`).
The defect: :530 interpolates `{latest}` into the f-string banner, and `latest`
comes straight out of the cache at :519-520
(`str((jsonstore.load(_self_cache_path(), {}) or {}).get('latest') or '')`) with
no `render.clean` (`claude_sessions/render.py:53-61`, which strips every escape
sequence and control character). `ui.py` applies `render.clean` to
transcript-derived strings; this path skips it.

The asymmetry is the point: the two pip paths read the SAME cached field and
validate it — `versions.py:615` and `versions.py:681` both do
`re.fullmatch(r'\\d+\\.\\d+\\.\\d+[\\w.+-]*', latest)` and drop it when it does
not match — while the display path, the one that writes to the user's terminal,
accepts anything the cache file holds. The cache file is written from the PyPI
answer (`self_released`), so a poisoned or hand-edited cache is an OSC title
change / CSI cursor move / clipboard write on every repaint of the banner,
and `ui.menu()` re-polls `banner_fn()` twice a second.

Red probes (fail before the fix, pass after it):
  1. cached `latest` with an OSC payload  `9.9.9\x1b]0;evil\x07`
  2. cached `latest` with a CSI payload   `9.9.9\x1b[1;1HINJECTED`
Green keepers:
  3. a clean cached version still prints the banner, control-character free
     (proves the harness itself is what removes nothing and adds nothing);
  4. the monkeypatch really reaches the notice branch at :523, so the red above
     is an unsanitised print and not a formatting miss;
  5. the crafted values are exactly the ones the pip paths already reject.

Seams: no source file is edited. `jsonstore.load` is faked (strictly: any read
of a store other than the archeus-self cache raises, so nothing here touches
the real filesystem), `versions.self_installed()`, `_staged_folder()` and
`_failed_note()` are stubbed, and the `_c.C_*` palette is replaced with ASCII
markers so that the only `\x1b` an assertion can see is one the cached string
brought in. `config.config_dir` and HOME/USERPROFILE are tmp; no network, no
subprocess, no thread, no real file. Platform-neutral.
"""

import os
import re
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from claude_sessions import config, jsonstore, versions  # noqa: E402

NOW = 1_800_000_000.0
SELF_CACHE = 'archeus-self.json'

#: the two payloads. Both are shaped like a version to `_ver_key` (digit runs)
#: so the :523 gate opens, and both carry an escape a terminal would act on.
OSC = '9.9.9\x1b]0;evil\x07'        # OSC: set the window title, BEL terminated
CSI = '9.9.9\x1b[1;1HINJECTED'      # CSI: home the cursor, then overwrite
CLEAN = '2.0.0'

#: the version the banner compares against (`self_installed` stub)
CUR = '1.0.0'

#: the rule the pip paths apply to this same string (versions.py:615, :681)
VERSION_RE = re.compile(r'\d+\.\d+\.\d+[\w.+-]*')


def _control_chars(s):
    """C0, DEL and C1 in *s* — everything a terminal would act on."""
    return [ch for ch in s if ord(ch) < 0x20 or ord(ch) == 0x7F or 0x80 <= ord(ch) <= 0x9F]


class _Banner:
    """One call to `update_notice()` with the cache as the only variable."""

    def __init__(self, monkeypatch, tmp_path, latest, cur=CUR):
        home = tmp_path / 'home'
        home.mkdir()
        monkeypatch.setenv('HOME', str(home))
        monkeypatch.setenv('USERPROFILE', str(home))
        cfg = tmp_path / 'cfg'
        cfg.mkdir()
        monkeypatch.setattr(config, 'config_dir', str(cfg))
        monkeypatch.setattr(config, 'load_settings', lambda: {})
        # Neutral palette: the real C_* constants ARE escape sequences, so with
        # them in place a `no \x1b` assertion could never be about `latest`.
        for name, marker in (('C_WARN', '<warn>'), ('C_RESET', '</>'), ('C_DIM', '<dim>')):
            monkeypatch.setattr(config, name, marker)

        self.doc = {'latest': latest, 'fetched': NOW}
        self.reads = []

        def fake_load(path, default=None, *, expect=dict, quarantine=True):
            p = os.path.abspath(str(path))
            self.reads.append(p)
            if os.path.basename(p) == SELF_CACHE:
                return dict(self.doc)
            raise AssertionError(f'banner path read a real store: {path!r}')

        monkeypatch.setattr(jsonstore, 'load', fake_load)

        self.installed = cur
        monkeypatch.setattr(versions, 'self_installed', lambda: self.installed)

        self.staged = []

        def fake_staged(version):
            self.staged.append(version)
            return os.path.join(str(tmp_path), 'staging', 'never-staged-here')

        monkeypatch.setattr(versions, '_staged_folder', fake_staged)
        monkeypatch.setattr(versions, '_failed_note', lambda: '')

    def notice(self):
        return versions.update_notice()


@pytest.fixture
def banner(monkeypatch, tmp_path):
    def make(latest, cur=CUR):
        return _Banner(monkeypatch, tmp_path, latest, cur)
    return make


# ── red probes: the cached string must never reach the terminal raw ────────

_FIX = ('fix: wrap it — notice = f"  {_c.C_WARN}archeus {_r.clean(latest)} '
        'available{_c.C_RESET}  " at versions.py:530 (claude_sessions/render.py:53 '
        'clean), and belt-and-braces validate latest with the versions.py:615 regex')


def test_an_osc_escape_in_the_cached_version_never_reaches_the_terminal(banner):
    h = banner(OSC)
    out = h.notice()
    assert '<warn>' in out, f'banner did not run: {out!r}'
    assert 'available' in out, f'notice branch at :523 did not run: {out!r}'
    assert '\x1b' not in out, f'raw escape from the cache printed: {out!r}'
    assert not _control_chars(out), f'control characters printed: {_control_chars(out)} {out!r}'


def test_a_csi_escape_in_the_cached_version_never_reaches_the_terminal(banner):
    h = banner(CSI)
    out = h.notice()
    assert '<warn>' in out, f'banner did not run: {out!r}'
    assert 'available' in out, f'notice branch at :523 did not run: {out!r}'
    assert '\x1b' not in out, f'raw escape from the cache printed: {out!r}'
    assert not _control_chars(out), f'control characters printed: {_control_chars(out)} {out!r}'


# ── green keepers: the harness, the reach, and the pip-path standard ───────

def test_a_clean_cached_version_prints_the_banner_with_no_control_characters(banner):
    """Keeper: valid input still works, and this harness contributes no
    escape byte of its own — so the two probes above fail on `latest` alone."""
    h = banner(CLEAN)
    out = h.notice()
    assert 'archeus 2.0.0 available' in out, out
    assert 'you have 1.0.0' in out, out
    assert '\x1b' not in out, out
    assert not _control_chars(out), (_control_chars(out), out)


def test_the_probe_reaches_the_notice_branch_at_523(banner):
    """Keeper for the review question "does the fake get that far?": the cache
    is read from the self-cache path, the crafted value is what `_ver_key`
    compares as newer than `cur`, and :525 is entered with it.

    Pinned against the current source. A fix that validates `latest` before
    :525 has to update this keeper on purpose, not by accident.
    """
    h = banner(OSC)
    out = h.notice()
    assert h.reads and os.path.basename(h.reads[0]) == SELF_CACHE, h.reads
    assert versions._ver_key(OSC) > versions._ver_key(CUR)
    assert h.staged == [OSC], f'notice branch never saw the cached string: {h.staged!r}'
    assert out and 'you have 1.0.0' in out, out


def test_the_same_cached_string_is_the_one_the_pip_paths_already_reject(banner):
    """The standard the display path is not held to: versions.py:615 and :681
    drop a cached `latest` that fails this regex; :530 prints it."""
    assert VERSION_RE.fullmatch(CLEAN)
    assert not VERSION_RE.fullmatch(OSC)
    assert not VERSION_RE.fullmatch(CSI)
