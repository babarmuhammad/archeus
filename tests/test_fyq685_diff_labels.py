"""The diff header carries one line per label, whatever the file name holds."""

from claude_sessions import checkpoints


def test_diff_header_label_with_a_line_break_stays_on_one_line(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    texts = {1: 'one\n', 2: 'two\n'}
    monkeypatch.setattr(checkpoints, 'read_version',
                        lambda sid, path, v, cfgdir=None, limit=None: texts[v])
    diff = checkpoints.diff_versions('s', 'dir/evil\nname.txt', 1, 2)
    lines = diff.splitlines()
    assert lines[0].startswith('--- ') and lines[1].startswith('+++ ')
    assert lines[2].startswith('@@'), lines[:3]
