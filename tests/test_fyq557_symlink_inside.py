"""fyq557: a file symlink whose target is inside the project stays in the hierarchy."""
import os

from claude_sessions import connections


def test_file_symlink_to_a_file_inside_the_project_is_indexed(tmp_path, monkeypatch):
    # file symlinks need a privilege this test account lacks: the link is a plain file
    # whose realpath is faked to a sibling inside the project
    proj = tmp_path / 'proj'
    proj.mkdir()
    (proj / 'impl.py').write_text('X = 1\n', encoding='utf-8')
    (proj / 'link.py').write_text('', encoding='utf-8')
    link = os.path.normcase(os.path.join(os.path.abspath(str(proj)), 'link.py'))
    target = str(proj / 'impl.py')
    real_realpath = os.path.realpath
    monkeypatch.setattr(os.path, 'realpath', lambda p: target if os.path.normcase(
        os.path.abspath(p)) == link else real_realpath(p))
    files, _ = connections._walk_source_files(str(proj), 1000)
    names = [os.path.basename(f) for f in files]
    assert 'impl.py' in names
    assert 'link.py' in names
