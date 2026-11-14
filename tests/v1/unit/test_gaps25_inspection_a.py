"""T-1752: ten gap probes for archeus/core/world/inspection.py, every seam faked, tmp_path only.

Probes, highest risk first (file:line are in archeus/core/world/inspection.py):
 1. test_a_drive_letter_in_a_ref_never_reads_outside_the_gitdir        :76-85  strict xfail on Windows (drive-relative join escapes the gitdir)
 2. test_a_utf8_bom_requirements_file_keeps_its_first_dependency         :181, :132, :144-152  strict xfail (BOM drops the first line silently)
 3. test_a_dependency_moved_in_one_manifest_is_named_next_to_a_twin     :292-297  strict xfail (same name in two manifests hides the change)
 4. test_a_url_requirement_is_not_a_dependency_named_after_its_scheme   :132, :145-152  strict xfail ("https" and "git" become dependencies)
 5. test_a_project_header_with_a_comment_still_holds_the_dependencies   :159  strict xfail (TOML allows a comment after a table header)
 6. test_a_cargo_dependency_written_as_its_own_table_is_a_dependency    :189-195  strict xfail (the [dependencies.NAME] form is dropped)
 7. test_a_bom_package_json_is_a_note_and_the_other_manifests_count     :184-185, :200-201  pass (non-crash, note, survivors)
 8. test_a_binary_manifest_is_read_with_replacement_and_keeps_its_text  :56, :180-182  pass (binary read whole, no crash)
 9. test_inspect_counts_only_this_repositorys_files_and_edges          :247-263, :268, :278  pass (nested files, edges, upper-case extension, truncation)
10. test_crlf_manifests_parse_like_lf_ones                             :145, :159-168, :181  pass (Windows line endings)

Strict xfails carry the defect and file:line. The Windows-only one uses an os.name
condition, so it runs and must pass on Linux and macOS, where the join cannot escape.
"""

import os

import pytest

from archeus.core.world import inspection
from claude_sessions import connections, repos


@pytest.fixture
def no_git(monkeypatch):
    calls = []

    def fake(args, *a, **k):
        calls.append(args)
        return None

    monkeypatch.setattr(repos, '_git', fake)
    return calls


def _bytes(root, name, data):
    with open(root / name, 'wb') as f:
        f.write(data)


def _deps(root):
    return inspection._dependencies(str(root), [])


@pytest.mark.xfail(strict=True, condition=os.name == 'nt',
                   reason='inspection.py:85 os.path.join(gd, *ref.split("/")) with a ref segment '
                          'like "Z:x" is drive-relative on Windows and escapes the gitdir; '
                          ':76-77 guards "\\\\" and ".." but not a drive letter')
def test_a_drive_letter_in_a_ref_never_reads_outside_the_gitdir(tmp_path, monkeypatch, no_git):
    gd = tmp_path / 'repo' / '.git'
    gd.mkdir(parents=True)
    (gd / 'HEAD').write_bytes(b'ref: refs/heads/%s:x\n' % (
        b'Y' if os.path.splitdrive(str(tmp_path))[0][:1].upper() == 'Z' else b'Z'))
    prefix = os.path.normcase(str(gd)) + os.sep
    real_read = inspection._read
    reads = []

    def fake_read(path):
        reads.append(path)
        if not os.path.normcase(path).startswith(prefix):
            raise FileNotFoundError(path)
        return real_read(path)

    monkeypatch.setattr(inspection, '_read', fake_read)
    monkeypatch.setattr(inspection.repos, '_gitdir', lambda p: str(gd))
    with pytest.raises(inspection.Unreadable):
        inspection.head_revision(str(tmp_path / 'repo'))
    assert [p for p in reads if not os.path.normcase(p).startswith(prefix)] == []


@pytest.mark.xfail(strict=True,
                   reason='inspection.py:181-182 _read keeps a UTF-8 BOM as U+FEFF, which is not '
                          'whitespace to _REQ_NAME (:132), so the first requirement line is dropped '
                          'with no note; pip reads BOM-prefixed requirement files '
                          '(pip/_internal/req/req_file.py BOMS table)')
def test_a_utf8_bom_requirements_file_keeps_its_first_dependency(tmp_path):
    _bytes(tmp_path, 'requirements.txt', b'\xef\xbb\xbfflask==2.0\nrequests>=2\n')
    assert _deps(tmp_path) == [
        {'name': 'flask', 'spec': '==2.0', 'manifest': 'requirements.txt'},
        {'name': 'requests', 'spec': '>=2', 'manifest': 'requirements.txt'}]


@pytest.mark.xfail(strict=True,
                   reason='inspection.py:292-297 dep() builds a name-keyed dict, so two manifests '
                          'with the same name collapse to the last one in sorted order; a change '
                          'to the earlier manifest (pyproject.toml) is not reported')
def test_a_dependency_moved_in_one_manifest_is_named_next_to_a_twin():
    before = {'files': [], 'dependencies': [
        {'name': 'flask', 'spec': '==2', 'manifest': 'pyproject.toml'},
        {'name': 'flask', 'spec': '==1', 'manifest': 'requirements.txt'}]}
    after = {'files': [], 'dependencies': [
        {'name': 'flask', 'spec': '==3', 'manifest': 'pyproject.toml'},
        {'name': 'flask', 'spec': '==1', 'manifest': 'requirements.txt'}]}
    assert inspection.diff(before, after)['dependencies_changed'] == ['flask']


@pytest.mark.xfail(strict=True,
                   reason='inspection.py:132 and :145-152: _REQ_NAME takes the URL scheme as a '
                          'package name, so "https://..." becomes a dependency named "https" and '
                          '"git+https://..." one named "git"')
def test_a_url_requirement_is_not_a_dependency_named_after_its_scheme(tmp_path):
    _bytes(tmp_path, 'requirements.txt',
           b'https://example.com/pkg-1.0.tar.gz\ngit+https://example.com/y.git#egg=y\nclick>=8\n')
    assert [d['name'] for d in _deps(tmp_path)] == ['click']


@pytest.mark.xfail(strict=True,
                   reason='inspection.py:159 anchors "[project]" with \\s*$, so a comment after '
                          'the table header ("[project]  # core") hides every dependency; TOML '
                          'allows a comment after a table header')
def test_a_project_header_with_a_comment_still_holds_the_dependencies(tmp_path):
    _bytes(tmp_path, 'pyproject.toml',
           b'[project]  # core\nname = "x"\ndependencies = ["flask==2"]\n')
    assert _deps(tmp_path) == [{'name': 'flask', 'spec': '==2', 'manifest': 'pyproject.toml'}]


@pytest.mark.xfail(strict=True,
                   reason='inspection.py:190-195 reads only inline "name = value" lines under '
                          '[dependencies]; the [dependencies.NAME] table form is valid Cargo and '
                          'is dropped with no note')
def test_a_cargo_dependency_written_as_its_own_table_is_a_dependency(tmp_path):
    _bytes(tmp_path, 'Cargo.toml', b'[package]\nname = "x"\n\n[dependencies.serde]\nversion = "1.0"\n')
    assert _deps(tmp_path) == [{'name': 'serde', 'spec': '1.0', 'manifest': 'Cargo.toml'}]


def test_a_bom_package_json_is_a_note_and_the_other_manifests_count(tmp_path):
    _bytes(tmp_path, 'package.json', b'\xef\xbb\xbf{"dependencies": {"react": "18.3.1"}}')
    _bytes(tmp_path, 'requirements.txt', b'click>=8\n')
    notes = []
    deps = inspection._dependencies(str(tmp_path), notes)
    assert deps == [{'name': 'click', 'spec': '>=8', 'manifest': 'requirements.txt'}]
    assert any(n.startswith('package.json could not be read') for n in notes)


def test_a_binary_manifest_is_read_with_replacement_and_keeps_its_text(tmp_path):
    _bytes(tmp_path, 'requirements.txt', b'\x00\xff\xfe\x89PNG\r\nclick>=8\n\x00\x01\n')
    notes = []
    deps = inspection._dependencies(str(tmp_path), notes)
    assert deps == [{'name': 'click', 'spec': '>=8', 'manifest': 'requirements.txt'}]
    assert notes == []


@pytest.mark.parametrize('truncated', [False, True])
def test_inspect_counts_only_this_repositorys_files_and_edges(tmp_path, monkeypatch, no_git, truncated):
    root = tmp_path / 'repo'
    root.mkdir()
    sub = root / 'sub'
    sub.mkdir()
    monkeypatch.setattr(inspection.repos, 'find_git_repos', lambda r: [str(root), str(sub)])
    nodes = [
        {'id': 'file:a.py', 'type': 'file'},
        {'id': 'file:lib/Mod.PY', 'type': 'file'},
        {'id': 'file:sub/x.py', 'type': 'file'},
        {'id': 'dir:lib', 'type': 'dir'},
    ]
    edges = [
        {'source': 'file:a.py', 'target': 'file:lib/Mod.PY'},
        {'source': 'file:a.py', 'target': 'file:sub/x.py'},
        {'source': 'file:sub/x.py', 'target': 'file:a.py'},
        {'source': 'dir:lib', 'target': 'file:a.py'},
    ]
    graph = {'nodes': nodes, 'dep_edges': edges, 'meta': {'truncated': truncated}}
    monkeypatch.setattr(inspection.connections, 'build_hierarchy', lambda *a, **k: graph)
    obs, payload = inspection.inspect(str(root))
    assert payload['files'] == ['a.py', 'lib/Mod.PY']
    assert payload['edges'] == [['a.py', 'lib/Mod.PY']]
    assert payload['nested'] == ['sub']
    assert payload['truncated'] is truncated
    assert obs['languages'] == [[connections._EXT_LANG['.py'], 2]]
    assert obs['complete'] is (not truncated)


def test_crlf_manifests_parse_like_lf_ones(tmp_path):
    lf = tmp_path / 'lf'
    crlf = tmp_path / 'crlf'
    for d, nl in ((lf, b'\n'), (crlf, b'\r\n')):
        d.mkdir()
        _bytes(d, 'requirements.txt', nl.join([b'requests[security]>=2.0 ; python_version>"3"',
                                               b'click>=8', b'']))
        _bytes(d, 'pyproject.toml', nl.join([b'[project]', b'dependencies = [', b'  "flask==2",',
                                             b'  "rich>=13",', b']', b'']))
    assert _deps(crlf) == _deps(lf)
    assert [d['name'] for d in _deps(crlf)] == ['flask', 'rich', 'requests', 'click']
