"""T-1360 · claude_sessions/versions.py: marketplace entry reading, version
resolution, clone HEAD and same-version match.

Source slice: the card names lines 607-683 at tip 10d688c0. In THIS checkout
the same branches sit at versions.py:649-737 — _marketplace_entries 649-664,
_entry_version 667-688, _clone_head 691-720, _is_sha 723-724,
_same_version 727-737 (card line numbers are 42-54 lower than this tree).

Selected branches, denial/fail-closed first, then boundaries, then error
paths; card number first, this checkout's line second:
1. PREMISE (card 658 -> 702-706): a HEAD of 'ref: ../../<file>' would read a
   file outside .git. The source's realpath containment refutes the premise,
   so the original assertion is retained as @pytest.mark.xfail(strict=True)
   and a companion test pins the fail-closed '' it actually returns.
2. card 631-633 -> 675-676: no entry ({} or None) gives ('', '').
3. card 635-641 -> 679-685: an explicit version wins over a sha; the sha is
   cut to 12 characters.
4. card 642-643 -> 686-687 + 693-695: './', '.' or '' reads the clone HEAD
   through entry _root; a missing root yields '' and never the working
   directory's own .git (cwd decoy).
5. card 644 -> 688: other git sources return ('', ref) without reading the
   clone — a readable detached-HEAD decoy proves the absence of the read.
6. card 654-655 -> 700-701: a detached HEAD (bare sha) returns its first 12
   characters (kept as a pin; duplicates a CRLF variant in
   tests/v1/unit/test_gaps27_cs_versions_a.py).
7. card 662-667 -> 712-720: packed-refs matches the exact ref name, not a
   prefix ('refs/heads/mainline' never satisfies 'refs/heads/main'); a
   missing file returns ''.
8. card 678-682 -> 731-737: a 6-character sha never matches a longer one
   (_is_sha lower bound); a 7+ character installed sha matches its full
   offered sha, case-insensitively.
9. card 611-619 -> 654-663: rows without a usable path are skipped, entries
   without a name are skipped, a non-dict doc returns nothing; keys are
   '<name>@<marketplace>' with _root injected.
10. card 614 -> 657-658: a missing marketplace.json gives no entries, not an
    error.
Replacement probe for the duplicated detached-HEAD case (card probes list,
error paths): 696-699 — a clone whose .git holds no HEAD returns ''.

Seams: plugins.known_marketplaces is replaced with synthetic rows; every
clone is a tmp_path tree with synthetic .git/HEAD, packed-refs and
marketplace.json. No git, no network, no subprocess, no real home.
"""

import json
import os

import pytest

from claude_sessions import plugins
from claude_sessions import versions as v

A = 'a' * 40
B = 'b' * 40
D = 'd' * 40


def _clone(tmp_path, name='mkt'):
    root = tmp_path / 'plugins' / 'marketplaces' / name
    (root / '.git').mkdir(parents=True, exist_ok=True)
    return root


def _head(root, text):
    (root / '.git' / 'HEAD').write_text(text, encoding='utf-8')


def _manifest(root, doc):
    (root / '.claude-plugin').mkdir(parents=True, exist_ok=True)
    text = doc if isinstance(doc, str) else json.dumps(doc)
    (root / '.claude-plugin' / 'marketplace.json').write_text(text, encoding='utf-8')


def _rows(monkeypatch, *rows):
    monkeypatch.setattr(plugins, 'known_marketplaces', lambda cfg_dir=None: list(rows))


@pytest.mark.xfail(
    strict=True,
    reason="card premise refuted by source: versions.py:703-706 in this "
           "checkout joins HEAD's ref through os.path.realpath and requires "
           "path.startswith(git + os.sep), so 'ref: ../../outside_ref' "
           "returns '' and the outside file is never read")
def test_a_head_ref_pointing_outside_the_git_directory_would_be_read(tmp_path):
    """Card probe 1, original PREMISE assertion retained as strict xfail:
    if the containment check at versions.py:705 were removed this xpasses
    (red), which is exactly the regression this pair pins."""
    root = _clone(tmp_path)
    (root.parent / 'outside_ref').write_text(A + '\n', encoding='utf-8')
    _head(root, 'ref: ../../outside_ref\n')
    assert v._clone_head(str(root)) == A[:12]


def test_a_head_ref_cannot_point_outside_the_git_directory(tmp_path):
    """Companion fail-closed pin for the 705-706 containment return: the
    escape attempt yields '' and the outside file is not consumed."""
    root = _clone(tmp_path)
    (root.parent / 'outside_ref').write_text(A + '\n', encoding='utf-8')
    _head(root, 'ref: ../../outside_ref\n')
    assert v._clone_head(str(root)) == ''


def test_no_entry_or_an_unusable_one_offers_nothing():
    assert v._entry_version({}) == ('', '')
    assert v._entry_version(None) == ('', '')


def test_an_explicit_version_wins_and_a_sha_is_cut_to_twelve(tmp_path):
    assert v._entry_version({'version': '2.0.0', 'source': {'sha': A, 'ref': 'v2'}}) == ('2.0.0', 'v2')
    assert v._entry_version({'source': {'sha': B}}) == (B[:12], '')


@pytest.mark.parametrize('source', ['./', '.', ''])
def test_a_self_source_reads_the_clone_head_and_a_missing_root_yields_nothing(tmp_path, monkeypatch, source):
    root = _clone(tmp_path)
    _head(root, 'ref: refs/heads/main\n')
    (root / '.git' / 'refs' / 'heads').mkdir(parents=True)
    (root / '.git' / 'refs' / 'heads' / 'main').write_text(D + '\n', encoding='utf-8')
    assert v._entry_version({'source': source, '_root': str(root)}) == (D[:12], '')

    empty = tmp_path / 'empty'
    empty.mkdir()
    monkeypatch.chdir(empty)
    assert v._entry_version({'source': source, '_root': ''}) == ('', '')


def test_a_missing_root_never_reads_the_working_directory_clone(tmp_path, monkeypatch):
    """versions.py:686-687 into the _clone_head guard at 693-695 — without the
    `if not root: return ''` guard, os.path.join('', '.git', 'HEAD') is the
    working directory's own .git, and this decoy HEAD (a bare sha) would be
    offered. The card's probe 4 premise says a missing root yields ''; the
    source agrees, so this is a plain passing pin, not an xfail."""
    here = tmp_path / 'here'
    here.mkdir()
    (here / '.git').mkdir()
    (here / '.git' / 'HEAD').write_text(B + '\n', encoding='utf-8')
    monkeypatch.chdir(here)
    assert v._entry_version({'source': './', '_root': ''}) == ('', '')


def test_other_git_sources_return_their_ref_without_reading_the_clone(tmp_path):
    """versions.py:688 — the non-git source return. HEAD is a readable
    detached sha on purpose: had the branch fallen through to _clone_head
    the offer would be B[:12], so '' proves no clone read happened."""
    root = _clone(tmp_path)
    _head(root, B + '\n')
    entry = {'_root': str(root), 'source': {
        'source': 'git-subdir', 'url': 'https://example.invalid/x.git', 'ref': 'v1.5.5'}}
    assert v._entry_version(entry) == ('', 'v1.5.5')


def test_a_detached_head_is_its_first_twelve_characters(tmp_path):
    """versions.py:700-701 — inversion of the startswith('ref:') test would
    send a bare sha down the ref path and return ''."""
    root = _clone(tmp_path)
    _head(root, B + '\n')
    assert v._clone_head(str(root)) == B[:12]


def test_a_clone_without_a_head_file_offers_nothing(tmp_path):
    """versions.py:696-699 — the HEAD open raising OSError (missing .git/HEAD
    and missing .git entirely) returns ''; if that return were dropped the
    OSError would escape instead of yielding ''."""
    root = _clone(tmp_path)  # .git exists, HEAD does not
    assert v._clone_head(str(root)) == ''
    no_git = tmp_path / 'not-a-clone'
    no_git.mkdir()
    assert v._clone_head(str(no_git)) == ''


def test_packed_refs_match_the_exact_name_and_a_missing_file_is_empty(tmp_path):
    root = _clone(tmp_path)
    _head(root, 'ref: refs/heads/main\n')
    (root / '.git' / 'packed-refs').write_text(
        '# pack-refs with: peeled\n%s refs/heads/mainline\n%s refs/heads/main\n' % ('f' * 40, D),
        encoding='utf-8')
    assert v._clone_head(str(root)) == D[:12]

    bare = _clone(tmp_path, 'bare')
    _head(bare, 'ref: refs/heads/main\n')
    assert v._clone_head(str(bare)) == ''


def test_same_version_needs_seven_characters_before_a_sha_matches():
    """versions.py:731-737 via _is_sha 723-724 — 'abc' dies if the {7,40}
    floor drops to {1,40}; 'abcdef' is the real boundary and dies if it
    drops to {6,40}; 'ABCDEF0' dies if the casefold is removed; the 12-vs-40
    pair dies if the (cur, avail) prefix pair is dropped; the last dies if
    the (sha, avail) pair is dropped."""
    assert v._same_version('abc', 'abcdef0' + '1' * 33) is False
    assert v._same_version('abcdef', 'abcdef' + '1' * 34) is False
    assert v._same_version('abcdef0', 'abcdef0' + '1' * 33) is True
    assert v._same_version('ABCDEF0', 'abcdef0' + '1' * 33) is True
    assert v._same_version('abcdef0123', 'abcdef0123' + '4' * 30) is True
    assert v._same_version('1.0.0', 'a' * 40, 'a' * 12) is True


def test_a_nameless_entry_is_skipped_and_keys_are_name_at_marketplace(tmp_path, monkeypatch):
    root = _clone(tmp_path)
    _manifest(root, {'plugins': [{'version': '1'}, 'stray',
                                 {'name': 'alpha', 'version': '1.0.0'}, {'name': ''}]})
    _rows(monkeypatch, {'name': 'mkt', 'path': str(root)})
    entries = v._marketplace_entries()
    assert set(entries) == {'alpha@mkt'}
    assert entries['alpha@mkt']['version'] == '1.0.0'
    assert entries['alpha@mkt']['_root'] == str(root)


def test_a_manifest_that_is_not_an_object_yields_nothing(tmp_path, monkeypatch):
    root = _clone(tmp_path)
    _manifest(root, '[{"name": "alpha"}]')
    _rows(monkeypatch, {'name': 'mkt', 'path': str(root)})
    assert v._marketplace_entries() == {}


def test_a_missing_manifest_gives_no_entries_not_an_error(tmp_path, monkeypatch):
    """versions.py:657-658 — plugins._read_json's {} default must carry the
    missing file; if it were dropped the open would raise. Rows 2-3 cover
    the 654-656 skip of rows whose path is not a usable string."""
    root = _clone(tmp_path)
    _rows(monkeypatch, {'name': 'mkt', 'path': str(root)},
          {'name': 'none', 'path': None}, {'name': 'empty', 'path': ''})
    assert v._marketplace_entries() == {}
