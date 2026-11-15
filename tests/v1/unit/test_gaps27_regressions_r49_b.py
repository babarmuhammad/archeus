"""Card T-2128 (P20 regression review, round 47): source hunks changed by tonight's fix
merges (since 2026-11-15), probed in memory with no subprocess, network or real home.

Strict xfails name three regressions, each a valid input that worked before the merge:
- claude_sessions/render.py:50-52 (6bdc0fff) clean() drops every non-ASCII Cf character,
  which includes the tag characters (U+E0020-U+E007F) of a subdivision emoji flag.
- claude_sessions/hooks.py:779-781 (f2586390) _PYEXE strips an unquoted interpreter only
  when its path has no space, so `C:\\Program Files\\...\\python.exe x.py` keys differently
  from `python x.py` and the same hook is not recognised as installed.
- claude_sessions/render.py:66-70 (4b17a81f) sgr_safe() keeps only SGR written with digits
  and semicolons; a colon-form SGR (`ESC[38:5:196m`, ECMA-48 subparameters) that passed
  before is now stripped, so the colour is lost.

Passing pins cover hunks that checked out: the iterative find_cycle, the regex `**/` rule,
the bare-string boundary fix, the fail-closed `start` stage, the repeated-header reader,
the atomic store put, the BOM-tolerant stdin reader, the rm guard, and the push parser.

Owner questions, not tested here:
- claude_sessions/hooks.py _move_across (f2586390): `type(index) is not int` refuses a
  string index that `int()` used to accept. The GUI posts a JSON int, so the GUI is unaffected;
  an external API client that sends "1" now gets "not found".
- claude_sessions/statusline.py:643 still decodes strict UTF-8 where hookrules.read_stdin_json
  uses utf-8-sig, so a BOM-prefixed payload silently becomes {}. Not a regression (it predates
  the commit); a sibling left unfixed.
- archeus/core/policy/rules.py inside/glob: the fold=False change applies only to non-path
  boundary keys; path containment is still case-sensitive, as before.
"""

import io
import os
from email.message import Message
from types import SimpleNamespace

import pytest

from archeus.api import auth
from archeus.core.execution import canonical
from archeus.core.planning import validate
from archeus.core.policy import rules as R
from archeus.infra.artifacts import store
from claude_sessions import hookrules, hooks, render

FLAG_ENGLAND = ''.join(chr(c) for c in (0x1F3F4, 0xE0067, 0xE0062, 0xE0065, 0xE006E, 0xE0067, 0xE007F))
FAMILY = '\U0001F468\u200d\U0001F469'


def _entry(cmd):
    return {'matcher': '', 'hooks': [{'type': 'command', 'command': cmd}]}


def _rm_guard_pattern():
    for tpl in hooks.TEMPLATES.values():
        for h in tpl['entry']['hooks']:
            if 'rm -rf blocked' in h['command']:
                return next(p for p in h['command'].split('"') if '(?=' in p)
    raise AssertionError('rm guard template not found')


# ---- regressions (strict xfail) -------------------------------------------------

@pytest.mark.xfail(strict=True, reason=(
    'claude_sessions/render.py:50-52 (6bdc0fff) — regression: clean() strips the tag '
    'characters of a subdivision emoji flag'))
def test_clean_keeps_subdivision_flag_tags():
    assert render.clean('England ' + FLAG_ENGLAND) == 'England ' + FLAG_ENGLAND


@pytest.mark.xfail(strict=True, reason=(
    'claude_sessions/hooks.py:779-781 (f2586390) — regression: an unquoted interpreter '
    'path containing a space is not stripped, so the same hook keys differently'))
def test_cmd_keys_strip_unquoted_interpreter_with_space():
    spaced = _entry('C:\\Program Files\\Python312\\python.exe C:\\hooks\\guard.py')
    bare = _entry('python C:\\hooks\\guard.py')
    assert hooks._cmd_keys(spaced) == hooks._cmd_keys(bare)


@pytest.mark.xfail(strict=True, reason=(
    'claude_sessions/render.py:66-70 (4b17a81f) — regression: a colon-form SGR is stripped'))
def test_sgr_safe_keeps_colon_form_colour():
    line = '\x1b[38:5:196mred\x1b[0m'
    assert render.sgr_safe(line) == line


# ---- passing pins: hunks that checked out ---------------------------------------

def test_clean_keeps_zwj_joined_emoji():
    assert render.clean(FAMILY) == FAMILY


def test_clean_drops_bidi_override_and_tolerates_null_and_lone_surrogate():
    assert render.clean('\u202eabc') == 'abc'
    assert render.clean(None) == ''
    assert render.clean('a\udc80b') == 'ab'


def test_cmd_keys_quoted_interpreter_with_space_matches_bare():
    quoted = _entry('"C:\\Program Files\\Python312\\python.exe" C:\\hooks\\guard.py')
    assert hooks._cmd_keys(quoted) == hooks._cmd_keys(_entry('python C:\\hooks\\guard.py'))


def test_cmd_keys_python3_alias_is_stripped():
    assert hooks._cmd_keys(_entry('python3 x.py')) == ['x.py']


@pytest.mark.parametrize('cmd', [
    'rm -rf build',
    'rm -r -f build',
    'rm -fr build',
])
def test_rm_guard_blocks_recursive_force(cmd):
    import re
    assert re.search(_rm_guard_pattern(), cmd) is not None


@pytest.mark.parametrize('cmd', [
    'rm file.txt',
    'rm -f x && ls -r',
    'ls -rf',
])
def test_rm_guard_passes_safe_commands(cmd):
    import re
    assert re.search(_rm_guard_pattern(), cmd) is None


@pytest.mark.parametrize('rest,forced', [
    (['-u', 'origin', 'main'], False),
    (['--force', 'origin', 'main'], True),
    (['origin', '+main'], True),
    (['origin', ':main'], True),
    (['--dry-run', 'origin', 'main'], False),
    (['--follow-tags', 'origin', 'main'], False),
])
def test_push_parts_forced_and_deleting_pins(rest, forced):
    assert canonical._push_parts(rest, 'main')[2] is forced


def test_find_cycle_long_chain_has_no_recursion_error():
    tasks = [{'key': 't%d' % i, 'depends_on': ['t%d' % (i + 1)]} for i in range(5000)]
    tasks.append({'key': 't5000', 'depends_on': []})
    assert validate.find_cycle(tasks) is None


def test_find_cycle_reports_two_cycle():
    cyc = validate.find_cycle([{'key': 'a', 'depends_on': ['b']}, {'key': 'b', 'depends_on': ['a']}])
    assert cyc[0] == cyc[-1] and set(cyc) == {'a', 'b'}


def test_problems_tolerates_null_acceptance():
    assert isinstance(validate.problems([{'key': 'a', 'acceptance': None}]), list)


def test_values_keeps_repeated_headers_and_plain_dicts():
    m = Message()
    m['Sec-Fetch-Site'] = 'same-origin'
    m['Sec-Fetch-Site'] = 'cross-site'
    assert auth._values(m, 'Sec-Fetch-Site') == ['same-origin', 'cross-site']
    assert auth._values({'Origin': 'x'}, 'Origin') == ['x']
    assert auth._values({}, 'Origin') == []


def test_store_put_same_bytes_same_sha_leaves_no_tmp(tmp_path):
    sha = store.put(b'payload', home=str(tmp_path))
    assert store.put(b'payload', home=str(tmp_path)) == sha
    leftovers = [n for _r, _d, fs in os.walk(tmp_path) for n in fs if n.endswith('.tmp')]
    assert leftovers == []


def test_glob_double_star_slash_matches_zero_segments():
    assert R.glob('src/**/.env', 'src/.env')
    assert R.glob('src/**/.env', 'src/a/b/.env')
    assert not R.glob('src/**/.env', 'lib/.env')


def test_check_boundary_bare_string_is_one_pattern():
    action = SimpleNamespace(paths=['src/a.py'], environment=None)
    out = R.check_boundary({'paths': 'src/**'}, action, 'action')
    assert 'paths' in out['checked']


def test_check_boundary_start_stage_defers_without_paths():
    action = SimpleNamespace(paths=None, environment=None)
    out = R.check_boundary({'paths': ['src/**']}, action, 'start')
    assert out['deferred'] == ['paths'] and out['outside'] == []


def test_check_boundary_unknown_stage_fails_closed():
    action = SimpleNamespace(paths=None, environment=None)
    out = R.check_boundary({'paths': ['src/**']}, action, 'actoin')
    assert out['outside'] == ['paths']


def test_read_stdin_json_strips_bom_and_decodes_utf8():
    raw = b'\xef\xbb\xbf{"s": "caf\xc3\xa9"}'
    stream = io.TextIOWrapper(io.BytesIO(raw), encoding='cp1252')
    assert hookrules.read_stdin_json(stream) == {'s': 'caf\u00e9'}
