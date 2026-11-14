"""Gap probes for claude_sessions/plugins.py, not pinned by the existing plugin tests.

Existing coverage this file does not repeat: the verb table and argv shapes
(tests/test_gaps6_claude_sessions_plugins_a.py), '../' traversal, packaging names,
BOM and corrupt inventories and same-name owners (tests/test_gaps6_claude_sessions_plugins_b.py),
list-shaped inventories and empty installPath (tests/test_gaps22_plugins_a.py),
recommendations (tests/test_gaps10_plugins_a.py), missing installPath flag
(tests/test_plugins_worktrees.py).

Every subprocess, binary lookup, account env, URL check, scan gate and confirm
prompt is faked. Every file lives under tmp_path. Nothing reads the real home.

Strict xfails are source defects, checked against the source path, the fake seam and
tests/ before they were kept.
"""

import builtins
import json
import os
import types

import pytest

from claude_sessions import config as _c
from claude_sessions import diffview, harnesses, plugins, proc, skillscan

CLAUDE = {'id': 'claude', 'label': 'Claude Code', 'exe_names': ['claude']}
CLAUDE_VERBS = ['install', 'mkt_add', 'mkt_remove', 'mkt_update', 'remove', 'update']


@pytest.fixture
def home(monkeypatch, tmp_path):
    cfg = tmp_path / 'acct'
    (cfg / 'plugins').mkdir(parents=True)
    monkeypatch.setattr(_c, 'config_dir', str(tmp_path / 'default-home'))
    return cfg


@pytest.fixture
def cli(monkeypatch):
    rec = types.SimpleNamespace(runs=[], exe_lookups=[], env_for=[], missing=False, reply=None)

    def of(cfgdir=None):
        return CLAUDE

    def exe(hid=None):
        rec.exe_lookups.append(hid)
        return None if rec.missing else '/fake/bin/' + str(hid)

    def account_env(cfgdir=None, harness=None):
        rec.env_for.append(cfgdir)
        return {'CLAUDE_CONFIG_DIR': str(cfgdir or '')}

    def run(args, **kw):
        rec.runs.append(types.SimpleNamespace(argv=list(args), kw=kw))
        if rec.reply is not None:
            return rec.reply(args)
        return types.SimpleNamespace(returncode=0, stdout='ok', stderr='')

    monkeypatch.setattr(harnesses, 'of', of)
    monkeypatch.setattr(harnesses, 'exe', exe)
    monkeypatch.setattr(_c, 'account_env', account_env)
    monkeypatch.setattr(proc, 'run', run)
    monkeypatch.setattr(proc, 'remote_url_ok', lambda url: False)
    return rec


@pytest.fixture
def gates(monkeypatch):
    rec = types.SimpleNamespace(gate=[], confirms=[], gate_result=True, confirm_result=False)

    def gate(root, plan, source=''):
        rec.gate.append((root, plan, source))
        return rec.gate_result

    def confirm(old, new, title):
        rec.confirms.append((old, new, title))
        return rec.confirm_result

    monkeypatch.setattr(skillscan, 'review_gate', gate)
    monkeypatch.setattr(diffview, 'confirm', confirm)
    return rec


def write_json(directory, name, obj):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / name).write_text(json.dumps(obj), encoding='utf-8')


def register(home, name, location):
    write_json(home / 'plugins', 'known_marketplaces.json', {
        name: {'source': {'source': 'github', 'repo': 'acme/' + name},
               'installLocation': location}})


def market_with_plugin(tmp_path, *rels):
    root = tmp_path / 'market'
    for rel in ('p/' + r for r in rels):
        path = root / 'plugins' / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'x\n')
    (root / 'plugins').mkdir(parents=True, exist_ok=True)
    return root


def tree_bytes(root):
    return {str(p): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def test_utf16_inventory_is_empty_not_a_crash(home):
    """plugins.py:135-141 _read_json decodes utf-8-sig; a UTF-16 file raises inside the
    try and falls back to the default, so installed() at :171-173 returns []."""
    (home / 'plugins' / 'installed_plugins.json').write_bytes(
        json.dumps({'plugins': {'p@m': [{'scope': 'user'}]}}).encode('utf-16'))
    assert plugins.installed(str(home)) == []


def test_bom_and_crlf_marketplace_file_parses(home):
    """plugins.py:135-141 strips a UTF-8 BOM and json accepts CRLF whitespace, so
    known_marketplaces at :144-159 reads the rows and keeps installLocation and lastUpdated."""
    body = json.dumps({'m': {'source': {'source': 'github', 'repo': 'acme/m'},
                             'installLocation': '/loc', 'lastUpdated': '2026-01-02'}},
                      indent=2).replace('\n', '\r\n')
    (home / 'plugins' / 'known_marketplaces.json').write_bytes(b'\xef\xbb\xbf' + body.encode())
    assert plugins.known_marketplaces(str(home)) == [{
        'name': 'm', 'source': 'github', 'repo': 'acme/m', 'path': '/loc',
        'updated': '2026-01-02'}]


def test_marketplace_source_falls_back_to_url_and_nulls_are_empty(home):
    """plugins.py:150-156 uses repo, then url, then '' for the remote; a null source
    or a null entry yields empty strings rather than a crash."""
    write_json(home / 'plugins', 'known_marketplaces.json', {
        'by_url': {'source': {'source': 'git', 'url': 'https://h.example/x.git'}},
        'null_src': {'source': None, 'installLocation': None},
        'empty_src': {'source': {}},
    })
    rows = {r['name']: r for r in plugins.known_marketplaces(str(home))}
    assert rows['by_url']['repo'] == 'https://h.example/x.git'
    assert rows['null_src']['source'] == '' and rows['null_src']['repo'] == ''
    assert rows['null_src']['path'] is None
    assert rows['empty_src']['repo'] == '' and rows['empty_src']['source'] == ''


def test_unreadable_inventory_then_install_writes_nothing_locally(home, cli, monkeypatch):
    """plugins.py:135-141 swallows the OSError from open, so installed() at :171-173 returns []
    and the install at :429-440 goes to the CLI through _run at :344-368. No open for write
    may happen on the way."""
    inv = os.path.join(str(home), 'plugins', 'installed_plugins.json')
    write_json(home / 'plugins', 'installed_plugins.json', {'plugins': {}})
    real_open = builtins.open
    modes = []

    def guarded(file, mode='r', *args, **kwargs):
        modes.append(mode)
        if os.path.normcase(str(file)) == os.path.normcase(inv):
            raise PermissionError('synthetic-unreadable')
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, 'open', guarded)
    assert plugins.installed(str(home)) == []
    assert plugins.install_plugin('code-review', 'claude-plugins-official',
                                  cfgdir=str(home)) == (True, 'ok')
    assert [m for m in modes if any(c in m for c in 'wax+')] == []
    assert cli.runs[0].argv == ['/fake/bin/claude', 'plugin', 'install',
                                'code-review@claude-plugins-official']


def test_inventory_that_is_a_directory_reads_as_empty(home):
    """plugins.py:135-141: opening a directory raises IsADirectoryError or PermissionError,
    both caught, so installed() at :171-173 returns []."""
    (home / 'plugins' / 'installed_plugins.json').mkdir()
    assert plugins.installed(str(home)) == []


def test_top_level_list_inventory_is_empty(home):
    """plugins.py:139 keeps a list from _read_json, then :172 refuses it as an inventory
    because only a dict has a 'plugins' key, so installed() at :173 is []."""
    write_json(home / 'plugins', 'installed_plugins.json', [{'plugins': {'p@m': []}}])
    assert plugins.installed(str(home)) == []


def test_null_plugin_values_and_entries_yield_no_rows(home):
    """plugins.py:174-186: a null value becomes [None] at :176 and a list item that is not
    a dict is skipped at :177-178, so no rows are produced."""
    write_json(home / 'plugins', 'installed_plugins.json', {'plugins': {
        'p@m': None, 'q@m': [None, 5, 'str']}})
    assert plugins.installed(str(home)) == []


def test_key_without_at_and_with_two_ats_split_on_the_first_at(home):
    """plugins.py:175 partitions the key on its first '@': a bare key gets marketplace '',
    and the rest after the first '@' is the marketplace."""
    write_json(home / 'plugins', 'installed_plugins.json', {'plugins': {
        'solo': [{'scope': 'user'}], 'a@b@c': [{'scope': 'user'}]}})
    rows = {r['key']: (r['name'], r['marketplace']) for r in plugins.installed(str(home))}
    assert rows == {'solo': ('solo', ''), 'a@b@c': ('a', 'b@c')}


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/plugins.py:182 and :185 str(None) turns a null '
                          'version or gitCommitSha into the literal text "None" in the row')
def test_null_version_and_sha_are_not_rendered_as_None(home):
    """plugins.py:182 and :185 apply str() to e.get(..., '') as well, so a JSON null (present
    key, None value) skips the default and becomes the text 'None', which the UI shows
    as a version."""
    write_json(home / 'plugins', 'installed_plugins.json', {'plugins': {'p@m': [
        {'scope': 'user', 'version': None, 'gitCommitSha': None}]}})
    row, = plugins.installed(str(home))
    assert 'None' not in (row['version'], row['sha'])


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/plugins.py:202 contents() joins a non-string '
                          'installPath with os.path.join, so provenance_index at :243-244 raises '
                          'TypeError, against the read-defensively contract at :31-33')
def test_numeric_install_path_must_not_crash_provenance(home):
    """plugins.py:198 only tests for a falsy installPath; a number is truthy, so :202 joins it
    and raises. The module docstring at :31-33 says a stale or unfamiliar row must not crash,
    so provenance_index should answer without raising."""
    write_json(home / 'plugins', 'installed_plugins.json', {'plugins': {'p@m': [
        {'scope': 'user', 'installPath': 5}]}})
    assert plugins.provenance_index(str(home)) == {}


def test_null_install_path_is_missing_with_no_provides(home, monkeypatch):
    """plugins.py:198-199 returns {} for a null installPath, and summary() at :294-295 flags
    it missing because the path is falsy, so the row survives with provides empty."""
    monkeypatch.setattr(harnesses, 'of', lambda cfgdir=None: CLAUDE)
    write_json(home / 'plugins', 'installed_plugins.json', {'plugins': {'p@m': [
        {'scope': 'user', 'installPath': None}]}})
    s = plugins.summary(str(home))
    assert [(r['key'], r['missing'], r['provides']) for r in s['plugins']] == [
        ('p@m', True, {})]


def test_summary_reports_provides_missing_and_the_claude_verbs(home, tmp_path, monkeypatch):
    """plugins.py:268 takes the verb keys in sorted order, :294-297 attach provides and
    missing per install, and :291 names the plugins dir of this home."""
    monkeypatch.setattr(harnesses, 'of', lambda cfgdir=None: CLAUDE)
    good = tmp_path / 'cache' / 'a'
    (good / 'skills' / 's').mkdir(parents=True)
    (good / 'skills' / 's' / 'SKILL.md').write_text('x', encoding='utf-8')
    (good / '.mcp.json').write_text('{}', encoding='utf-8')
    write_json(home / 'plugins', 'installed_plugins.json', {'plugins': {
        'b@m': [{'scope': 'user', 'installPath': str(tmp_path / 'gone')}],
        'a@m': [{'scope': 'user', 'installPath': str(good)}]}})
    s = plugins.summary(str(home))
    assert s['can'] == CLAUDE_VERBS and s['readonly'] is False
    assert s['dir'] == os.path.join(str(home), 'plugins')
    assert [(r['key'], r['missing'], r['provides']) for r in s['plugins']] == [
        ('a@m', False, {'skill': ['s'], 'mcp': ['(mcp servers)']}),
        ('b@m', True, {}),
    ]


def test_unreadable_skills_folder_does_not_hide_agents(tmp_path, monkeypatch):
    """plugins.py:207-221: a listdir failure in one kind hits the except and continues, so
    the other kinds are still listed and the failed kind is simply absent."""
    install = tmp_path / 'inst'
    (install / 'skills' / 's').mkdir(parents=True)
    (install / 'agents').mkdir()
    (install / 'agents' / 'a.md').write_text('x', encoding='utf-8')
    real_listdir = os.listdir

    def listdir(path='.'):
        if os.path.basename(str(path)) == 'skills':
            raise PermissionError('synthetic-unreadable')
        return real_listdir(path)

    monkeypatch.setattr(os, 'listdir', listdir)
    assert plugins.contents(str(install)) == {'agent': ['a']}


def test_mcp_json_as_a_directory_is_not_an_mcp_server(tmp_path):
    """plugins.py:224 requires .mcp.json to be a file, so a folder with that name adds no
    'mcp' entry to what the plugin provides."""
    install = tmp_path / 'inst'
    (install / '.mcp.json').mkdir(parents=True)
    assert plugins.contents(str(install)) == {}


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/plugins.py:155 keeps a non-string installLocation '
                          'and :475 joins it, so review_plugin raises TypeError instead of asking '
                          'for consent')
def test_numeric_install_location_must_not_crash_review(home, gates, tmp_path):
    """plugins.py:155 copies installLocation without a type check; a number reaches :475
    os.path.join. The marketplace is advisory (:31-33), so review should fall back to the
    no-local-clone consent path at :482-489 instead of raising."""
    register(home, 'm', 5)
    assert plugins.review_plugin('p', 'm', cfg_dir=str(home)) is False
    assert gates.gate == [] and len(gates.confirms) == 1


def test_unregistered_marketplace_asks_consent_and_never_gates(home, gates):
    """plugins.py:471-472 finds no marketplace, so root stays '' at :482 and the consent
    prompt at :485-489 is the only outcome. The confirm answer decides the return."""
    gates.confirm_result = True
    assert plugins.review_plugin('p', 'ghost', cfg_dir=str(home)) is True
    assert gates.gate == [] and gates.confirms[0][2] == 'Install without review?'


def test_null_install_location_asks_consent(home, gates):
    """plugins.py:474 treats a falsy installLocation as no clone, so :482-489 asks for
    consent and the scan at :490 is never reached."""
    register(home, 'm', None)
    assert plugins.review_plugin('p', 'm', cfg_dir=str(home)) is False
    assert gates.gate == [] and len(gates.confirms) == 1


def test_name_that_normalises_back_inside_the_root_is_reviewed(home, gates, tmp_path):
    """plugins.py:475-478 resolves 'p/../p' to the same plugin directory, which is still under
    the marketplace plugins dir, so the scan runs on that directory at :496."""
    root = market_with_plugin(tmp_path, 'skills/s/SKILL.md')
    register(home, 'm', str(root))
    plugins.review_plugin('p/../p', 'm', cfg_dir=str(home))
    (scanned, plan, source), = gates.gate
    assert os.path.normpath(scanned) == os.path.normpath(str(root / 'plugins' / 'p'))
    assert source == 'p/../p@m'


def test_sibling_directory_sharing_the_prefix_is_refused(home, gates, tmp_path):
    """plugins.py:478 tests the prefix with os.sep appended, so 'plugins-evil' next to
    'plugins' is outside and is refused at :479 before any scan or prompt."""
    root = market_with_plugin(tmp_path)
    evil = root / 'plugins-evil' / 'x'
    evil.mkdir(parents=True)
    (evil / 'x.md').write_text('x', encoding='utf-8')
    register(home, 'm', str(root))
    assert plugins.review_plugin('../plugins-evil/x', 'm', cfg_dir=str(home)) is False
    assert gates.gate == [] and gates.confirms == []


def test_realpath_escape_is_refused_before_any_scan(home, gates, tmp_path, monkeypatch):
    """plugins.py:475-479 compares realpaths: a plugin name whose real location is outside
    the plugins dir is refused at :479. Only realpath is faked, so the test does not need
    symlink privileges, which Windows often lacks."""
    root = market_with_plugin(tmp_path)
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'x.md').write_text('x', encoding='utf-8')
    register(home, 'm', str(root))
    real_realpath = os.path.realpath

    def fake_realpath(p, *a, **k):
        if os.path.basename(os.fspath(p)) == 'evil':
            return real_realpath(str(outside))
        return real_realpath(p, *a, **k)

    monkeypatch.setattr(os.path, 'realpath', fake_realpath)
    assert plugins.review_plugin('evil', 'm', cfg_dir=str(home)) is False
    assert gates.gate == [] and gates.confirms == []


def test_review_is_repeatable_and_leaves_the_tree_unchanged(home, gates, tmp_path):
    """plugins.py:490-497 only reads the tree. A second call builds the same plan at
    :491-496, and the bytes on disk are the same before and after."""
    root = market_with_plugin(tmp_path, 'agents/a.md', 'skills/s/SKILL.md')
    register(home, 'm', str(root))
    before = tree_bytes(root)
    plugins.review_plugin('p', 'm', cfg_dir=str(home))
    plugins.review_plugin('p', 'm', cfg_dir=str(home))
    first, second = gates.gate
    assert sorted(first[1]) == sorted(second[1])
    assert tree_bytes(root) == before


def test_add_marketplace_none_and_blank_sources_are_refused_without_cli(cli):
    """plugins.py:396-398: None, '' and whitespace all collapse to '' and are refused before
    the shape check at :401 or any command at :405."""
    for source in (None, '', '   '):
        assert plugins.add_marketplace(source) == (False, 'No source given')
    assert cli.runs == []


def test_leading_dash_is_refused_after_strip(cli):
    """plugins.py:396-400 strips first, then checks for '-', so ' --x/y' is an option
    position and is refused before the owner/repo regex runs."""
    assert plugins.add_marketplace('  --x/y') == (False, 'a source cannot start with -')
    assert cli.runs == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/plugins.py:401 the owner/repo regex accepts '
                          "'.' and '..' segments, so a relative path skips the directory check "
                          'at :403 and reaches the CLI as a marketplace source')
@pytest.mark.parametrize('source', ['../..', '../evil'])
def test_relative_path_shaped_source_is_not_an_owner_repo(cli, tmp_path, monkeypatch, source):
    """plugins.py:401 is an OR chain, so a string matching the owner/repo shape never reaches
    the isdir judgement at :403. GitHub owner and repo names cannot be '.' or '..', so such a
    source should be refused here, without running the CLI."""
    monkeypatch.chdir(tmp_path)
    assert plugins.add_marketplace(source)[0] is False
    assert cli.runs == []


def test_traversal_keys_are_refused_for_remove_and_update_before_any_lookup(cli):
    """plugins.py:443-447 and :450-460 run the _ID check at :341 before _cli, so the harness
    binary is never looked up for a key with a separator, a drive, an absolute path or a dot
    lead."""
    bad = ['../x', '/etc/x', 'C:\\x', 'a\\b', 'p@m/../x', '.hidden', 'p@m/..', '']
    for key in bad:
        assert plugins.remove_plugin(key)[0] is False
        assert plugins.update_plugin(key)[0] is False
    assert cli.runs == [] and cli.exe_lookups == []


def test_plugin_id_refuses_half_empty_forms_and_none_pairs(cli):
    """plugins.py:436-439: 'p@' and '@m' are not valid ids, and None with None or '' becomes
    the empty spec, which the _ID guard at :438 refuses."""
    for name, mkt in [('p@', ''), ('@m', ''), (None, None), ('', '')]:
        ok, msg = plugins.install_plugin(name, mkt)
        assert ok is False and msg, (name, mkt)
    assert cli.runs == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="defect: claude_sessions/plugins.py:436 f-string turns a None name into "
                          "'None' and the _ID guard at :438 then accepts 'None@m' as a plugin id")
def test_none_name_with_a_marketplace_is_not_the_plugin_None(cli, home):
    """plugins.py:436 uses f'{name}@{marketplace}' with no None check, so an absent JSON name
    from a request body becomes a real plugin id 'None@m' at :438. The install should be refused."""
    assert plugins.install_plugin(None, 'm', cfgdir=str(home))[0] is False
    assert cli.runs == []


def test_blank_marketplace_name_means_all_marketplaces(cli):
    """plugins.py:423-426 strips the name, so whitespace alone takes the 'all' branch and
    the argv has no marketplace argument."""
    assert plugins.update_marketplaces('   ') == (True, 'ok')
    assert cli.runs[0].argv[1:] == ['plugin', 'marketplace', 'update']


def test_outer_whitespace_on_a_plugin_id_is_stripped_before_argv(cli):
    """plugins.py:436-437 and :444 strip the built spec and the key, so padding around a
    valid id never reaches the argv."""
    assert plugins.install_plugin('  code-review  ') == (True, 'ok')
    assert plugins.remove_plugin('  code-review@m \n') == (True, 'ok')
    assert [r.argv[-1] for r in cli.runs] == ['code-review', 'code-review@m']


def test_missing_claude_binary_is_named_and_nothing_runs(cli):
    """plugins.py:362-363 names the first exe name of the harness and returns before
    account_env and proc.run at :364."""
    cli.missing = True
    assert plugins.install_plugin('code-review', 'm') == (False, 'claude not found')
    assert cli.env_for == [] and cli.runs == []


def test_none_output_streams_are_empty_and_default_timeouts_apply(cli):
    """plugins.py:367 treats None stdout and stderr as '', so a silent success is (True, '');
    install and remove keep the 120 second default from _cli at :371."""
    cli.reply = lambda args: types.SimpleNamespace(returncode=0, stdout=None, stderr=None)
    assert plugins.install_plugin('code-review', 'm') == (True, '')
    assert plugins.remove_plugin('code-review@m') == (True, '')
    assert [r.kw['timeout'] for r in cli.runs] == [120, 120]


def test_repeated_mutations_send_identical_argv_and_write_nothing(home, cli):
    """plugins.py:387-405 keeps no state between calls, so the same request sends the same
    argv each time and no file under the home changes."""
    before = tree_bytes(home)
    assert plugins.add_marketplace('acme/m', cfgdir=str(home)) == (True, 'ok')
    assert plugins.add_marketplace('acme/m', cfgdir=str(home)) == (True, 'ok')
    first, second = cli.runs
    assert first.argv == second.argv
    assert tree_bytes(home) == before
