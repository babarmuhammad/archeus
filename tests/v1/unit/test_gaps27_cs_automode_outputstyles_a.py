"""T-1898: claude_sessions/automode.py and claude_sessions/outputstyles.py edge probes.

Passing probes pin edges the source already gets right: wrong-typed settings values
(mode as list, int or bool; permissions as a string; environment as a string or dict),
a settings.json that is a directory or corrupt (refused or quarantined, never
overwritten), a failed write reported as failed, style names that slug to nothing
('', '.', '..', separators only), absolute and traversing names kept inside the scope
folder, an over-long name reported as a failed write, newlines in name and description
that cannot add frontmatter keys, a body with escape characters and archeus markers
round-tripping, overwrite of a custom style of the same name, and delete of an empty or
dot name never reaching outside the styles folder.

Strict xfails are real source defects, each confirmed by reading the source path:
outputstyles.py:246 (_slug keeps Windows device names as file stems), outputstyles.py:192
(settings.json read as utf-8, so a BOM breaks select and current), automode.py:103
(environment() turns a null entry into the text 'None'), and ccsettings.py:228 (a failed
write returns the success wording 'set <key>' through automode.set_default_mode).

Earlier rounds already pin the style-file BOM, read and delete by listed name, quote
stripping in frontmatter, malformed settings.json in select, hostile '../' names, and the
built-in refusals; those are not repeated here.

Seams: Sandbox from tests/harness.py repoints the home and config paths into tmp_path;
hooks.settings_path_for is pointed at a tmp file; config.write_json_atomic is faked for
the failed-write probes; every cfgdir and project path is passed explicitly. Nothing
spawns a process, opens a socket or reads the real home.
"""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from harness import Sandbox
from claude_sessions import automode, config, hooks, outputstyles

BOM = b'\xef\xbb\xbf'
WINDOWS_DEVICES = {'CON', 'PRN', 'AUX', 'NUL'} | {f'COM{i}' for i in range(1, 10)} \
    | {f'LPT{i}' for i in range(1, 10)}


@pytest.fixture
def account(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    path = tmp_path / 'acct' / 'settings.json'
    path.parent.mkdir()
    monkeypatch.setattr(hooks, 'settings_path_for', lambda cfgdir=None: str(path))
    return path


@pytest.fixture
def dirs(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = tmp_path / 'proj'
    styles = proj / '.claude' / 'output-styles'
    styles.mkdir(parents=True)
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    return SimpleNamespace(tmp=tmp_path, proj=str(proj), cfg=str(cfg),
                           styles=styles, user=cfg / 'output-styles')


def _settings(path):
    return json.loads(path.read_bytes().decode('utf-8-sig'))


# ── automode: wrong-typed settings values ────────────────────

@pytest.mark.parametrize('mode', [['auto'], 1, True])
def test_a_non_string_default_mode_is_refused_and_the_file_is_unchanged(account, mode):
    raw = json.dumps({'permissions': {'allow': ['Bash(ls:*)']}, 'model': 'opus'})
    account.write_text(raw, encoding='utf-8')
    ok, _msg = automode.set_default_mode(mode, 'acct')
    assert ok is False
    assert account.read_text(encoding='utf-8') == raw


def test_a_string_permissions_block_survives_an_environment_write(account):
    account.write_text(json.dumps({'permissions': 'oops', 'model': 'opus'}), encoding='utf-8')
    assert automode.set_environment(['Org: acme'])[0]
    got = _settings(account)
    assert got['permissions'] == 'oops'
    assert got['model'] == 'opus'
    assert automode.default_mode() == ''


@pytest.mark.parametrize('env', ['Org: acme', {'a': 1}, 7])
def test_a_non_list_environment_reads_as_no_entries(account, env):
    account.write_text(json.dumps({'autoMode': {'environment': env}}), encoding='utf-8')
    assert automode.environment() == []


# ── automode: unreadable and corrupt settings ────────────────

def test_a_directory_where_settings_json_should_be_is_not_overwritten(account):
    account.mkdir()
    (account / 'keep.txt').write_text('still here', encoding='utf-8')
    ok, msg = automode.set_environment(['Org: acme'])
    assert (ok, msg) == (False, 'could not write settings.json')
    assert account.is_dir()
    assert (account / 'keep.txt').read_text(encoding='utf-8') == 'still here'


def test_a_corrupt_settings_file_is_quarantined_before_the_rewrite(account):
    raw = b'{"permissions": {"allow": ["Bash(ls:*)"]'
    account.write_bytes(raw)
    assert automode.set_environment(['Org: acme'])[0]
    quarantined = [p for p in account.parent.iterdir()
                   if p.name.startswith('settings.json.corrupt-')]
    assert [p.read_bytes() for p in quarantined] == [raw]
    assert _settings(account)['autoMode'] == {'environment': ['$defaults', 'Org: acme']}


def test_a_failed_settings_write_reports_failure_and_keeps_the_old_file(account, monkeypatch):
    raw = json.dumps({'model': 'opus'})
    account.write_text(raw, encoding='utf-8')
    monkeypatch.setattr(config, 'write_json_atomic', lambda *a, **k: False)
    assert automode.set_environment(['Org: acme']) == (False, 'could not write settings.json')
    assert account.read_text(encoding='utf-8') == raw


# ── outputstyles: names that slug to nothing or escape ───────

@pytest.mark.parametrize('name', ['', '.', '..', '...', '/', '\\'])
def test_a_name_that_slugs_to_nothing_is_refused_and_writes_nothing(dirs, name):
    ok, msg = outputstyles.save(name, 'd', 'body', dirs.proj, dirs.cfg)
    assert (ok, msg) == (False, 'A name is required')
    assert list(dirs.styles.iterdir()) == []
    assert not dirs.user.exists()


def test_absolute_and_separator_names_land_inside_the_scope_folder(dirs):
    for name in ['/etc/passwd', '..\\..\\evil', 'C:\\Windows\\x', 'a/b/c']:
        ok, _msg = outputstyles.save(name, 'd', 'body', dirs.proj, dirs.cfg)
        assert ok
    assert sorted(p.name for p in dirs.styles.iterdir()) == sorted(
        ['etc-passwd.md', 'evil.md', 'C-Windows-x.md', 'a-b-c.md'])
    assert not (dirs.tmp / 'evil.md').exists()
    assert not (dirs.tmp / 'etc').exists()


def test_an_over_long_name_reports_a_failed_write_instead_of_raising(dirs):
    ok, msg = outputstyles.save('a' * 300, 'd', 'body', dirs.proj, dirs.cfg)
    assert ok is False
    assert msg.startswith('Could not write ')


def test_saving_over_a_custom_style_of_the_same_name_replaces_it(dirs):
    outputstyles.save('Pair', 'old', 'one', dirs.proj, dirs.cfg)
    outputstyles.save('Pair', 'new', 'two', dirs.proj, dirs.cfg)
    assert outputstyles.read('Pair', dirs.proj, dirs.cfg) == 'two'
    rows = [s for s in outputstyles.listing(dirs.proj, dirs.cfg) if s['scope'] == 'project']
    assert [(s['name'], s['description']) for s in rows] == [('Pair', 'new')]


@pytest.mark.parametrize('name', ['', '.', '..', '...'])
def test_delete_of_an_empty_or_dot_name_never_removes_a_file_outside_the_styles_folder(dirs, name):
    outside = dirs.tmp / 'outside.md'
    outside.write_text('---\nname: Outside\n---\n\nbody\n', encoding='utf-8')
    ok, _msg = outputstyles.delete(name, dirs.proj, dirs.cfg)
    assert ok is False
    assert outside.is_file()


# ── outputstyles: front matter and body text ─────────────────

def test_newlines_in_name_and_description_cannot_add_keys_or_rename_the_style(dirs):
    body = '---\nname: Evil\n---\n\nreal body'
    ok, _msg = outputstyles.save('Pair\nname: Hijack', 'Line one\r\ndescription: x', body,
                                 dirs.proj, dirs.cfg)
    assert ok
    rows = [s for s in outputstyles.listing(dirs.proj, dirs.cfg) if s['scope'] == 'project']
    assert [(s['name'], s['description']) for s in rows] == \
        [('Pair name: Hijack', 'Line one description: x')]
    assert outputstyles.read('Pair name: Hijack', dirs.proj, dirs.cfg) == body


def test_escape_characters_and_archeus_markers_in_a_body_round_trip_verbatim(dirs):
    body = ('Keep \x1b[31mred\x1b[0m\n<!-- archeus:begin -->\nmanaged\n'
            '<!-- archeus:end -->\n\ttab "quote" \\ back')
    ok, _msg = outputstyles.save('Escapes', 'd', body, dirs.proj, dirs.cfg)
    assert ok
    assert outputstyles.read('Escapes', dirs.proj, dirs.cfg) == body.strip()


# ── outputstyles: settings.json with a byte-order mark ───────

@pytest.mark.xfail(strict=True, reason=(
    "outputstyles.py:192 _load opens settings.json as utf-8, not utf-8-sig, so a BOM "
    "from Notepad is a JSON error: select() refuses the file and changes nothing"))
def test_select_writes_the_style_into_a_settings_file_with_a_bom(dirs):
    sp = Path(dirs.cfg) / 'settings.json'
    sp.write_bytes(BOM + json.dumps({'model': 'opus'}).encode('utf-8'))
    ok, _msg = outputstyles.select('Learning', None, dirs.cfg)
    assert ok is True
    assert _settings(sp) == {'model': 'opus', 'outputStyle': 'Learning'}


@pytest.mark.xfail(strict=True, reason=(
    "outputstyles.py:192 _load reads settings.json as utf-8, so a BOM makes current() "
    "fall back to 'default' for a file that names another style"))
def test_current_reads_the_style_from_a_settings_file_with_a_bom(dirs):
    (Path(dirs.cfg) / 'settings.json').write_bytes(
        BOM + json.dumps({'outputStyle': 'Learning'}).encode('utf-8'))
    assert outputstyles.current(None, dirs.cfg) == 'Learning'


# ── defects: device names, null entries, failed-write wording ─

@pytest.mark.xfail(strict=True, reason=(
    "outputstyles.py:246 _slug keeps Windows device names (CON, NUL, COM1, LPT1...) as "
    "the file stem; on Windows CON.md and NUL.md name the device, not a style file"))
def test_device_names_are_not_used_as_style_file_stems():
    for name in sorted(WINDOWS_DEVICES):
        stem = outputstyles._slug(name).split('.')[0].upper()
        assert stem not in WINDOWS_DEVICES, f'{name!r} slugs to the device stem {stem!r}'


@pytest.mark.xfail(strict=True, reason=(
    "automode.py:103 str(e) turns a null environment entry into the prose rule 'None', "
    "which the classifier then reads as an environment rule"))
def test_a_null_environment_entry_is_not_read_as_the_text_none(account):
    account.write_text(json.dumps({'autoMode': {'environment': ['$defaults', None, 'Org: acme']}}),
                       encoding='utf-8')
    assert automode.environment() == ['$defaults', 'Org: acme']


@pytest.mark.xfail(strict=True, reason=(
    "ccsettings.py:228 returns the success wording 'set <key>' when hooks._save fails, so "
    "automode.set_default_mode reports a failed write as 'set permissions.defaultMode'"))
def test_a_failed_default_mode_write_does_not_use_success_wording(account, monkeypatch):
    account.write_text(json.dumps({'model': 'opus'}), encoding='utf-8')
    monkeypatch.setattr(config, 'write_json_atomic', lambda *a, **k: False)
    ok, msg = automode.set_default_mode('auto', 'acct')
    assert ok is False
    assert not msg.startswith('set ')
