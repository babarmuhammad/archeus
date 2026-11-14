"""Gap probes for claude_sessions/migrate.py: what the existing suites do not pin.

Existing coverage read first: tests/test_migration.py, tests/test_gaps22_migrate_a.py,
tests/test_gaps3_claude_sessions_migrate_a.py, tests/test_gaps3_claude_sessions_migrate_b.py,
tests/test_gaps7_claude_sessions_migrate.py. Those already pin the run/sweep flags, file
collisions, BOM and list-shaped settings, a refused settings save in repair, flaky _move,
and refused sentinel writes. The probes here cover what they leave open:

  1. idempotence at the byte level: a second run and sweep change no byte
     (migrate.py:355-357, 383-385, 436-440, 460)
  2. a crash on the second rename leaves every byte under one name and a retry
     finishes (migrate.py:99-106, 383-385, 325)
  3. a corrupt, truncated, non-UTF-8 or wrong-shape old settings file is moved, never
     deleted (migrate.py:296-304, 373-374, 665-670)
  4. a live new settings file is never overwritten by the old one (migrate.py:101-102,
     142)
  5. keys a newer archeus wrote survive the flag write (migrate.py:325, 665-670)
  6. paths with spaces and non-ASCII characters move and sweep (migrate.py:148,
     367-368, 458-459, 502-506)
  7. a refused sentinel write mid-sweep keeps the gate open and the retry renames each
     file exactly once (migrate.py:460, 469-471, 534-539)
  8. xfail: a done flag that cannot be saved is not reported (migrate.py:665-670)
  9. xfail: the sentinel sweep trusts the settings record over the sentinels
     (migrate.py:438-440)

Every host seam is faked under tmp_path: the settings file, the old settings file, the
config dir, the USERPROFILE constant and the path cache. Nothing reads the real home, a
credential file or the OS scheduler, and no process is spawned.
"""
import json
import os

import pytest

from claude_sessions import config as _c
from claude_sessions import migrate, paths, store

LEGACY = ('<!-- CLAUDECTL:MEMORY:START -->\n'
          'old memory\n'
          '<!-- CLAUDECTL:MEMORY:END -->\n')


@pytest.fixture()
def home(monkeypatch, tmp_path):
    base = tmp_path / 'home' / '.claude'
    base.mkdir(parents=True)
    monkeypatch.setattr(_c, '_USERPROFILE', str(tmp_path / 'home'))
    monkeypatch.setattr(_c, 'settings_file', str(base / 'archeus.json'))
    monkeypatch.setattr(migrate, 'OLD_SETTINGS', str(base / 'claudectl.json'))
    monkeypatch.setattr(_c, 'get_config_dir', lambda: str(base))
    for attr in ('config_dir', 'projects_dir', 'last_session_file', 'global_claude_md'):
        monkeypatch.setattr(_c, attr, getattr(_c, attr))
    monkeypatch.setattr(paths, '_path_cache', {})
    monkeypatch.delenv('CLAUDE_CONFIG_DIR', raising=False)
    return base


def _put(path, text):
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    with open(str(path), 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def _put_bytes(path, data):
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    with open(str(path), 'wb') as f:
        f.write(data)


def _read(path):
    with open(str(path), encoding='utf-8', newline='') as f:
        return f.read()


def _snapshot(root):
    out = {}
    for dp, _dn, fn in os.walk(str(root)):
        for n in fn:
            p = os.path.join(dp, n)
            with open(p, 'rb') as f:
                out[os.path.relpath(p, str(root))] = f.read()
    return out


def _seed_old(base, proj):
    """A claudectl install: old settings, a cache, a library, one project with its
    mirror, and the files archeus writes into .claude/. The project is resolved by
    its transcript's cwd, as in production."""
    _put(base / 'claudectl.json', json.dumps({'theme': 'nord'}))
    _put(base / 'claudectl-stats-cache.json', '{}')
    _put(base / 'claudectl-agents' / 'core' / 'reviewer.md', 'agent')
    enc = paths.encode_component(str(proj))
    folder = base / 'projects' / enc
    _put(folder / 'sess.jsonl', json.dumps({'cwd': str(proj), 'type': 'user'}) + '\n')
    _put(folder / '.claudectl' / 'snapshots' / 'claude_md.prev', 'old')
    _put(proj / '.claudectl' / 'memory' / 'graph.json', '{"entities":[]}')
    _put(proj / '.claude' / '.claudectl-agents.json', '[]')
    _put(proj / '.claude' / 'rules' / 'claudectl-mem-app.md', '# app')
    return enc, folder


def test_a_second_run_and_a_second_sweep_change_no_byte(home, tmp_path):
    """migrate.py:355-357 (nothing left, so the done flag is written with nothing
    moved), 383-385, 436-440 (the sweep gate is shut after one pass), 460.

    The existing idempotence test asserts only the return value of the second run.
    This one snapshots every byte under tmp_path, so a rewrite that returned an empty
    list would still fail it.
    """
    proj = tmp_path / 'work' / 'proj'
    _seed_old(home, proj)
    _put(proj / 'CLAUDE.md', LEGACY)
    _put(home / 'CLAUDE.md', LEGACY)

    _moved, failed = migrate.run()
    assert not failed, failed
    _fixed, failed = migrate.sweep([str(home)])
    assert not failed, failed
    snap = _snapshot(tmp_path)

    assert migrate.run() == ([], [])
    assert migrate.sweep([str(home)]) == ([], [])
    assert _snapshot(tmp_path) == snap, 'a second pass rewrote something'


def test_a_write_that_dies_midway_leaves_each_byte_under_one_name_and_a_retry_finishes(
        home, tmp_path, monkeypatch):
    """migrate.py:99-106 (a rename that raises is recorded and the source is kept),
    383-385 (no done flag on a failure), 325 (the gate stays open for the retry).

    The second rename of a claudectl-named entry raises. Every byte must still exist
    exactly once, at its old or its new name. The retry must then move the rest and
    close the gate without losing a byte.
    """
    proj = tmp_path / 'work' / 'proj'
    _seed_old(home, proj)
    before = _snapshot(tmp_path)

    real = os.replace
    seen = []

    def dies_on_second(src, dst, *a, **k):
        if migrate.OLD in os.path.basename(src):
            seen.append(src)
            if len(seen) == 2:
                raise OSError('disk went away')
        return real(src, dst, *a, **k)

    monkeypatch.setattr(os, 'replace', dies_on_second)
    _moved, failed = migrate.run()
    monkeypatch.setattr(os, 'replace', real)

    assert failed, 'the second rename failed and nothing reported it'
    assert migrate.pending(), 'the gate closed over a half-moved install'
    assert os.path.exists(seen[1]), 'the entry that failed to move was lost'
    assert sorted(_snapshot(tmp_path).values()) == sorted(before.values()), \
        'a byte was dropped or changed by the failed run'

    assert sorted(_snapshot(tmp_path).values()) == sorted(before.values())


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: migrate.py:355-357 the retry gate _has_old_artifacts '
                          '(migrate.py:337-341) looks only at the config dirs, which '
                          'run() moves last even after a failure, so a retry after a '
                          'partial run marks itself done and strands the project')
def test_a_retry_after_a_partial_run_still_reaches_the_project_under_the_old_name(
        home, tmp_path, monkeypatch):
    """migrate.py:355-357 + 337-341, 373-374.

    The run in the probe above dies on the project's own `.claudectl`. The config
    dir is still moved afterwards, so on the retry no `claudectl*` entry is left in
    any config dir. `_has_old_artifacts` answers False, the run writes the done flag
    at migrate.py:356 and returns, and `proj/.claudectl/memory/graph.json` stays under
    the old name for ever. The module docstring promises the opposite: a project
    that was locked "is picked up on the next start rather than left behind for good".

    Source defect, not a fixture mistake: the probe was checked by listing the tree
    after the retry (config dir empty of `claudectl*`, project `.claudectl` intact).
    """
    proj = tmp_path / 'work' / 'proj'
    _seed_old(home, proj)

    real = os.replace
    seen = []

    def dies_on_second(src, dst, *a, **k):
        if migrate.OLD in os.path.basename(src):
            seen.append(src)
            if len(seen) == 2:
                raise OSError('disk went away')
        return real(src, dst, *a, **k)

    monkeypatch.setattr(os, 'replace', dies_on_second)
    _moved, failed = migrate.run()
    monkeypatch.setattr(os, 'replace', real)
    assert failed and migrate.pending()

    _moved, failed = migrate.run()
    assert not failed, failed
    assert (proj / '.archeus' / 'memory' / 'graph.json').is_file(), \
        'the project memory graph was stranded under the old name'


_CORRUPT = [
    pytest.param(b'{"accounts": [', id='truncated'),
    pytest.param(b'\xef\xbb\xbf{"theme": "nor', id='bom-truncated'),
    pytest.param(b'\xff\xfe\x00\x01', id='not-utf8'),
    pytest.param(b'["not", "an", "object"]', id='top-level-list'),
    pytest.param(b'"just a string"', id='top-level-string'),
]


@pytest.mark.parametrize('payload', _CORRUPT)
def test_an_unreadable_old_settings_file_is_moved_never_deleted(home, payload):
    """migrate.py:296-304 (a bad file yields no accounts, the error is swallowed),
    373-374 (the settings file is moved with the rest), 665-670 (the flag is then
    saved over a new file). The moved bytes must survive, quarantined by jsonstore
    under a `.corrupt-` name, and must not be dropped.
    """
    _put_bytes(home / 'claudectl.json', payload)
    assert migrate._old_config_dirs() == [str(home)]

    _moved, failed = migrate.run()
    assert not failed, failed

    survivors = [rel for rel, data in _snapshot(home).items() if data == payload]
    assert survivors, 'the unreadable old settings were deleted'


def test_a_live_settings_file_is_never_overwritten_by_the_old_one(home):
    """migrate.py:101-102 (a destination that exists is not replaced), 142 (the config
    dir goes through the same rule). The new file is the live copy, so only the flag
    is added to it; the old file stays put for a person to inspect.
    """
    _put(home / 'archeus.json', json.dumps({'theme': 'live'}))
    _put(home / 'claudectl.json', json.dumps({'theme': 'stale'}))

    _moved, failed = migrate.run()
    assert not failed, failed

    assert json.loads(_read(home / 'archeus.json'))['theme'] == 'live', \
        'the stale settings overwrote the live ones'
    assert json.loads(_read(home / 'claudectl.json'))['theme'] == 'stale'


def test_keys_a_newer_archeus_wrote_survive_the_migration(home):
    """migrate.py:325 (the gate reads one settings file), 665-670 (the flag is written
    through load and save). A key this version does not know must round-trip through
    the flag write, or a downgrade or a second machine erases it.
    """
    _put(home / 'claudectl.json', json.dumps({
        'theme': 'nord',
        'future_gadget': {'v': 2},
        'brand_sweep_v2': True,
    }))
    assert migrate.pending()

    _moved, failed = migrate.run()
    assert not failed, failed

    data = json.loads(_read(home / 'archeus.json'))
    assert data['future_gadget'] == {'v': 2}, 'a newer key was dropped'
    assert data['brand_sweep_v2'] is True
    assert data['brand_migrated'] is True


def test_a_project_path_with_spaces_and_non_ascii_moves_and_sweeps(home, tmp_path):
    """migrate.py:148 (the project's own .claudectl), 367-368 (the real path is found
    from the transcript and moved), 458-459 (the sweep resolves the same path),
    502-506 (the CLAUDE.md read and write keep the prose bytes).
    """
    proj = tmp_path / 'my projects' / 'Ünï côdé 项目'
    enc, _folder = _seed_old(home, proj)
    assert store.is_encoded(enc)
    prose = 'Naïve – „quoted“ text, 项目 notes.\n'
    _put(proj / 'CLAUDE.md', prose + LEGACY + '\n' + prose)

    _moved, failed = migrate.run()
    assert not failed, failed
    assert (proj / '.archeus' / 'memory' / 'graph.json').is_file()
    assert not (proj / '.claudectl').exists()

    _fixed, failed = migrate.sweep([str(home)])
    assert not failed, failed
    text = _read(proj / 'CLAUDE.md')
    assert '<!-- ARCHEUS:MEMORY:START -->' in text
    assert 'CLAUDECTL' not in text
    assert text.count(prose) == 2, 'prose outside the block was changed'


def test_a_sweep_retry_after_a_refused_write_renames_each_file_once(home, tmp_path,
                                                                    monkeypatch):
    """migrate.py:460 (the gate is written only at the end), 469-471 (a refused write
    keeps it open), 534-539 (the refused file keeps its bytes and is recorded).

    Two CLAUDE.md files. The second write is refused. The retry must rewrite only the
    refused file, leave the renamed one byte-identical, and close the gate.
    """
    proj = tmp_path / 'work' / 'proj'
    _seed_old(home, proj)
    _put(home / 'archeus.json', json.dumps({'migrated_from': 'claudectl'}))
    _put(home / 'CLAUDE.md', LEGACY)
    _put(proj / 'CLAUDE.md', LEGACY)
    proj_before = _read(proj / 'CLAUDE.md')

    real = _c.write_atomic
    calls = []

    def refuse_second(path, text, mode=None):
        calls.append(path)
        if len(calls) == 2:
            return False
        return real(path, text, mode=mode)

    monkeypatch.setattr(_c, 'write_atomic', refuse_second)
    fixed, failed = migrate.sweep([str(home)])
    monkeypatch.setattr(_c, 'write_atomic', real)

    assert failed == [(str(proj / 'CLAUDE.md'), 'could not rewrite the sentinels')], failed
    assert _read(proj / 'CLAUDE.md') == proj_before, 'a refused write changed bytes'
    assert 'ARCHEUS' in _read(home / 'CLAUDE.md')
    assert migrate.sweep_pending()

    home_after = _read(home / 'CLAUDE.md')
    fixed, failed = migrate.sweep([str(home)])
    assert not failed, failed
    assert [p for p, _ in fixed] == [str(proj / 'CLAUDE.md')], \
        'the already renamed file was rewritten again'
    assert _read(home / 'CLAUDE.md') == home_after
    assert 'ARCHEUS:MEMORY:START' in _read(proj / 'CLAUDE.md')
    assert not migrate.sweep_pending()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: migrate.py:665-670 _mark_done discards the '
                          'save_settings result, so run() reports no failure when '
                          'the done flag is not persisted')
def test_a_done_flag_that_cannot_be_saved_is_reported_as_a_failure(home, monkeypatch):
    """migrate.py:665-670. `_mark_done` discards the value `save_settings` returns, so
    a flag that never reached the disk is indistinguishable from success. `run()`
    returns `failed == []` and the gate stays open with no record of why.

    Source defect, not a fixture mistake: `_c.write_json_atomic` is the one function
    `save_settings` ends in, and returning False from it is exactly what a refused
    atomic write does (config.py:778-835).
    """
    _put(home / 'claudectl.json', json.dumps({'theme': 'nord'}))
    monkeypatch.setattr(_c, 'write_json_atomic', lambda *a, **k: False)

    _moved, failed = migrate.run()
    assert failed, 'the done flag was not saved and run() reported success'
    assert migrate.pending()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: migrate.py:438-440 sweep() shuts its gate when '
                          'migrated_from is missing, though old sentinels still sit '
                          'in CLAUDE.md')
def test_old_sentinels_are_renamed_even_when_no_migration_record_exists(home):
    """migrate.py:438-440. The gate reads only `migrated_from`. A settings file that
    lost that record (reset, restored from an older copy, or written by a run that
    moved nothing) closes the sweep with the old sentinels still in CLAUDE.md, and
    they are then injected into every session for ever.

    The sentinel is the evidence the gate ignores, so the premise (no record means
    nothing to walk) does not hold for this file. Not pinned by any existing test.
    """
    _put(home / 'CLAUDE.md', LEGACY)
    assert not (home / 'archeus.json').exists()

    migrate.sweep([str(home)])

    text = _read(home / 'CLAUDE.md')
    assert 'CLAUDECTL' not in text, \
        'the old sentinels survived a sweep that closed its gate'
