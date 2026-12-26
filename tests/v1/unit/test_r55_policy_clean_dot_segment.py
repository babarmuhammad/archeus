r"""T-3178: `_clean` in archeus/core/policy/rules.py (:123-134) strips only a LEADING
'./' (`while p.startswith('./')`), so a mid-path './' segment survives:
_clean('src/./secret.txt') came back 'src/./secret.txt' verbatim. `_values` (:224-237,
the `[_clean(p) for p in action.paths]` line) feeds those `_clean`ed paths to the
DENY/ASK matcher `matches`, so one file spelled `src/./secret.txt` escaped a DENY
`path_glob: src/secret.txt` that the identical file spelled `src/secret.txt` hit —
breaking `_clean`'s own contract: "the one spelling of a path that containment and
globbing both read".

Fix under test: after the leading-'./' loop, `_clean` also runs
p = re.sub(r'/\.(?=/|$)', '', p)  — removing only a '.' segment sitting after a
separator, while '..' segments and a bare '.' survive (cases 5 and 6 pin that).

Call shape note: `matches` in this snapshot is `matches(r, action)` (rules.py:239);
it takes no `workdir` parameter, so the DENY cases below pass two positional
arguments.
"""

from archeus.core.domain.actions import Action
from archeus.core.policy import rules

DENY_SECRET = {'decision': 'DENY', 'match': {'path_glob': 'src/secret.txt'}}


def test_clean_collapses_a_mid_dot_segment():
    assert rules._clean('src/./secret.txt') == rules._clean('src/secret.txt')


def test_clean_strips_a_trailing_dot_segment():
    assert rules._clean('src/dir/.') == 'src/dir'


def test_deny_matches_the_redundant_dot_spelling():
    a = Action(action_class='write_repo', target='x', argv=(), paths=('src/./secret.txt',))
    assert rules.matches(DENY_SECRET, a) is True


def test_deny_still_matches_the_plain_spelling():
    a = Action(action_class='write_repo', target='x', argv=(), paths=('src/secret.txt',))
    assert rules.matches(DENY_SECRET, a) is True


def test_dotdot_stays_visible():
    # the fix must NOT remove '..' — containment reads it (_relative/inside)
    assert '..' in rules._clean('src/../../etc/passwd').split('/')
    assert rules._clean('..') == '..'


def test_bare_dot_is_preserved():
    # an action's whole-workspace marker is ('.',); the fix must not empty it
    assert rules._clean('.') == '.'
