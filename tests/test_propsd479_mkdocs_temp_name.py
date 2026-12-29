"""T-3357 (`.collab/QWEN-REVIEW-T-9470-qwen.md` item 5, `T-9470 #5`): the
`llms-full.txt` publisher in `tools/mkdocs_hooks.py` (`on_post_build`, slice
`mkdocs_hooks.py:187-207`) names its scratch file from the target alone —
`tmp = out + '.tmp'` at `:200` — so every concurrent build of one site names the
SAME file. `open(tmp, 'w')` (`:202`) truncates, so the second writer destroys the
first writer's half-written manual; `os.replace` (`:204`) then publishes whatever
bytes happen to be in that shared file, which can be one build's header spliced
onto another build's tail, published as the complete manual. Whichever writer
reaches the `finally` (`:206-207`) first unlinks the shared name, so the loser's
`os.replace` raises `FileNotFoundError` out of the hook and a hook that raises
fails the whole `mkdocs build`. And a build killed between the open and the
replace leaves `llms-full.txt.tmp` behind: the next build's `open(tmp, 'w')`
raises `IsADirectoryError` on a leftover/foreign directory at that name, and the
`finally` unlinks a file this build never created.

The repository already states the correct shape: `claude_sessions/config.py:846`
— `tmp = '%s.%d.%d.%s.tmp' % (ign, os.getpid(), threading.get_ident(),
secrets.token_hex(4))` — and the identical defect in the same family was fixed
and pinned for the bash-log publisher in
`tests/v1/unit/test_logbash_rotate_private_tmp.py`, whose docstring records the
same failure mode ("the second `open(tmp, 'wb')` truncates the first writer's
tail mid-flight, `os.replace` protects nothing because both writers rename the
*same* file"). This card is that fix applied here: one line plus two imports.

Three invariants the new name must keep, each already pinned by the owner test
`tests/test_fyq751_mkdocs_llms_full.py` and so asserted again below:
 (a) the temp still STARTS WITH `out` — `tests/test_fyq751_mkdocs_llms_full.py:89`
     injects its failing writer with `str(path).startswith(str(out))`, so a name
     that did not begin with the target would silently disable that owner test;
 (b) the temp still ENDS IN `.tmp` — `tests/test_fyq751_mkdocs_llms_full.py:100`
     asserts `not list(tmp_path.glob('*.tmp'))`;
 (c) the write stays on the MODULE-GLOBAL builtin `open` —
     `tests/test_fyq751_mkdocs_llms_full.py:90` patches
     `monkeypatch.setattr(mh, 'open', boom, raising=False)` (and
     `tests/v1/unit/test_logbash_rotate_private_tmp.py:19-21` states the same
     rule), so an `os.fdopen`/`tempfile.NamedTemporaryFile` rewrite would break
     that owner seam. Hence the recorder below wraps `open` too, and `os.replace`
     plus the `finally` cleanup stay exactly as they are.

Seams: the hooks driven in process by path (mkdocs is never imported or run), the
site under `tmp_path`, and the module-global `open` as a writer recorder.

RED before the fix: probes 1 (the fixed name), 2 (two builds share one temp),
3 (a leftover/foreign `llms-full.txt.tmp` directory raises `IsADirectoryError` —
an uncaught `OSError` — out of `on_post_build`) and 4 (a planted
`llms-full.txt.tmp` is truncated at `:202` and unlinked at `:207`). Probe 5 is
the GREEN control on both sides.

Everything synthetic: no subprocess, no thread (the thread id is only a name
component), no sleep, no network, nothing written outside `tmp_path`.
"""
import importlib.util
import os
import re
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('mkhooks_propsd479', ROOT / 'tools' / 'mkdocs_hooks.py')
mh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mh)


def _page(title, url):
    return SimpleNamespace(title=title, canonical_url=url, meta={})


def _config(site_dir):
    return {'site_name': 'Site', 'site_description': 'Desc', 'site_url': 'https://x.test/',
            'site_dir': str(site_dir)}


@pytest.fixture(autouse=True)
def _clean_pages():
    # _PAGES is module state and leaks across tests
    mh._PAGES.clear()
    yield
    mh._PAGES.clear()


def _complete_build(config):
    mh.on_pre_build(config)
    mh.on_page_markdown('# A\n\nbody of alpha\n', _page('Alpha', 'https://x.test/a/'), config)
    mh.on_page_markdown('# B\n\nbody of beta\n', _page('Beta', 'https://x.test/b/'), config)
    mh.on_post_build(config)


def _writer_recorder(seen):
    """Wrap the module-global builtin `open` (invariant (c)): record every write
    mode, and delegate everything to the preserved builtin."""
    real_open = open

    def recorder(path, *a, **kw):
        mode = a[0] if a else kw.get('mode', 'r')
        if 'w' in mode or 'x' in mode or 'a' in mode:
            seen.append((str(path), mode))
        return real_open(path, *a, **kw)

    return recorder


# 1. THE probe: the name itself.

def test_the_temp_is_not_the_one_fixed_name_the_bug_is(tmp_path, monkeypatch):
    config = _config(tmp_path)
    out = tmp_path / 'llms-full.txt'
    seen = []
    monkeypatch.setattr(mh, 'open', _writer_recorder(seen), raising=False)
    _complete_build(config)

    assert seen, 'on_post_build must write through the module-global open'
    assert all(p != str(out) + '.tmp' for p, _m in seen), \
        'the scratch file is still the one fixed name every concurrent build shares'
    for p, _m in seen:
        assert p.startswith(str(out)), 'invariant (a): the temp must still start with the target'
        assert p.endswith('.tmp'), 'invariant (b): the temp must still end in .tmp'
        assert re.fullmatch(re.escape(out.name) + r'\.\d+\.\d+\.[0-9a-f]{8}\.tmp',
                            os.path.basename(p)), 'the name must be pid + thread + entropy'
        assert str(os.getpid()) in p, 'the temp name must carry the writer pid'
        assert str(threading.get_ident()) in p, 'the temp name must carry the thread'


# 2. The race, shown without threads: two builds of one site, one after the other.

def test_two_builds_of_the_same_site_do_not_share_a_scratch_file(tmp_path, monkeypatch):
    config = _config(tmp_path)
    out = tmp_path / 'llms-full.txt'
    seen = []
    monkeypatch.setattr(mh, 'open', _writer_recorder(seen), raising=False)

    _complete_build(config)
    mh._PAGES.clear()                      # second build of the SAME site_dir
    _complete_build(config)

    temps = [p for p, _m in seen]
    assert len(temps) == 2, 'both builds must have reached the write'
    assert len(set(temps)) == 2, 'both writers named the same temp: the second open ' \
                                 'truncated the first writer mid-flight'
    text = out.read_text(encoding='utf-8')
    assert 'body of alpha' in text and 'body of beta' in text, 'a manual was spliced or lost'
    for p in temps:
        assert not os.path.exists(p), 'each writer must have cleaned up its OWN file'


# 3. The outage: a leftover temp from a killed build must not stop the next build.

def test_a_leftover_temp_from_a_killed_build_does_not_stop_the_next_build(tmp_path):
    config = _config(tmp_path)
    leftover = tmp_path / 'llms-full.txt.tmp'
    leftover.mkdir()                       # the name the old scheme always reused
    _complete_build(config)                # must not raise out of the hook
    assert (tmp_path / 'llms-full.txt').read_text(encoding='utf-8').startswith('# Site\n')
    assert leftover.is_dir(), 'the build must not delete a directory it did not create'


# 4. Not ours: a temp beside the manual that this build never created stays put.

def test_a_temp_beside_the_manual_that_is_not_ours_is_left_alone(tmp_path):
    config = _config(tmp_path)
    planted = tmp_path / 'llms-full.txt.tmp'
    planted.write_text('SENTINEL', encoding='utf-8')
    _complete_build(config)
    assert planted.read_text(encoding='utf-8') == 'SENTINEL', \
        'the hook clobbered and removed a file it does not own'
    text = (tmp_path / 'llms-full.txt').read_text(encoding='utf-8')
    assert text.startswith('# Site\n') and 'body of alpha' in text


# 5. GREEN control: the fyq751 guarantees the fix must not weaken.

def test_the_owner_invariants_of_the_atomic_swap_are_unchanged(tmp_path, monkeypatch):
    config = _config(tmp_path)
    out = tmp_path / 'llms-full.txt'

    # (i) a dirty build does not shrink the manual
    _complete_build(config)
    mh.on_pre_build(config, dirty=True)
    mh.on_page_markdown('# B\n\nbody of beta v2\n', _page('Beta', 'https://x.test/b/'), config)
    mh.on_post_build(config, dirty=True)
    text = out.read_text(encoding='utf-8')
    assert 'body of alpha' in text and 'body of beta' in text

    # (ii) a failed write leaves the previous bytes and no `.tmp`
    before = out.read_bytes()
    real_open = open

    class _Failing:
        def __init__(self, f):
            self._f, self._n = f, 0

        def write(self, s):
            self._f.write(s[:len(s) // 2])
            raise OSError(28, 'No space left on device')

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self._f.close()
            return False

    def boom(path, *a, **kw):
        f = real_open(path, *a, **kw)
        if str(path).startswith(str(out)) and 'w' in (a[0] if a else kw.get('mode', 'r')):
            return _Failing(f)
        return f

    monkeypatch.setattr(mh, 'open', boom, raising=False)
    mh.on_pre_build(config)                # a complete build: _DIRTY must be False here
    mh._PAGES.extend([('Alpha', 'https://x.test/a/', 'body of alpha'),
                      ('Beta', 'https://x.test/b/', 'body of beta')])
    with pytest.raises(OSError):
        mh.on_post_build(config)
    assert out.read_bytes() == before
    assert not list(tmp_path.glob('*.tmp'))

    # (iii) the published bytes are unchanged in shape
    mh._PAGES.clear()
    monkeypatch.undo()
    _complete_build(config)
    text = out.read_text(encoding='utf-8')
    assert text.startswith('# Site\n\n> Desc\n\nThe complete archeus documentation as one file. '
                           'The linked index is at https://x.test/llms.txt.\n')
    assert text.index('# Alpha') < text.index('# Beta')
