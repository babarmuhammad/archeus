"""T-3070 · PROPOSED-95-8 — one quoted Windows path must stay ONE argv element.

`_mcp_add_flow` (claude_sessions/mcp.py:369-373) turns the one-line command the
user typed into the server's own argv with `target.split()` and `['--', *parts]`.
Plain whitespace splitting ignores quoting, so the quoting a user writes to hold
a path together does two wrong things at once: it SPLITS at the space inside the
quotes, and it KEEPS the quote characters inside the elements it produces. The
runner then receives a fragment of a path with a quote glued to it as the server
program, and the second fragment as an argument that names nothing. Quoting is
therefore worse than not quoting.

The rule is already adopted in this tree — `archeus/core/verification/
evidence.py:58-62` splits with `shlex` and strips the outer quotes on the
non-POSIX branch. The platform picks the grammar, never the text.

The green contract this file must not move is the one the two sibling files
already pin for commands with NO quotes at all
(tests/test_gaps3_claude_sessions_mcp_b.py §6,
tests/test_gaps7_claude_sessions_mcp_b.py): one word per argv element after a
single `--`, the `-e` pairs before it, no re-joining. Probe 4 re-pins that
contract here so the two can be read side by side; neither file is edited.

Probes (1-3 are the defect, 4-7 are the contract around the fix):
 1. mcp.py:370-371  a quoted Windows path is ONE element, quotes gone
 2. mcp.py:370-371  the same rule on POSIX with the single-quote grammar
 3. mcp.py:370-371  the invariant: the user's quotes never survive into an element
 4. mcp.py:370-371  the plain command every existing pin uses must not move
 5. mcp.py:370-371  an unparseable command stays exactly as inert as today
 6. mcp.py:369-373 + 398-399  the `-e` pairs stay before `--` under the new splitter
 7. mcp.py:372-373  the URL branch is untouched: one target element, no `--`,
                    no `shlex` in its construction

Everything here is a fake. The only seams are the `_Ui` fakes named in the card
(`text_input`, `menu`, `_mcp_run`, `confirm`, `pager`, `flash`,
`run_with_progress`, `get_claude_exe`) patched on the `mcp` module where the
flow reads them by value, plus `harness.Sandbox` for the account home. The
command under test is a synthetic path and `invented-server` / `synthetic.invalid`
names: no subprocess, no socket, no thread, no sleep, no real binary, no real
installation, nothing read from an account home, nothing written outside tmp_path.
"""
import os
import shlex
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))

import pytest  # noqa: E402

from harness import Sandbox  # noqa: E402

from claude_sessions import mcp as mcp_mod  # noqa: E402

FAKE_EXE = 'C:\\synthetic\\claude.exe'
URL = 'https://synthetic.invalid/mcp'

#: the everyday case: a program under `Program Files`, quoted the way a shell wants it
WIN_CMD = '"C:\\Program Files\\nodejs\\npx.cmd" -y srv-pkg'
WIN_ARGV = [r'C:\Program Files\nodejs\npx.cmd', '-y', 'srv-pkg']
#: the other half of the grammar, the one `str.split()` also gets wrong
POSIX_CMD = "node server.js --dir '/srv/my dir'"
POSIX_ARGV = ['node', 'server.js', '--dir', '/srv/my dir']

REASON_WIN = ('T-9094 F6: mcp.py:370 target.split() splits the user\'s quoted path '
              'at the space inside the quotes AND leaves the quote characters in the '
              'elements, so claude mcp add receives a quoted path fragment as the '
              'server program')
REASON_POSIX = ('T-9094 F6: the same split drops no quotes on POSIX either, so a '
                'quoted argument with a space is two elements')

#: Probes 1-3 carried `@pytest.mark.xfail(strict=True, reason=REASON_WIN / REASON_POSIX)`
#: on the red run (output in the card report: `4 passed, 3 xfailed`). With the fix in
#: place they XPASS, and a strict xfail reports an XPASS as a FAILURE, so the marker
#: is promoted off here and the reason strings stay as the record of what was broken.
#: Put the marker back with these reasons to see the three probes go red again.


# ── seam fakes (the same ones tests/test_gaps3_claude_sessions_mcp_b.py:66-121 uses) ─

class _Recorder:
    """Records every call; answers from a canned queue, then None (a cancel)."""

    def __init__(self, results=(), default=None):
        self.calls = []
        self._left = list(results)
        self._default = default

    def __call__(self, *args, **kwargs):
        self.calls.append((list(args), dict(kwargs)))
        return self._left.pop(0) if self._left else self._default

    def __len__(self):
        return len(self.calls)


class _Ui:
    """Every interactive and runner seam of the add flow, replaced on `mcp` itself.

    `_mcp_add_flow` reads `menu`/`text_input` from the module globals and
    `_mcp_add_with_extras` calls the module-global `_mcp_run`, so the recorded
    runner argument list IS the argv `claude mcp add` would have received. No
    `subprocess`, no `proc.run`, no progress screen.
    """

    def __init__(self, monkeypatch, inputs=(), menus=(), runs=(), confirms=(),
                 pager_keys=(), progress=()):
        self.text_input = _Recorder(inputs)
        self.menu = _Recorder(menus)
        self.mcp_run = _Recorder(runs)
        self.confirm = _Recorder(confirms)
        self.pager = _Recorder(pager_keys)
        self.flash = _Recorder()
        self.progress = _Recorder(progress)
        for name, fake in (('text_input', self.text_input),
                           ('menu', self.menu),
                           ('_mcp_run', self.mcp_run),
                           ('confirm', self.confirm),
                           ('pager', self.pager),
                           ('flash', self.flash),
                           ('run_with_progress', self.progress)):
            monkeypatch.setattr(mcp_mod, name, fake)
        monkeypatch.setattr(mcp_mod, 'get_claude_exe', lambda: FAKE_EXE)

    def flashes(self):
        return [(a[0], k.get('ok', True)) for a, k in self.flash.calls]


def EDGE(ui):
    """The argv the flow handed to the runner."""
    return ui.mcp_run.calls[0][0][0]


def edge(ui):
    return EDGE(ui).index('--')


def add_stdio(monkeypatch, tmp_path, target, env=''):
    """Drive `_mcp_add_flow` through the stdio branch: name, command, env, menus.

    One Sandbox per tmp_path: `harness.Sandbox` creates its fake projects dir,
    so a test that drives the flow twice passes its own subdirectory each time.
    """
    Sandbox(monkeypatch, tmp_path)
    ui = _Ui(monkeypatch, inputs=['inv-srv', target, env], menus=['stdio', 'user'],
             runs=[('added', False)])
    mcp_mod._mcp_add_flow()
    return ui


# ── 1-3. the defect ──────────────────────────────────────────

def test_quoted_windows_path_stays_one_argv_element(monkeypatch, tmp_path):
    """mcp.py:370-371 (red-run marker: xfail strict, REASON_WIN) — the program the
    user quoted used to arrive as TWO quoted fragments."""
    ui = add_stdio(monkeypatch, tmp_path, WIN_CMD)

    assert len(ui.mcp_run) == 1
    assert ('Added inv-srv', True) in ui.flashes()
    assert EDGE(ui)[edge(ui) + 1:] == WIN_ARGV


@pytest.mark.skipif(os.name == 'nt',
                    reason='single-quote grammar is POSIX; the nt branch keeps its '
                           'literal-backslash contract')
def test_quoted_posix_path_stays_one_argv_element(monkeypatch, tmp_path):
    """mcp.py:370-371 (red-run marker: xfail strict, REASON_POSIX) — the same split
    on a POSIX quoted argument gave two elements, both carrying a quote character."""
    ui = add_stdio(monkeypatch, tmp_path, POSIX_CMD)

    assert len(ui.mcp_run) == 1
    assert EDGE(ui)[edge(ui) + 1:] == POSIX_ARGV


def test_the_users_quotes_never_survive_into_an_argv_element(monkeypatch, tmp_path):
    """mcp.py:370-371 (red-run marker: xfail strict, REASON_WIN) — the invariant under
    both commands: quoting is a SHELL convention, so it is consumed by the split and
    never reaches an element."""
    for n, target in enumerate((WIN_CMD, POSIX_CMD)):
        ui = add_stdio(monkeypatch, tmp_path / ('case-%d' % n), target)
        assert len(ui.mcp_run) == 1
        words = EDGE(ui)[edge(ui) + 1:]
        assert all(not (a.startswith('"') or a.endswith('"')
                        or a.startswith("'") or a.endswith("'")) for a in words), words


# ── 4-7. the contract the fix must not move ─────────────────

def test_plain_command_keeps_the_argv_the_existing_pins_expect(monkeypatch, tmp_path):
    """mcp.py:370-371 + 398-399 — `tests/test_gaps3_claude_sessions_mcp_b.py:358-365`
    re-pinned here, so the old contract and the new one are read side by side.
    That file is NOT edited."""
    Sandbox(monkeypatch, tmp_path)
    ui = _Ui(monkeypatch, inputs=['inv-srv', 'npx -y invented-server', 'KEY=1 OTHER=2'],
             menus=['stdio', 'project'], runs=[('added', False)])
    mcp_mod._mcp_add_flow()

    assert len(ui.mcp_run) == 1
    argv = EDGE(ui)
    assert argv == ['add', '-s', 'project', '-e', 'KEY=1', '-e', 'OTHER=2',
                    '-t', 'stdio', 'inv-srv', '--', 'npx', '-y', 'invented-server']
    assert argv.count('--') == 1
    sep = argv.index('--')
    assert all(' ' not in a for a in argv[sep + 1:])          # never re-joined
    assert all(isinstance(a, str) for a in argv)


def test_an_unparseable_command_stays_as_inert_as_it_is_today(monkeypatch, tmp_path):
    """mcp.py:370-371 — `shlex.split` raises `ValueError: No closing quotation` on
    this text. The flow must fall back to today's answer, not escape the manager as
    a traceback: no exception may leave `_mcp_add_flow`."""
    ui = add_stdio(monkeypatch, tmp_path, 'npx -y "invented')

    assert len(ui.mcp_run) == 1                              # exactly one, and it ran
    assert EDGE(ui)[edge(ui) + 1:] == ['npx', '-y', '"invented']
    assert ('Added inv-srv', True) in ui.flashes()


def test_quoted_path_with_extras_keeps_every_dash_e_before_the_double_dash(monkeypatch,
                                                                            tmp_path):
    """mcp.py:369-373 + 398-399 — the extras' position is a property of the extras,
    not of the command: `tests/test_gaps3_claude_sessions_mcp_b.py:361-363` under
    the new splitter."""
    Sandbox(monkeypatch, tmp_path)
    ui = _Ui(monkeypatch, inputs=['inv-srv', WIN_CMD, 'KEY=1'],
             menus=['stdio', 'user'], runs=[('added', False)])
    mcp_mod._mcp_add_flow()

    argv = EDGE(ui)
    sep = argv.index('--')
    assert argv.count('--') == 1
    assert argv[:sep] == ['add', '-s', 'user', '-e', 'KEY=1', '-t', 'stdio', 'inv-srv']
    for flag in ('-e', '-s', '-t'):
        assert flag not in argv[sep:]
    assert argv.count('KEY=1') == 1 and argv.count('-e') == 1
    assert argv[sep + 1:]                                    # the command is its own argv


def test_url_branch_is_untouched_one_target_element_and_no_double_dash(monkeypatch,
                                                                        tmp_path):
    """mcp.py:372-373 (`args += fence_operands([target])`) — not this card. The URL
    arrives as one element, with no `--` (fence_operands adds none when no operand
    starts with '-') and with no `shlex` anywhere in its construction."""
    Sandbox(monkeypatch, tmp_path)
    ui = _Ui(monkeypatch, inputs=['svc', URL, ''], menus=['http', 'user'],
             runs=[('added', False)])

    def no_shlex(*a, **k):                                   # the URL never reaches it
        raise AssertionError('shlex must not tokenise the URL branch')

    monkeypatch.setattr(shlex, 'split', no_shlex)      # the stdlib seam, wherever it
    mcp_mod._mcp_add_flow()                             # is imported from

    assert EDGE(ui) == ['add', '-s', 'user', '-t', 'http', 'svc', URL]
    assert '--' not in EDGE(ui)
    assert EDGE(ui).count(URL) == 1
