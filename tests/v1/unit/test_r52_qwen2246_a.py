"""R52 probes for the Qwen review T-2246 (claude_sessions round 52, second half).

One probe per finding that is real on this branch. A strict xfail marks a
behaviour the branch still gets wrong; the fix commit removes the marker.
Temp files only, no socket, no real account home, no real process.
"""

import errno
import os

import pytest

from claude_sessions import diffview, memory, skillscan, skills, transcript, versions
from claude_sessions import gui_api


def _spy_exclusive_opens(monkeypatch, target):
    """Record the optional mode argument of every O_EXCL os.open of *target*."""
    seen = []
    real_open = os.open

    def spy(path, flags, *args, **kwargs):
        if (flags & os.O_EXCL) and os.path.abspath(path) == os.path.abspath(target):
            seen.append(args)
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(memory.os, 'open', spy)
    return seen


@pytest.mark.xfail(strict=True, reason="the no-hardlink lock claim is opened without a 0600 mode")
def test_scan_lock_fallback_claim_is_created_owner_only(monkeypatch, tmp_path):
    p = tmp_path / 'scan.lock'

    def no_hardlinks(src, dst):
        raise OSError(errno.EPERM, 'no hardlinks on this filesystem')

    monkeypatch.setattr(memory.os, 'link', no_hardlinks)
    seen = _spy_exclusive_opens(monkeypatch, str(p))
    memory._write_lock_file(str(p), {'pid': 1, 'progress': ''}, exclusive=True)
    assert seen == [(0o600,)]


@pytest.mark.xfail(strict=True, reason="a bare-str lock payload reaches the launch pointer unchecked")
def test_inject_launch_rejects_a_non_string_account_label(tmp_path):
    body = {'account': ['a', "'" + 'b'], 'path': '', 'enc': 'x', 'sid': 's'}
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_inject_launch({}, body)


@pytest.mark.xfail(strict=True, reason="a hidden character reported once per reading of a UTF-16 file")
def test_utf16_hidden_character_is_reported_once(tmp_path):
    # UTF-16LE U+200B (0B 20) is also E2 80 8B read as UTF-8, so both readings hold it
    raw = b'\xff\xfe' + b'\x0b\x20' + b'\xe2\x80\x8b'
    (tmp_path / 'SKILL.md').write_bytes(raw)
    findings, _stats = skillscan.scan_bundle(str(tmp_path), [('SKILL.md', 'SKILL.md', 'file')])
    hidden = [f for f in findings if f[2] == 'hidden characters']
    assert len(hidden) == 1


@pytest.mark.xfail(strict=True, reason="a BOM on packed-refs leaks into the first ref's sha")
def test_packed_refs_with_a_bom_return_a_clean_sha(tmp_path):
    sha = '0123456789abcdef0123456789abcdef01234567'
    root = tmp_path / 'clone'
    (root / '.git').mkdir(parents=True)
    (root / '.git' / 'HEAD').write_text('ref: refs/heads/main\n', encoding='utf-8')
    (root / '.git' / 'packed-refs').write_bytes(
        b'\xef\xbb\xbf' + (sha + ' refs/heads/main\n').encode('utf-8'))
    assert versions._clone_head(str(root)) == sha[:12]


@pytest.mark.xfail(strict=True, reason="a failed restore leaves its .name-* dir that no later install reaps")
def test_failed_restore_leaves_no_staging_dir_behind(monkeypatch, tmp_path):
    src = tmp_path / 'src' / 'demo-skill'
    src.mkdir(parents=True)
    (src / 'SKILL.md').write_text('# demo\n', encoding='utf-8')
    root = tmp_path / 'skills'
    assert skills.install_skill(str(src), str(root))

    real_replace = os.replace
    calls = {'n': 0}

    def fail_install_and_restore(a, b):
        calls['n'] += 1
        if calls['n'] in (2, 3):          # the new copy into place, then the restore
            raise OSError('held open')
        return real_replace(a, b)

    monkeypatch.setattr(skills.os, 'replace', fail_install_and_restore)
    assert skills.install_skill(str(src), str(root)) == ''
    monkeypatch.setattr(skills.os, 'replace', real_replace)
    assert skills.install_skill(str(src), str(root))
    leftovers = [e for e in os.listdir(root) if e.startswith('.demo-skill-')]
    assert leftovers == []


@pytest.mark.xfail(strict=True, reason="the session id line of the metadata panel is not cleaned")
def test_metadata_session_id_is_cleaned(tmp_path):
    stats = {'models': [], 'usage_by_model': {}}
    lines = transcript.metadata_lines(stats, 'name', 'abc' + '\x1b' + '[31mZ', plain=True)
    assert not any('\x1b' in line for line in lines)


@pytest.mark.xfail(strict=True, reason="a browse read of a corrupt index.json quarantines the file")
def test_reading_a_corrupt_diff_index_does_not_move_it(tmp_path):
    (tmp_path / diffview._INDEX).write_text('{not json', encoding='utf-8')
    assert diffview._read_index(str(tmp_path)) == []
    assert (tmp_path / diffview._INDEX).exists()
