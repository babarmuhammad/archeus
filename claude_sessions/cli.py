"""Console-script entry point (`archeus`) — and the two answers that must
not cost anything: `--help` and `--version`.

Deliberately thin, and the statusline dispatch is deliberately duplicated from
__main__.py rather than shared: importing anything that would let it be shared is
the exact cost this exists to avoid. `main` pulls the whole TUI stack plus
`usage`, which drags in urllib/ssl/http.client for an OAuth poll the statusline
must never make — measured at 66ms of import on a path that runs on every
conversation turn, and the console script was paying it because it pointed
straight at main:run.

`--help` lives HERE for the same reason plus one of its own: it is the first
thing a new install types, and it must neither pay for the TUI stack nor be
breakable by anything in it. This module imports the standard library only.
"""
import sys

HELP = """archeus {ver}— The memory and workspace layer for AI coding agents.
Works with Claude Code, OpenAI Codex and pi.

USAGE
  archeus                  open the workspace UI (TUI unless ui_mode says GUI)
  archeus --gui | --tui    force the web/desktop GUI, or the terminal UI
  archeus <command> [...]

COMMANDS
  workspace status           print the current folder's project status — memory
                             freshness, CLAUDE.md, MCP servers, git. No UI, so
                             it is safe to call from a script or a hook.
  recall "<query>"           print the task-relevant slice of this project's
                             memory graph. This is what the recall hook injects
                             into a session, and what CLAUDE.md points Claude at.
  review [--staged | --branch BASE] [--min-confidence N] [PATH]
                             confidence-scored review of the working tree,
                             printed to stdout.
  sync-accounts [--yes | --dry-run]
                             level every configured account up to what you have
                             provisioned (hooks, statusline, settings). Shows
                             the diff before writing anything.
  statusline                 Claude Code's statusLine command: reads one JSON
                             payload on stdin and prints one line. Install it
                             from the Hooks screen rather than wiring it by hand.
  --failover-stop            stop the background model-failover proxy.

V1 (preview)
  core [--open] [--remote-host H]...
                             run Archeus Core, the V1 control plane, in the
                             foreground on http://127.0.0.1:7337 (--open also
                             opens its app in the browser). --remote-host H
                             accepts requests for H, a tunnel's https name.
                             Walking skeleton: it runs a fake harness and a
                             stub policy only.
  status                     is Core running? Exit 0 yes, 1 no, 2 discovery failed, 3 engine failed.
  gui                        the V1 desktop app: Core's app in a window, with a tray
                             (Open, Pause all, Emergency stop, Quit). Starts Core
                             if it is not running. (--gui is the workspace GUI.)

OPTIONS
  -h, --help                 this text
  -V, --version              print the installed archeus version

WHAT YOU GET
  Projects   every folder Claude Code has a session for, across all accounts, in
             one list — launch with a chosen model, effort, permission mode,
             agent set and worktree. Projects you never want to see can be
             hidden from the list (they are not deleted, and come back).
  Memory     a per-project graph of entities, relations and learned lessons in
             <project>/.archeus/memory, injected through CLAUDE.md and the
             recall hook, so a fresh session starts knowing the project.
  Sessions   browse, resume, fork, rename, tag, export or archive any past
             session; read its transcript, tokens and cost.
  Config     MCP servers, agents, skills, plugins, hooks and output styles —
             per project and globally, per account.
  GUI        the same workspace as a local web app (--gui), bound to 127.0.0.1
             behind a per-run token. Nothing is uploaded anywhere.

FILES
  ~/.claude/archeus.json      archeus's own settings (accounts, defaults)
  ~/.claude/                    Claude Code's config dir. CLAUDE_CONFIG_DIR
                                overrides it, and archeus follows it.
  <project>/.archeus/memory   that project's memory graph

DOCS   https://docs.claudectl.space/
"""




def _version():
    try:
        from .versions import self_installed
        return self_installed() or ''
    except Exception:
        return ''


def _utf8_stdout():
    """Claude Code (and `| more`) capture stdout as a PIPE, where CPython picks
    the locale codepage — cp1252 on Windows — and an em dash raises. Every
    stdout writer in this codebase does this; see the encoding note in
    CLAUDE.md."""
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


def print_help():
    ver = _version()
    _utf8_stdout()
    print(HELP.format(ver=(ver + ' ') if ver else ''))


def print_version():
    _utf8_stdout()
    print(_version() or 'unknown')


#: The V1 verbs (archeus/cli/main.py VERBS, which a test keeps equal): Core and
#: its liveness, plus the verbs reserved for later phases. Spelled out here so
#: the dispatch imports nothing until one of them is typed.
V1_VERBS = ('core', 'status', 'terms', 'approve', 'pause', 'route', 'estop', 'pair',
            'sessions', 'resume', 'handoff', 'verify', 'decide', 'automation', 'devices',
            'tui', 'gui', 'executions', 'doctor', 'wait', 'top', 'memory', 'migrate',
            'session-policy')

#: The verbs that main.run answers (plus `help` and `statusline`, which dispatch
#: answers itself). test_cli_help.py walks main.run and keeps this list equal to
#: what it finds, so a new verb cannot be added to one side only.
MAIN_VERBS = ('workspace', 'recall', 'sync-accounts', 'review', 'statusline', 'help')


def loop_run(argv):
    """`archeus --loop-run <path> [--cfgdir X]`: one headless tick, no TUI. A
    scheduled task fires this every N minutes, so it must not import the TUI
    stack; `loops` reaches config and proc only."""
    from .loops import run_once
    cfg = None
    if '--cfgdir' in argv:
        at = argv.index('--cfgdir') + 1
        if at >= len(argv):
            raise SystemExit('archeus --loop-run: --cfgdir needs a folder after it')
        cfg = argv[at]
    raise SystemExit(run_once(argv[2], cfg))


def self_update(argv):
    """The deferred self-upgrade worker (versions.update_self spawns it). pip is
    about to replace every file in this package, so the worker holds no lazy
    import of one: `proc` and the after-steps are resolved here, before the wait."""
    import json
    import os
    from .proc import RESTART_WAIT_LIMIT, wait_and_run
    # `notify.command` needs the settings and the platform, both readable now.
    _to = os.environ.get('ARCHEUS_UPDATE_TO') or ''
    try:
        _relaunch = json.loads(os.environ.get('ARCHEUS_RELAUNCH') or 'null')
    except ValueError:
        _relaunch = None
    # the console scripts this process may have locked. Resolved by the PARENT,
    # which is the one that knows how it was launched; the worker only moves
    # what it is handed, and puts it back if the install fails.
    try:
        _free = json.loads(os.environ.get('ARCHEUS_FREE') or '[]')
    except ValueError:
        _free = []
    _after = []
    try:
        from .notify import command, enabled
        if enabled():
            _after.append(command(
                'archeus updated' + (' to ' + _to if _to else ''),
                'archeus is restarting.' if _relaunch
                else 'Start archeus to use the new version.'))
    except Exception:
        pass
    # A restart helper is the one with a relaunch: it gives up on a live archeus
    # after a limit (a GUI that never exits must not hold the helper forever), and
    # it counts a pid it cannot read as still alive until then.
    _restart = bool(_relaunch)
    raise SystemExit(wait_and_run(
        argv[2], argv[3:], after=_after, free=_free,
        always=[_relaunch] if _restart else (),
        timeout=RESTART_WAIT_LIMIT if _restart else None,
        unknown_is_alive=_restart,
        failed_mark=os.environ.get('ARCHEUS_UPDATE_FAILED') or None))


def run():
    dispatch(sys.argv)


def _refuse(message):
    """A usage error on stderr and exit 2. The text goes through the stderr codec with
    backslashreplace, so a non-ASCII verb on an ASCII console prints as an escape."""
    enc = getattr(sys.stderr, 'encoding', None) or 'ascii'
    try:
        text = message.encode(enc, 'backslashreplace').decode(enc)
    except LookupError:    # a stderr codec Python does not know: fall back to ASCII
        text = message.encode('ascii', 'backslashreplace').decode('ascii')
    print(text, file=sys.stderr)
    raise SystemExit(2)


def dispatch(argv):
    """The one command-line dispatch: the `archeus` console script (run) and
    `python -m claude_sessions` (__main__) both call it. Order matters: the
    scheduled and self-upgrade entries come before anything that imports the
    package, and the TUI stack is the fall-through."""
    if len(argv) >= 3 and argv[1] == '--loop-run':
        loop_run(argv)
    if len(argv) >= 4 and argv[1] == '--self-update':
        self_update(argv)
    if len(argv) >= 2 and argv[1] == 'statusline':
        from .statusline import main
        raise SystemExit(main(argv[2:]))
    if len(argv) >= 2 and argv[1] in V1_VERBS:
        from archeus.cli.main import main as v1
        raise SystemExit(v1(argv[1:]))
    if len(argv) >= 2 and argv[1] in ('--help', '-h', 'help'):
        print_help()
        return
    if len(argv) >= 2 and argv[1] in ('--version', '-V'):
        print_version()
        return
    if len(argv) >= 3 and argv[1] == 'workspace' and argv[2] in ('--help', '-h', 'help'):
        print_help()
        return
    if len(argv) >= 2 and argv[1] == 'workspace' and argv[2:3] not in (['status'],):
        _refuse("archeus: 'workspace' needs 'status' (see archeus --help)")
    if len(argv) >= 2 and not argv[1].startswith('-') and argv[1] not in MAIN_VERBS:
        _refuse("archeus: unknown command '%s' (see archeus --help)" % argv[1])
    from .main import run as _run
    _run()
