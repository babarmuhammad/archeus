"""T-1500: the rule text that `classifier_rules()` renders for archeus/core/execution/canonical.py
483-548 (gate §12). Each test reads the tables from the module and checks the rendered line
that states them, so an entry dropped from a table or from its line fails here. No test
pins the text against a copy of itself; the rendered line is the thing under test.
"""

import re

from archeus.core.execution import canonical as C


def _rules():
    return C.classifier_rules()


def _line(start):
    hits = [line for line in _rules() if line.startswith(start)]
    assert len(hits) == 1, start
    return hits[0]


def _words(text):
    return set(re.findall(r'[\w.+-]+', text))


def _has(text, word):
    return re.search(re.escape(word) + r'(?![\w-])', text) is not None


def test_rules_are_nonempty_strings_and_first_line_lists_never_sorted():
    # canonical.py:483-485: a dropped _NEVER entry, or a lost sort, changes this join
    rules = _rules()
    assert isinstance(rules, list) and rules
    assert all(isinstance(line, str) and line for line in rules)
    assert rules[0].startswith('unclassified: a first word with = (NAME=value); the programs ')
    assert rules[0].endswith(', '.join(sorted(C._NEVER)))


def test_find_line_names_every_run_option_and_the_rm_case():
    # canonical.py:486-487: _FIND_RUN and -delete must stay named, rm stays destructive
    find = _line('find:')
    assert _has(find, '-delete') and 'destructive' in find
    for option in C._FIND_RUN:
        assert _has(find, option), option
    assert 'rm' in find


def test_git_line_names_every_skipped_global_option_and_the_held_ones():
    # canonical.py:496-498: a global option named here is skipped with its value; -c and
    # --config-env make the call unclassified; the line says no other option is skipped
    git = _line('git: -C')
    for option in ('-C', '--git-dir', '--work-tree', '--namespace', '--super-prefix'):
        assert _has(git, option), option
    assert 'are skipped with their value' in git
    for option in ('-c', '--config-env'):
        assert _has(git, option), option
    assert 'any other global option not in the tables' in git


def test_carrier_line_names_every_carrier_letter_and_long_name():
    # canonical.py:504-507: letters and long names of every _CARRIERS entry are held
    carrier = _line('carrier options')
    for prog in ('tar', 'gtar', 'bsdtar'):
        assert prog in carrier
    for name in C._TAR[1]:
        assert _has(carrier, '--' + name), name
    for prog, (short, longs) in C._CARRIERS.items():
        if prog in ('tar', 'gtar', 'bsdtar'):
            continue
        for letter in short:
            assert '-' + letter in carrier, (prog, letter)
        for name in longs:
            assert _has(carrier, '--' + name), (prog, name)
    assert '-I or -F' in carrier and 'tar cIf x' in carrier


def test_abbreviation_line_names_each_program_and_the_checkpoint_exception():
    # canonical.py:508-511: git clone, fetch, pull, ls-remote, push and the --checkpoint exception
    abbrev = _line('a long option of a carrier')
    assert 'of git clone, fetch, pull, ls-remote, push (' in abbrev
    for option in ('--config', '--config-env', '--upload-pack', '--receive-pack', '--exec',
                   '--force', '--delete', '--mirror'):
        assert _has(abbrev, option), option
    assert 'except --checkpoint' in abbrev
    assert 'two letters or more' in abbrev


def test_families_line_names_every_table_member_and_code_is_always_unclassified():
    # canonical.py:520-523: the families line lists _SHELL_NAMES, _PY_NAMES, _NODE_NAMES, _CODE_NAMES
    families = _words(_line('families (closed)'))
    for table in (C._SHELL_NAMES, C._PY_NAMES, C._NODE_NAMES, C._CODE_NAMES):
        assert set(table) <= families, sorted(set(table) - families)
    assert 'code is always unclassified' in _line('families (closed)')


def test_family_letter_lines_carry_the_letters_of_each_family():
    # canonical.py:525-528: shell, python, node, perl, ruby, php each carry _LETTERS in their text
    segments = [s.strip() for s in ' '.join(_rules()).split(';')]
    start = next(i for i, s in enumerate(segments) if 'shell family:' in s)
    for family, letters in C._LETTERS.items():
        seg = next(s for s in segments[start:] if re.search(r'(?<![\w-])' + family + r'(?: family)?:', s))
        tokens = re.findall(r'\w+', seg)
        if family == 'shell':
            assert letters in tokens, (family, letters)
        else:
            for letter in letters:
                assert letter in tokens, (family, letter)


def test_cmd_and_pwsh_lines_name_cmd_words_and_pwsh_exceptions_and_dashes():
    # canonical.py:533-536: every CMD_WORDS entry; -ExecutionPolicy, -ConfigurationName in full,
    # and the four switch dashes
    cmd = _line('cmd: an argument with')
    for word in C.CMD_WORDS:
        assert word in cmd, word
    pwsh = _line('powershell, pwsh:')
    for name in C.PWSH_NOT_CODE:
        assert '-' + name in pwsh.lower(), name
    for dash in ('hyphen', 'en dash', 'em dash', 'horizontal bar'):
        assert dash in pwsh, dash


def test_send_flags_line_names_every_send_flag_and_the_request_method_rule():
    # canonical.py:544-547: every _SENDS entry, the long prefixes, -X or --request with a method
    sends = _line('send flags')
    for flag in C._SENDS:
        assert _has(sends, flag), flag
    for prefix in ('--data', '--form', '--post-', '--body-'):
        assert prefix in sends, prefix
    assert '-X or --request' in sends and 'other than GET' in sends


def test_git_rebase_and_config_line_names_every_config_run_key():
    # canonical.py:537-538: every _GIT_CONFIG_RUNS key is named on the rebase-and-config line
    rebase = _line('git: rebase')
    assert ', '.join(C._GIT_CONFIG_RUNS) in rebase
    assert _has(rebase, '-x') and _has(rebase, '--exec')
