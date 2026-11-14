"""Gap probes for archeus/core/world/inspection.py dependency manifests and offered
commands (_requirement, _pyproject, _dependencies, _commands). Tmp_path manifests
only; no git, no network, no subprocess. Each test names the source branch it catches."""

import pytest

from archeus.core.world import inspection


def _write(root, name, text):
    with open(root / name, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


@pytest.mark.xfail(strict=True, reason='inspection.py:162 extras close the dependency list early')
def test_pyproject_extras_keep_every_dependency(tmp_path):
    _write(tmp_path, 'pyproject.toml',
           '[project]\ndependencies = ["requests[security]>=2.0", "click>=8"]\n')
    assert inspection._dependencies(str(tmp_path), []) == [
        {'name': 'requests', 'spec': '>=2.0', 'manifest': 'pyproject.toml'},
        {'name': 'click', 'spec': '>=8', 'manifest': 'pyproject.toml'}]


@pytest.mark.xfail(strict=True,
                   reason='inspection.py:209 substring test on a non-object scripts value')
def test_commands_ignore_non_object_scripts(tmp_path):
    _write(tmp_path, 'package.json', '{"scripts": "npm test"}')
    assert inspection._commands(str(tmp_path), []) == ([], [])


def test_requirement_skips_comments_and_flags():
    manifest = 'requirements.txt'
    assert inspection._requirement('# just a comment', manifest) is None
    assert inspection._requirement('   ', manifest) is None
    assert inspection._requirement('-r other.txt', manifest) is None
    assert inspection._requirement('-e .', manifest) is None
    assert inspection._requirement('click  # cli', manifest) == {
        'name': 'click', 'spec': '', 'manifest': manifest}


def test_requirement_name_and_spec():
    assert inspection._requirement('Foo_Bar.baz[x]>=1; python_version<"3"', 'requirements.txt') == {
        'name': 'foo-bar-baz', 'spec': '>=1', 'manifest': 'requirements.txt'}


def test_pyproject_quoted_marker_is_one_item():
    assert inspection._pyproject(
        '[project]\ndependencies = ["pkg; python_version<\'3.11\'"]\n') == [
        {'name': 'pkg', 'spec': '', 'manifest': 'pyproject.toml'}]


def test_pyproject_project_section_only():
    assert inspection._pyproject('[tool.x]\ndependencies = ["click>=8"]\n') == []
    assert inspection._pyproject('[project]\nname = "x"\n') == []
    assert inspection._pyproject(
        '[project]\ndependencies = [\n  # "old>=1",\n  "click>=8",\n]\n') == [
        {'name': 'click', 'spec': '>=8', 'manifest': 'pyproject.toml'}]


def test_requirements_files_by_name(tmp_path):
    _write(tmp_path, 'requirements.txt', '-r base.txt\nflask\n')
    _write(tmp_path, 'requirements-dev.txt', 'pytest>=7\n')
    _write(tmp_path, 'requirements.txt.bak', 'ghost==1\n')
    assert inspection._dependencies(str(tmp_path), []) == [
        {'name': 'pytest', 'spec': '>=7', 'manifest': 'requirements-dev.txt'},
        {'name': 'flask', 'spec': '', 'manifest': 'requirements.txt'}]


def test_package_json_both_dependency_keys(tmp_path):
    _write(tmp_path, 'package.json',
           '{"dependencies": {"zod": "^3", "axios": "1.0.0"},'
           ' "devDependencies": {"Vite_X": 2}}')
    assert inspection._dependencies(str(tmp_path), []) == [
        {'name': 'axios', 'spec': '1.0.0', 'manifest': 'package.json'},
        {'name': 'zod', 'spec': '^3', 'manifest': 'package.json'},
        {'name': 'vite-x', 'spec': '2', 'manifest': 'package.json'}]


def test_cargo_dependencies_table_only(tmp_path):
    _write(tmp_path, 'Cargo.toml',
           '[package]\nname = "x"\n\n[dependencies]\nserde = "1.0"\n'
           'tokio = { version = "1", features = ["full"] }\n\n'
           '[dev-dependencies]\ncriterion = "0.5"\n')
    assert inspection._dependencies(str(tmp_path), []) == [
        {'name': 'serde', 'spec': '1.0', 'manifest': 'Cargo.toml'},
        {'name': 'tokio', 'spec': '1', 'manifest': 'Cargo.toml'}]


def test_go_mod_and_pytest_offer_rules(tmp_path):
    _write(tmp_path, 'go.mod',
           'module example.com/app\n\ngo 1.21\n\nrequire github.com/pkg/errors v0.9.1\n\n'
           'require (\n\tgolang.org/x/sync v0.3.0\n\tgithub.com/Foo/Bar.baz v1.2.3\n)\n')
    deps = inspection._dependencies(str(tmp_path), [])
    assert deps == [
        {'name': 'github.com/pkg/errors', 'spec': 'v0.9.1', 'manifest': 'go.mod'},
        {'name': 'golang.org/x/sync', 'spec': 'v0.3.0', 'manifest': 'go.mod'},
        {'name': 'github.com/foo/bar.baz', 'spec': 'v1.2.3', 'manifest': 'go.mod'}]
    assert inspection._commands(str(tmp_path), deps) == (
        ['go test ./...'], ['go build ./...'])
    assert inspection._commands(str(tmp_path), [{'name': 'pytest', 'spec': '',
                                                 'manifest': 'requirements.txt'}]) == (
        ['python -m pytest', 'go test ./...'], ['go build ./...'])
    (tmp_path / 'tests').mkdir()
    assert inspection._commands(str(tmp_path), []) == (['go test ./...'], ['go build ./...'])
    _write(tmp_path, 'pyproject.toml', '[project]\nname = "x"\n')
    assert inspection._commands(str(tmp_path), []) == (
        ['python -m pytest', 'go test ./...'], ['python -m build', 'go build ./...'])
