import errno
import os

from claude_sessions import diskgc


def _fail_stat(monkeypatch, path, err):
    real_islink, real_stat = os.path.islink, os.stat

    def stat(p, *a, **k):
        if str(p) == str(path):
            raise err
        return real_stat(p, *a, **k)
    monkeypatch.setattr(diskgc.os.path, 'islink', lambda p: str(p) == str(path) or real_islink(p))
    monkeypatch.setattr(diskgc.os, 'stat', stat)


def test_a_link_whose_stat_fails_for_another_reason_is_kept(tmp_path, monkeypatch):
    link = tmp_path / 'link'
    link.write_bytes(b'x')
    _fail_stat(monkeypatch, link, OSError(errno.EIO, 'I/O error'))
    assert diskgc._dangling(str(link)) is False


def test_a_link_to_nothing_is_removable(tmp_path, monkeypatch):
    link = tmp_path / 'link'
    link.write_bytes(b'x')
    _fail_stat(monkeypatch, link, FileNotFoundError(errno.ENOENT, 'gone'))
    assert diskgc._dangling(str(link)) is True


def test_a_link_whose_target_is_access_denied_is_kept(tmp_path, monkeypatch):
    link = tmp_path / 'link'
    link.write_bytes(b'x')
    _fail_stat(monkeypatch, link, PermissionError(errno.EACCES, 'denied'))
    assert diskgc._dangling(str(link)) is False
