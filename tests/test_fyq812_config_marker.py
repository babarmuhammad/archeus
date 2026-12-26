"""fyq812 (Qwen T-2524 F4, F5): the workdir marker is fsynced when written, and the
temp file of a dangling-link replace has a name the stale-temp reaper matches."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config as c


def test_the_workdir_marker_is_fsynced_before_it_is_trusted(tmp_path, monkeypatch):
    synced = []
    real_fsync = os.fsync
    monkeypatch.setattr(c.os, 'fsync', lambda fd: (synced.append(fd), real_fsync(fd))[1])
    c._ensure_dir(str(tmp_path / 'proj' / '.archeus' / 'sub'))
    assert synced, 'the .gitignore marker was written without fsync'


def test_the_dangling_marker_temp_name_is_one_the_reaper_matches(tmp_path, monkeypatch):
    proj = tmp_path / 'proj' / '.archeus'
    proj.mkdir(parents=True)
    ign = str(proj / '.gitignore')
    open(ign, 'w').close()
    real_exists, real_islink = os.path.exists, os.path.islink
    monkeypatch.setattr(c.os.path, 'islink', lambda p: True if p == ign else real_islink(p))
    monkeypatch.setattr(c.os.path, 'exists', lambda p: False if p == ign else real_exists(p))
    names = []
    real_open = open

    def spy(file, mode='r', *a, **kw):
        if mode == 'x' and str(file).startswith(ign + '.'):
            names.append(os.path.basename(str(file)))
        return real_open(file, mode, *a, **kw)

    def held(*a):
        raise OSError('held')

    monkeypatch.setattr(c, 'open', spy, raising=False)
    monkeypatch.setattr(c.os, 'replace', held)
    c._ensure_dir(str(proj / 'sub'))
    assert names, 'the marker temp was not created'
    assert re.fullmatch(r'\.gitignore\.\d+\.\d+\.[0-9a-f]{8}\.tmp', names[0]), names[0]
