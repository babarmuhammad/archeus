"""fyq587 T-3132: read_extra_paths must not drop undecodable bytes, because the
remaining text can name a directory that was never written."""

from claude_sessions import sessions


def test_undecodable_bytes_cannot_make_a_path_that_exists(tmp_path):
    good = tmp_path / 'good'
    good.mkdir()
    (tmp_path / 'caf').mkdir()
    (tmp_path / 'caf' / 'tools').mkdir()
    folder = tmp_path / 'proj'
    folder.mkdir()
    base = str(tmp_path).encode('utf-8')
    (folder / 'extra-paths.txt').write_bytes(str(good).encode('utf-8') + b'\n'
                                             + base + b'/caf\xe9/tools\n')
    assert sessions.read_extra_paths(str(folder)) == [str(good)]
