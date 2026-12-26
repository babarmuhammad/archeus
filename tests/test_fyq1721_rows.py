"""fyq1721: check configuration in pyproject.toml asks a person however its key is quoted
(Q429, Codex delta71)."""
import pytest

from archeus.core.verification import evidence


def _asks(before, after):
    return bool(evidence.judging_files([('M', 'pyproject.toml')], lambda s, p: (before, after)))


@pytest.mark.parametrize('header', [
    '[tool.pytest.ini_options]', '["tool".pytest.ini_options]', "['tool'.'pytest'.ini_options]",
    '[ "tool" . "pytest" . "ini_options" ]', '["to\\u006fl".pytest.ini_options]',
    '["tool".pytest.ini_options'])
def test_a_changed_check_option_asks_under_any_header(header):
    body = '[project]\nname = "x"\n%s\naddopts = "%s"\n'
    assert _asks(body % (header, '-q'), body % (header, '-q -k nothing'))


def test_a_quoted_key_at_the_root_asks():
    line = '"tool".pytest.ini_options.addopts = "%s"\n'
    assert _asks(line % '-q', line % '-k nothing')


@pytest.mark.parametrize('header', ['["project"]', '[project."optional-dependencies"]',
                                    '["tool".poetry.dependencies]'])
def test_a_changed_dependency_still_does_not_ask(header):
    body = '%s\nrequests = "%s"\n[tool.ruff]\nline-length = 100\n'
    assert not _asks(body % (header, '1'), body % (header, '2'))
