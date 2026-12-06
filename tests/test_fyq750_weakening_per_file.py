"""weakening(): a removed test is judged against the file it was removed from.

Finding fyq750 #351-4. The set of names that came back was built over the whole diff, so a
test deleted from one file was excused by a same-named test added to another file. That is
the designed rule ("named nowhere in what was added", pinned by
test_verification_weakening: a test moved to another file is not a removal), so the
per-file reading waits for the owner (Q-fyq808).
"""
import pytest

from archeus.core.verification import evidence


def _raw(*lines):
    return '\n'.join(lines) + '\n'


def _diff(path, *hunks):
    head = ['diff --git a/%s b/%s' % (path, path), 'index 1111111..2222222 100644',
            '--- a/%s' % path, '+++ b/%s' % path]
    body = []
    for removed, added in hunks:
        body.append('@@ -1,%d +1,%d @@' % (len(removed), len(added)))
        body += ['-' + r for r in removed] + ['+' + a for a in added]
    return _raw(*head, *body)


def _removed(found, path, name):
    return any(f.startswith('test removed: %s::%s' % (path, name)) for f in found)


@pytest.mark.xfail(strict=True, reason='owner Q-fyq808: per-file names would report a moved test')
def test_a_name_added_in_another_file_does_not_excuse_a_removal():
    diff = (_diff('tests/test_a.py', (['def test_rounding():'], []))
            + _diff('tests/test_b.py', ([], ['def test_rounding():'])))
    assert _removed(evidence.weakening(diff), 'tests/test_a.py', 'test_rounding')


def test_a_test_removed_in_a_file_that_adds_nothing_is_reported():
    assert _removed(evidence.weakening(_diff('tests/test_a.py', (['def test_rounding():'], []))),
                    'tests/test_a.py', 'test_rounding')


def test_a_name_added_in_the_same_file_still_excuses_the_removal():
    diff = _diff('tests/test_a.py', (['def test_rounding():'], []), ([], ['def test_rounding():']))
    assert not any(f.startswith('test removed:') for f in evidence.weakening(diff))
