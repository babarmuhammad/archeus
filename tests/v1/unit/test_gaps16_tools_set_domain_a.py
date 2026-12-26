"""Round-19 gaps, tools/set_domain.py lines 84-167: the host scan (_named_in,
occurrences, skipped_occurrences), the rewrite with CRLF preservation and the
undecodable-file skip, and main's --check, argument validation and exit codes.
Only tmp_path is written; tracked files and the skip list are faked, no git.
"""

import os

import pytest

from tools import set_domain as SD


@pytest.fixture
def repo(monkeypatch, tmp_path):
    monkeypatch.setattr(SD, 'ROOT', str(tmp_path))
    monkeypatch.setattr(SD, 'SKIP', set())
    monkeypatch.setattr(SD, 'untracked_files', lambda: [])  # tmp_path is not a git repo
    monkeypatch.setattr(SD, 'link_skipped', lambda: [])

    def tracked(*rels):
        monkeypatch.setattr(SD, 'tracked_text_files', lambda: list(rels))

    return tmp_path, tracked


def _write(root, rel, data):
    path = root / rel
    path.write_bytes(data if isinstance(data, bytes) else data.encode('utf-8'))
    return path


def test_rewrite_swaps_host_returns_only_changed_files_and_leaves_others_unwritten(repo):
    root, tracked = repo
    tracked('a.txt', 'b.txt')
    _write(root, 'a.txt', 'see old.host\n')
    b = _write(root, 'b.txt', 'nothing here\n')
    os.utime(b, (1_000_000_000, 1_000_000_000))
    before = b.stat().st_mtime_ns

    assert SD.rewrite('new.host', old_host='old.host') == ['a.txt']
    assert (root / 'a.txt').read_text(encoding='utf-8') == 'see new.host\n'
    assert b.stat().st_mtime_ns == before


def test_rewrite_keeps_crlf_line_endings(repo):
    root, tracked = repo
    tracked('c.txt')
    _write(root, 'c.txt', b'a\r\nold.host\r\n')

    SD.rewrite('new.host', old_host='old.host')
    assert (root / 'c.txt').read_bytes() == b'a\r\nnew.host\r\n'


def test_rewrite_skips_undecodable_file_without_listing_or_raising(repo):
    root, tracked = repo
    tracked('bad.bin', 'ok.txt')
    _write(root, 'bad.bin', b'\xff\xfe old.host')
    _write(root, 'ok.txt', 'old.host')

    assert SD.rewrite('new.host', old_host='old.host') == ['ok.txt']
    assert (root / 'bad.bin').read_bytes() == b'\xff\xfe old.host'


def test_occurrences_maps_files_to_one_based_line_numbers_and_drops_clean_or_undecodable(repo):
    root, tracked = repo
    tracked('x.txt', 'y.txt', 'bad.bin')
    _write(root, 'x.txt', 'a\nold.host\nb\nold.host')
    _write(root, 'y.txt', 'no mention')
    _write(root, 'bad.bin', b'\xff old.host')

    assert SD.occurrences(host='old.host') == {'x.txt': [2, 4]}


def test_occurrences_scans_only_tracked_files(repo):
    root, tracked = repo
    tracked('listed.txt')
    _write(root, 'listed.txt', 'old.host')
    _write(root, 'untracked.txt', 'old.host')

    assert SD.occurrences(host='old.host') == {'listed.txt': [1]}


def test_skipped_occurrences_scans_only_the_skip_list(monkeypatch, repo):
    root, tracked = repo
    tracked('x.txt')
    monkeypatch.setattr(SD, 'SKIP', {'CHANGELOG.md'})
    _write(root, 'x.txt', 'old.host')
    _write(root, 'CHANGELOG.md', 'nothing named here')

    assert SD.skipped_occurrences(host='old.host') == {}


def test_main_check_reports_counts_and_returns_zero_without_skip_block_when_clean(
        monkeypatch, repo, capsys):
    root, tracked = repo
    tracked('a.txt')
    _write(root, 'a.txt', 'one %s\ntwo %s\n' % (SD.CURRENT, SD.CURRENT))

    assert SD.main(['set_domain.py', '--check']) == 0
    out = capsys.readouterr().out
    assert '%s is named in 1 tracked files, 2 lines' % SD.CURRENT in out
    assert 'NOT rewritten' not in out


def test_main_check_prints_held_skip_files_and_their_lines(monkeypatch, repo, capsys):
    root, tracked = repo
    tracked()
    monkeypatch.setattr(SD, 'SKIP', {'CHANGELOG.md'})
    _write(root, 'CHANGELOG.md', 'x\n%s\n' % SD.CURRENT)

    assert SD.main(['set_domain.py', '--check']) == 0
    out = capsys.readouterr().out
    assert 'NOT rewritten' in out
    assert 'CHANGELOG.md' in out and 'lines 2' in out


@pytest.mark.parametrize('argv', [['set_domain.py'], ['set_domain.py', 'a.example', 'b.example']])
def test_main_without_exactly_one_host_prints_usage_and_returns_two(argv, capsys):
    assert SD.main(argv) == 2
    out = capsys.readouterr().out
    assert out.startswith('Move both published sites')
    assert 'usage: py tools/set_domain.py <new-apex-host>' in out


@pytest.mark.parametrize('host', ['localhost', 'https://new.example', 'new.example/a/b'])
def test_main_rejects_non_bare_hostnames(host, repo, capsys):
    root, tracked = repo
    tracked('a.txt')
    _write(root, 'a.txt', 'untouched')

    assert SD.main(['set_domain.py', host]) == 2
    assert 'does not look like a bare hostname' in capsys.readouterr().out
    assert (root / 'a.txt').read_text(encoding='utf-8') == 'untouched'


def test_main_strips_lowercases_and_trims_slash_before_validation(repo, capsys):
    root, tracked = repo
    tracked('a.txt')
    _write(root, 'a.txt', 'on %s' % SD.CURRENT)

    assert SD.main(['set_domain.py', '  NEW.Example/  ']) == 0
    assert '%s -> new.example in 1 files' % SD.CURRENT in capsys.readouterr().out
    assert (root / 'a.txt').read_text(encoding='utf-8') == 'on new.example'


def test_main_same_host_is_already_on_and_rewrites_nothing(repo, capsys):
    root, tracked = repo
    tracked('a.txt')
    _write(root, 'a.txt', 'on %s' % SD.CURRENT)

    assert SD.main(['set_domain.py', SD.CURRENT]) == 0
    assert 'already on %s' % SD.CURRENT in capsys.readouterr().out
    assert (root / 'a.txt').read_text(encoding='utf-8') == 'on %s' % SD.CURRENT


def test_main_new_host_lists_held_skip_files_and_follow_up(monkeypatch, repo, capsys):
    root, tracked = repo
    tracked('a.txt')
    monkeypatch.setattr(SD, 'SKIP', {'CHANGELOG.md'})
    _write(root, 'a.txt', 'on %s' % SD.CURRENT)
    _write(root, 'CHANGELOG.md', '%s\n' % SD.CURRENT)

    assert SD.main(['set_domain.py', 'new.example']) == 0
    out = capsys.readouterr().out
    assert '%s -> new.example in 1 files' % SD.CURRENT in out
    assert 'STILL NAMING %s' % SD.CURRENT in out
    assert 'CHANGELOG.md' in out and 'lines 1' in out
    assert "CURRENT in this file is still %r" % SD.CURRENT in out
    assert 'notes/domain-change.md' in out
