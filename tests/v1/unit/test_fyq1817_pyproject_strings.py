"""A changed check setting in pyproject.toml asks a person (Q429), whatever a string in the
file looks like."""
import pytest

from archeus.core.verification import evidence


def _asks(before, after):
    return evidence.judging_files([('M', 'pyproject.toml')], lambda *a: (before, after)) != []


HIDING = [
    'a = """\n[x]\n"""\ntool.pytest.ini_options.addopts = "%s"\n',
    "a = '''\n[x]\n'''\ntool.pytest.ini_options.addopts = \"%s\"\n",
    'a = "\u2028[x]#"\ntool.pytest.ini_options.addopts = "%s"\n',
    '# \u2028[x]\ntool.pytest.ini_options.addopts = "%s"\n',
    '# """\na = """\n[x]\n"""\ntool.pytest.ini_options.addopts = "%s"\n',
    'a = "\'\'\'"\nb = """\n[x]\n"""\ntool.pytest.ini_options.addopts = "%s"\n',
    '[tool.pytest.ini_options]\nmarkers = """\n[x]\n"""\naddopts = "%s"\n',
    '[tool.pytest.ini_options]\nmarkers = """\\"""\n[x]\n"""\naddopts = "%s"\n',
    '[tool.pytest.ini_options]\nmarkers = """\n[x]\n"""""\naddopts = "%s"\n',
    '[tool.black]\nexclude = """\n[x]\n%s\n"""\n',
    '[project]\nname = "a"\r\n[tool.pytest.ini_options]\r\naddopts = "%s"\r\n',
]


@pytest.mark.parametrize('text', HIDING)
def test_a_string_or_a_comment_ends_no_table(text):
    assert _asks(text % '-x', text % '-x --deselect tests')
    assert not _asks(text % '-x', text % '-x')


@pytest.mark.parametrize('text', [
    '[project]\ndescription = """\n[tool.pytest]\n%s\n"""\n',
    '[project]\nversion = "%s"\n[tool.black]\nexclude = """\n[x]\n"""\n',
])
def test_a_change_outside_tool_does_not_ask(text):
    assert not _asks(text % '1', text % '2')


def test_a_written_backslash_n_is_not_a_line_break():
    text = "[tool.pytest.ini_options]\naddopts = '''--ignore=a%s--ignore=b'''\n"
    assert _asks(text % '\\n', text % '\n')
