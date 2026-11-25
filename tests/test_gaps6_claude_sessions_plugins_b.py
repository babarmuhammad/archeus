"""T-1277: claude_sessions/plugins.py:131-244 and 457-487 at 6bbd3b44 (plugin review and provenance cannot bless uninspected content).

Selected candidates, not measured coverage. Ranked, with the closest existing test:
1  475 no local clone and no consent: refused     tests/test_plugins_worktrees.py covers install gating, not this confirm branch
2  468 traversal name stays inside the root       none; strict xfail below
3  487 gate verdict and plan bind the plugin      tests/test_plugins_worktrees.py covers install gating only
4  480 unreadable tree propagates, no consent     none
5  485 agents/ is agent, all else skill, once     none
6  175 same plugin in two scopes stays two rows   tests/test_plugins_worktrees.py:24 fixture, no scope assertion
7  149 malformed marketplace shape not trusted    none; strict xfail below
8  210 packaging names excluded, look-alikes kept tests/test_plugins_worktrees.py:75 covers README and package only
9  239 same name in two plugins: source-order owner tests/test_plugins_worktrees.py:64 checks one owner per name
10 140 corrupt or scalar inventory, file untouched tests/test_plugins_worktrees.py:99 checks no crash, not no rewrite

Branch each test catches: 475 (no-clone confirm branch), 468 (root candidate loop), 487 (gate
return and plan build), 480 (walk error path), 485 (kind classification), 175 (installed row
per entry, clipping), 149 (known_marketplaces source shape, xfail), 210 (_NOT_CONTENT filter),
239 (provenance_index overwrite order), 140 (_read_json default fallback).

ROUND 9 RE-RUN (same card, this checkout).
Checked tip: .git/refs/heads/master = 98ff2e172462e1921da257594787fee9e3bce252 (no git
binary in this container, so the ref file was read, not `git rev-parse`). In THIS file the
card's two slices are claude_sessions/plugins.py:131-246 (plugins_dir, _read_json,
known_marketplaces, installed, contents, provenance_index) and :471-509 (review_plugin);
the card's 131-244 / 457-487 at 6bbd3b44 names the same two blocks.
Two card probes state a premise the source does not bear here, so they stay ordinary
passing tests and NO strict xfail is used for them:
  · probe 2 (traversal): review_plugin bounds the joined name at :483-487 - realpath of
    base and candidate, then a normcase prefix test with os.sep appended - so
    '../../outside' is refused outright and never reaches :498.
  · probe 7 (malformed marketplace): known_marketplaces coerces the entry and the source
    with isinstance at :149-150, so no `.get` on a scalar can raise.
The twelve tests above are kept unchanged. The eleven tests at the bottom of this file are the
round-9 selection: the ten probes, plus one strict-xfail defect probe. Each docstring names the
source branch whose removal or inversion it catches; every one of them kills a mutation that no
other test in this repository's plugin suite kills (verified with a scratch mutant harness, see
the card report):
  1  500-503 an entry that ESCAPES the bundle is refused - the DIRECTORY half of `dirs + files`
  2  490-497 the no-clone consent verdict is bool()-coerced and never reaches the gate or _cli
  3  479-489 the marketplace NAMED by the id is the one whose clone is scanned, not the first row
  4  498-509 an existing but EMPTY clone is still gated, never self-approved
  5  187    installed() rows sort case-insensitively by (marketplace, name)
  6  158    known_marketplaces() rows sort case-insensitively by name
  7  222-223 a kind folder holding only packaging names adds no bucket at all, not `'hook': []`
  8  498-508 the plan keeps the WALKER's order and each label is built from its own `rel`
  9  135-141 an unreadable inventory falls back per call, is left in place, and reads fine again
  10 206-221 a kind folder whose listing dies AFTER some names were read is dropped, not half
             -labelled (`continue`, not `pass`)
  11 499-509 DEFECT (strict xfail): os.walk's default onerror=None silently drops a subdirectory
             it cannot scandir, and the surviving files are still gated as a full review
"""

import builtins
import json
import os
import types

import pytest

from claude_sessions import config as _c
from claude_sessions import diffview, plugins, skillscan


@pytest.fixture
def review(monkeypatch, tmp_path):
    root = tmp_path / 'market'
    (root / 'plugins').mkdir(parents=True)
    rec = types.SimpleNamespace(root=root, gate=[], gate_result=True, confirms=[],
                                confirm_result=False)

    def gate(root_, plan, source=''):
        rec.gate.append((root_, plan, source))
        return rec.gate_result

    def confirm(old, new, title):
        rec.confirms.append((old, new, title))
        return rec.confirm_result

    monkeypatch.setattr(plugins, 'known_marketplaces', lambda cfg_dir=None: [
        {'name': 'm', 'path': str(root), 'source': '', 'repo': '', 'updated': ''}])
    monkeypatch.setattr(skillscan, 'review_gate', gate)
    monkeypatch.setattr(diffview, 'confirm', confirm)
    return rec


def plugin_tree(root, *files):
    for rel in files:
        path = root / 'plugins' / 'p' / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'x\n')


def test_uncloned_plugin_needs_consent_and_is_never_scanned(review):
    review.confirm_result = False
    assert plugins.review_plugin('p', 'm') is False
    assert review.gate == [] and len(review.confirms) == 1
    assert review.confirms[0][2] == 'Install without review?'
    review.confirm_result = True
    assert plugins.review_plugin('p', 'm') is True
    assert review.gate == []


def test_traversal_name_cannot_inspect_outside_the_marketplace(review, tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'x.md').write_bytes(b'x\n')
    plugins.review_plugin('../../outside', 'm')
    assert not any(os.path.normpath(c[0]) == os.path.normpath(str(outside))
                   for c in review.gate)


def test_gate_verdict_and_plan_bind_the_selected_plugin(review):
    plugin_tree(review.root, 'plugin.json', 'agents/a.md', 'skills/s/SKILL.md')
    review.gate_result = False
    assert plugins.review_plugin('p', 'm') is False
    (root, plan, source), = review.gate
    assert os.path.normpath(root) == os.path.normpath(str(review.root / 'plugins' / 'p'))
    assert source == 'p@m'
    assert sorted(rel for rel, _, _ in plan) == ['agents/a.md', 'plugin.json',
                                                 'skills/s/SKILL.md']
    assert all(label == f'(plugin p@m) {rel}' for rel, label, _ in plan)


def test_unreadable_tree_propagates_instead_of_consent(review, monkeypatch):
    plugin_tree(review.root, 'plugin.json')

    def unreadable(top, *a, **k):
        raise OSError('synthetic-unreadable')

    monkeypatch.setattr(os, 'walk', unreadable)
    with pytest.raises(OSError, match='synthetic-unreadable'):
        plugins.review_plugin('p', 'm')
    assert review.gate == [] and review.confirms == []


def test_plan_classifies_agents_and_lists_each_file_once_without_opening(review):
    plugin_tree(review.root, 'agents/a.md', 'agents/deep/b.md', 'commands/c.md',
                'agentsx/d.md', 'hooks/h.json', 'skills/s/SKILL.md')

    def no_open(*a, **k):
        raise AssertionError('review_plugin opened a file')

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(builtins, 'open', no_open)
        plugins.review_plugin('p', 'm')
    (root, plan, source), = review.gate
    assert len(plan) == 6
    assert {rel: kind for rel, _, kind in plan} == {
        'agents/a.md': 'agent', 'agents/deep/b.md': 'agent', 'commands/c.md': 'skill',
        'agentsx/d.md': 'skill', 'hooks/h.json': 'skill', 'skills/s/SKILL.md': 'skill'}


def _write_installed(acct, plugins_by_key):
    d = acct / 'plugins'
    d.mkdir(parents=True, exist_ok=True)
    (d / 'installed_plugins.json').write_text(json.dumps({'version': 2, 'plugins': plugins_by_key}),
                                              encoding='utf-8')


def test_same_plugin_in_two_scopes_stays_two_rows_with_their_own_clips(tmp_path, monkeypatch):
    acct = tmp_path / 'acct'
    _write_installed(acct, {'p@m': [
        {'scope': 'user', 'version': '1.2.3-long-version', 'gitCommitSha': '0123456789abcdef',
         'installPath': '/a'},
        {'scope': 'project', 'version': '9.9', 'gitCommitSha': 'fedcba9876543210',
         'installPath': '/b'}]})
    decoy = tmp_path / 'decoy'
    _write_installed(decoy, {'decoy@m': [{'scope': 'user', 'installPath': '/d'}]})
    monkeypatch.setattr(_c, 'config_dir', str(decoy))
    rows = plugins.installed(str(acct))
    assert [(r['key'], r['scope'], r['version'], r['sha'], r['path']) for r in rows] == [
        ('p@m', 'user', '1.2.3-long-v', '0123456789ab', '/a'),
        ('p@m', 'project', '9.9', 'fedcba987654', '/b')]


def test_null_marketplace_entry_is_an_empty_row(tmp_path):
    cfg = tmp_path / 'acct' / 'plugins'
    cfg.mkdir(parents=True)
    (cfg / 'known_marketplaces.json').write_text(json.dumps({
        'ok': None, 'good': {'source': {'source': 'github', 'repo': 'acme/g'}}}), encoding='utf-8')
    rows = {r['name']: r for r in plugins.known_marketplaces(str(tmp_path / 'acct'))}
    assert rows['good']['repo'] == 'acme/g'
    assert rows['ok']['repo'] == '' and rows['ok']['source'] == ''


def test_malformed_source_shape_is_not_trusted_metadata(tmp_path):
    cfg = tmp_path / 'acct' / 'plugins'
    cfg.mkdir(parents=True)
    (cfg / 'known_marketplaces.json').write_text(json.dumps({
        'good': {'source': {'source': 'github', 'repo': 'acme/g'}, 'installLocation': '/g'},
        'bad': {'source': 'https://evil.example/x'}}), encoding='utf-8')
    rows = {r['name']: r for r in plugins.known_marketplaces(str(tmp_path / 'acct'))}
    assert rows['good']['repo'] == 'acme/g'
    assert rows.get('bad', {}).get('repo', '') == ''


def test_packaging_names_are_excluded_and_look_alikes_kept(tmp_path):
    install = tmp_path / 'inst'
    for rel in ('skills/Readme.md', 'skills/license/x.md', 'skills/readme-tools/SKILL.md',
                'skills/package-helper/SKILL.md', 'agents/README.md', 'agents/package.json',
                'agents/packager.md', 'agents/tsconfig.json', 'agents/tsconfig-extra.md',
                'agents/notes.txt', '.mcp.json'):
        path = install / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'{}\n' if rel.endswith('.json') else b'x\n')
    assert plugins.contents(str(install)) == {
        'skill': ['package-helper', 'readme-tools'],
        'agent': ['packager', 'tsconfig-extra'],
        'mcp': ['(mcp servers)'],
    }


def test_same_content_name_in_two_plugins_has_source_order_owner(monkeypatch):
    installed = [{'key': 'a@m', 'path': '/pa'}, {'key': 'b@m', 'path': '/pb'}]
    trees = {'/pa': {'skill': ['shared'], 'hook': ['shared']},
             '/pb': {'skill': ['shared'], 'agent': ['shared']}}
    monkeypatch.setattr(plugins, 'installed', lambda cfg_dir=None: installed)
    monkeypatch.setattr(plugins, 'contents', lambda path: trees[path])
    idx = plugins.provenance_index('ignored')
    assert idx['skill'] == {'shared': 'b@m'}
    assert idx['hook'] == {'shared': 'a@m'}
    assert idx['agent'] == {'shared': 'b@m'}


def test_corrupt_or_scalar_inventory_falls_back_without_rewriting(tmp_path):
    bad = tmp_path / 'bad'
    (bad / 'plugins').mkdir(parents=True)
    (bad / 'plugins' / 'installed_plugins.json').write_bytes(b'{not json')
    (bad / 'plugins' / 'known_marketplaces.json').write_bytes(b'[1, 2]')
    bom = tmp_path / 'bom'
    (bom / 'plugins').mkdir(parents=True)
    (bom / 'plugins' / 'installed_plugins.json').write_bytes(
        b'\xef\xbb\xbf' + json.dumps({'plugins': {'p@m': [{'scope': 'user'}]}}).encode())
    (bom / 'plugins' / 'known_marketplaces.json').write_bytes(b'42')

    def snapshot():
        return {str(f): f.read_bytes() for f in tmp_path.rglob('*') if f.is_file()}

    before = snapshot()
    assert plugins.installed(str(bad)) == []
    assert plugins.known_marketplaces(str(bad)) == []
    assert [r['key'] for r in plugins.installed(str(bom))] == ['p@m']
    assert plugins.known_marketplaces(str(bom)) == []
    assert snapshot() == before


def test_plugin_with_a_file_resolving_outside_the_bundle_is_refused(review, monkeypatch, tmp_path):
    plugin_tree(review.root, 'plugin.json', 'agents/evil.md')
    outside = str(tmp_path / 'outside' / 'secret.md')
    real = os.path.realpath
    want = os.path.join('agents', 'evil.md')

    def fake(p, *a, **k):
        if os.path.normpath(str(p)).endswith(want):
            return outside
        return real(p, *a, **k)

    monkeypatch.setattr(os.path, 'realpath', fake)
    review.gate_result = True
    assert plugins.review_plugin('p', 'm') is False
    assert review.gate == []


# ── round 9 (T-1277 re-run at 98ff2e17): ten branches no assertion in tests/ reaches ──
#
# Ranked denial/fail-closed first, then boundaries, then error paths. Line numbers are this
# checkout of claude_sessions/plugins.py.


def _acct_with_installed(acct, by_key):
    d = acct / 'plugins'
    d.mkdir(parents=True, exist_ok=True)
    (d / 'installed_plugins.json').write_text(json.dumps({'version': 2, 'plugins': by_key}),
                                              encoding='utf-8')
    return str(acct)


def _acct_with_marketplaces(acct, by_name):
    d = acct / 'plugins'
    d.mkdir(parents=True, exist_ok=True)
    (d / 'known_marketplaces.json').write_text(json.dumps(by_name), encoding='utf-8')
    return str(acct)


def _no_cli(monkeypatch):
    ran = []
    monkeypatch.setattr(plugins, '_cli',
                        lambda *a, **k: ran.append(a) or (True, 'must not run'))
    return ran


def _clone(market_root, name, *rels):
    cand = market_root / 'plugins' / name
    for rel in rels:
        path = cand / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'x\n')
    return cand


# 1. plugins.py:500-503 - `for fn in dirs + files` guards the DIRECTORY entries too.
def test_a_directory_escaping_the_bundle_is_refused_before_the_plan_is_built(review,
                                                                              monkeypatch,
                                                                              tmp_path):
    """plugins.py:500-503. An escaping DIRECTORY entry is refused outright; the closest
    existing tests fake a FILE resolving out (this file) or the plugin root itself
    (test_gaps27_cs_plugins_a), so dropping `dirs +` from that loop is otherwise invisible.
    """
    _clone(review.root, 'p', 'plugin.json', 'sub/inside.md')
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'leak.md').write_bytes(b'x\n')
    real = os.path.realpath
    want = os.path.join('plugins', 'p', 'sub')

    def fake(p, *a, **k):
        if os.path.normpath(str(p)).endswith(want):
            return real(str(outside))
        return real(p, *a, **k)

    monkeypatch.setattr(os.path, 'realpath', fake)
    review.gate_result = True
    assert plugins.review_plugin('p', 'm') is False
    assert review.gate == [] and review.confirms == []


# 2. plugins.py:490-497 - the consent verdict is bool()-coerced and never reaches the gate.
def test_the_consent_verdict_is_coerced_and_never_reaches_the_gate(review, monkeypatch):
    """plugins.py:493 `return bool(diffview.confirm(...))`. Every existing consent test hands
    back a real True/False, so the bool() around the prompt answer is unpinned: a modal that
    answers 1 or '' would be handed to the caller as a non-bool, and an inverted guard would
    send an unreviewed install to _cli.
    """
    ran = _no_cli(monkeypatch)
    review.confirm_result = 1
    assert plugins.review_plugin('p', 'm') is True
    review.confirm_result = ''
    assert plugins.review_plugin('p', 'm') is False
    assert len(review.confirms) == 2 and review.gate == []
    assert ran == [], 'an uninspected plugin reached the CLI'


# 3. plugins.py:479-489 - the marketplace NAMED by the id is the one whose clone is read.
def test_the_named_marketplace_is_the_one_whose_clone_is_inspected(monkeypatch, tmp_path):
    """plugins.py:479-480 `next((m for m in known_marketplaces(cfg_dir) if m['name'] ==
    marketplace), None)`. Every existing review test registers ONE marketplace, so a
    startswith()/first-row selector that reads a different marketplace's copy of the same
    plugin name - and blesses it - is otherwise unpinned.
    """
    a_root = tmp_path / 'market-a'
    b_root = tmp_path / 'market-b'
    for root in (a_root, b_root):
        (root / 'plugins').mkdir(parents=True)
    _clone(a_root, 'p', 'only_in_a.md')
    _clone(b_root, 'p', 'only_in_b.md')
    acct = tmp_path / 'acct'
    cfg = _acct_with_marketplaces(acct, {
        'm': {'source': {'source': 'github', 'repo': 'acme/a'},
              'installLocation': str(a_root)},
        'mm': {'source': {'source': 'github', 'repo': 'acme/b'},
               'installLocation': str(b_root)}})
    monkeypatch.setattr(_c, 'config_dir', str(tmp_path / 'decoy-home'))
    rec = types.SimpleNamespace(gate=[], confirms=[], gate_result=True)

    def gate(root_, plan, source=''):
        rec.gate.append((root_, plan, source))
        return rec.gate_result

    monkeypatch.setattr(skillscan, 'review_gate', gate)
    monkeypatch.setattr(diffview, 'confirm',
                        lambda *a: rec.confirms.append(a) or False)
    assert plugins.review_plugin('p', 'mm', cfg_dir=cfg) is True
    (root_, plan, source), = rec.gate
    assert os.path.normpath(root_) == os.path.normpath(str(b_root / 'plugins' / 'p'))
    assert [rel for rel, _, _ in plan] == ['only_in_b.md'], 'a row from the other marketplace'
    assert source == 'p@mm'
    assert rec.confirms == []


# 4. plugins.py:488-490, 498-509 - an existing but empty clone is gated, never self-approved.
def test_an_empty_clone_is_still_gated_and_never_self_approved(review):
    """plugins.py:498-509. A plugin directory with no files still hands review_gate an empty
    plan and returns ITS verdict; every existing gate test plants at least one file, so the
    plausible 'nothing to review, proceed' short circuit is otherwise invisible.
    """
    (review.root / 'plugins' / 'p').mkdir(parents=True)
    review.gate_result = False
    assert plugins.review_plugin('p', 'm') is False
    (root_, plan, source), = review.gate
    assert plan == [] and source == 'p@m'
    assert os.path.normpath(str(root_)) == os.path.normpath(str(review.root / 'plugins' / 'p'))
    assert review.confirms == [], 'an empty clone must not be sold as "not cloned locally"'


# 5. plugins.py:187 - installed() sorts on case-folded marketplace and name.
def test_installed_rows_sort_case_insensitively_by_marketplace_then_name(tmp_path):
    """plugins.py:187 `out.sort(key=lambda r: (r['marketplace'].lower(), r['name'].lower()))`.
    test_gaps27_cs_plugins_a asserts row order for two lowercase keys only, so dropping
    `.lower()` (or the sort) and reordering the page is otherwise unpinned.
    """
    acct = _acct_with_installed(tmp_path / 'acct', {
        'Beta@m': [{'scope': 'user', 'installPath': '/b'}],
        'alpha@m': [{'scope': 'user', 'installPath': '/a'}],
        'Gamma@M2': [{'scope': 'user', 'installPath': '/g'}]})
    assert [r['key'] for r in plugins.installed(acct)] == ['alpha@m', 'Beta@m', 'Gamma@M2']


# 6. plugins.py:158 - known_marketplaces() sorts on the case-folded name.
def test_marketplace_rows_sort_case_insensitively_by_name(tmp_path):
    """plugins.py:158 `out.sort(key=lambda r: r['name'].lower())`. The closest existing tests
    (test_plugins_worktrees.py:51, test_gaps27_cs_plugins_a) read one marketplace row, so the
    order of the marketplace half of the page is unpinned.
    """
    cfg = _acct_with_marketplaces(tmp_path / 'acct', {
        name: {'source': {'source': 'github', 'repo': 'acme/' + name}}
        for name in ('Beta', 'alpha', 'gamma')})
    assert [r['name'] for r in plugins.known_marketplaces(cfg)] == ['alpha', 'Beta', 'gamma']


# 7. plugins.py:222-223 - a folder of nothing but packaging names adds no bucket at all.
def test_a_folder_of_only_packaging_names_adds_no_bucket_at_all(tmp_path):
    """plugins.py:222 `if names:`. The packaging tests that exist (test_plugins_worktrees.py:75,
    this file) assert README/package are absent from a bucket that still has real rows, so an
    empty `'hook': []` bucket - which the flat managers render as a capability the plugin does
    not have - is otherwise unpinned.
    """
    install = tmp_path / 'inst'
    for rel in ('hooks/package.json', 'hooks/README.md', 'skills/real/SKILL.md'):
        path = install / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'{}\n' if rel.endswith('.json') else b'x\n')
    assert plugins.contents(str(install)) == {'skill': ['real']}


# 8. plugins.py:498-508 - the plan keeps the WALKER's order and the labels bind to `rel`.
def test_the_plan_keeps_walk_order_and_labels_each_entry_with_its_own_rel(review, monkeypatch):
    """plugins.py:498-508. review_plugin appends in os.walk order and builds the label from
    `rel`; the existing plan assertions use sorted()/all()/len(), so a sorted, reversed or
    absolute-path plan - which is what the reviewer actually reads, and what decides whether
    the entry that looks inspected is the one that gets installed - is unpinned. os.walk is
    scripted to hand back a deliberately non-alphabetical order.
    """
    _clone(review.root, 'p', 'plugin.json', 'agents/zeta.md', 'agents/alpha.md',
           'skills/s/SKILL.md')
    r = str(review.root / 'plugins' / 'p')

    def scripted(top, *a, **k):
        assert os.path.normpath(top) == os.path.normpath(r)
        yield top, ['agents', 'skills'], ['plugin.json']
        yield os.path.join(top, 'agents'), [], ['zeta.md', 'alpha.md']
        yield os.path.join(top, 'skills'), ['s'], []
        yield os.path.join(top, 'skills', 's'), [], ['SKILL.md']

    monkeypatch.setattr(os, 'walk', scripted)
    review.gate_result = True
    assert plugins.review_plugin('p', 'm') is True
    (_root, plan, _source), = review.gate
    assert [rel for rel, _, _ in plan] == ['plugin.json', 'agents/zeta.md', 'agents/alpha.md',
                                           'skills/s/SKILL.md']
    assert [label for _, label, _ in plan] == ['(plugin p@m) ' + rel for rel, _, _ in plan]
    assert all(not os.path.isabs(rel) for rel, _, _ in plan)
    assert [kind for _, _, kind in plan] == ['skill', 'agent', 'agent', 'skill']


# 9. plugins.py:135-141 - an unreadable inventory falls back per call and is left alone.
def test_an_unreadable_inventory_falls_back_without_quarantining_the_cli_file(tmp_path,
                                                                              monkeypatch):
    """plugins.py:136-141. The corrupt-file tests (test_plugins_worktrees.py:99, this file)
    assert one read returns the default; nobody asserts that the CLI's own files are neither
    rewritten nor moved aside, nor that the SAME call succeeds again once the fault is gone -
    a cached or quarantining fallback is otherwise invisible.
    """
    acct = tmp_path / 'acct'
    cfg = _acct_with_installed(acct, {'p@m': [{'scope': 'user', 'installPath': '/a'}]})
    _acct_with_marketplaces(acct, {'m': {'source': {'source': 'github', 'repo': 'acme/m'}}})
    inv = acct / 'plugins' / 'installed_plugins.json'
    mkts = acct / 'plugins' / 'known_marketplaces.json'
    before = {str(inv): inv.read_bytes(), str(mkts): mkts.read_bytes()}
    real_open = builtins.open

    def guarded(file, *a, **k):
        if os.path.normpath(str(file)) in {str(inv), str(mkts)}:
            raise PermissionError('synthetic-unreadable')
        return real_open(file, *a, **k)

    with pytest.MonkeyPatch.context() as ctx:
        ctx.setattr(builtins, 'open', guarded)
        assert plugins.installed(cfg) == []
        assert plugins.known_marketplaces(cfg) == []
        assert plugins.provenance_index(cfg) == {}
    assert {str(inv): inv.read_bytes(), str(mkts): mkts.read_bytes()} == before
    assert [r['key'] for r in plugins.installed(cfg)] == ['p@m']
    assert [r['name'] for r in plugins.known_marketplaces(cfg)] == ['m']


# 10. plugins.py:206-221 - a kind folder whose listing breaks halfway is dropped, not half-
#     labelled: the `continue` must throw the whole bucket away.
def test_a_kind_folder_that_fails_midway_is_not_reported_as_partial_content(tmp_path,
                                                                            monkeypatch):
    """plugins.py:206-221 `except Exception: continue`. Every existing failure-injection test
    for contents() makes the whole folder unreadable before any name is collected, so nothing
    pins that a listing which dies AFTER names were appended discards the bucket instead of
    publishing a truncated capability list (the UI would show a plugin as providing only what
    was read before the fault).
    """
    install = tmp_path / 'inst'
    for rel in ('agents/a-kept.md', 'agents/z-dies.md', 'skills/real/SKILL.md'):
        path = install / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'x\n')
    real_isdir = os.path.isdir

    def flaky_isdir(path):
        if os.path.normpath(str(path)).endswith(os.path.join('agents', 'z-dies.md')):
            raise OSError('synthetic-readdir-truncated')
        return real_isdir(path)

    monkeypatch.setattr(os.path, 'isdir', flaky_isdir)
    assert plugins.contents(str(install)) == {'skill': ['real']}


# DEFECT PROBE (not one of the ten): plugins.py:499 walks with os.walk's default onerror=None.
@pytest.mark.xfail(strict=True, reason='claude_sessions/plugins.py:499 walks with os.walk root '
                   'and no onerror, so CPython silently drops a subdirectory it cannot scandir '
                   'while still advertising it in dirnames; review_plugin then hands the '
                   'surviving files to review_gate as if the whole bundle had been enumerated '
                   'and returns that verdict, so an unlisted subtree is blessed as inspected')
def test_a_subtree_the_walker_could_not_read_is_never_blessed_as_inspected(review, monkeypatch):
    """plugins.py:499-509. `os.walk(root)` is called with the default onerror=None: "By default
    errors from the os.scandir() call are ignored" (Lib/os.py), and the directory that failed to
    list is simply never yielded - it is still named in its parent's dirnames, so nothing tells
    the caller the tree was cut short. os.scandir is made to fail for one subdirectory, which is
    the documented failure mode, not an invented contract. A bundle that was only partly read
    must not reach the gate: the call either refuses or lets the fault surface.
    """
    _clone(review.root, 'p', 'top.md', 'sub/deep.md')
    real_scandir = os.scandir

    def guarded(path, *a, **k):
        if os.path.normpath(str(path)).endswith(os.path.join('p', 'sub')):
            raise PermissionError('synthetic-unreadable-subdir')
        return real_scandir(path, *a, **k)

    monkeypatch.setattr(os, 'scandir', guarded)
    review.gate_result = True
    outcome = 'raised'
    try:
        outcome = plugins.review_plugin('p', 'm')
    except OSError:
        pass                       # a walker that reports the fault is an acceptable answer too
    assert review.gate == [], 'the gate was asked to bless a tree that was never fully listed'
    assert outcome in (False, 'raised')
