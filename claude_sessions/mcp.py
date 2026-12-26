import os
import re
import shlex
import threading
import time

from archeus.core.redact import redact
from .config import W, get_claude_exe, open_in_editor
from .claude_md import block_span, well_formed
from .sessions import get_session_info
from .ui import (menu, _cls, pause, run_with_progress, text_input,
                 confirm, flash, paths_menu, pager)
from . import config as _c
from . import render
from .skillscan import _HIDDEN_CHARS


# ── MCP status ────────────────────────────────────────────────

#: `claude mcp list` connects to every configured server before answering, so it
#: costs ~1.7s measured — 42% of a profiled /api/dashboard, which the SPA polls
#: every 10 seconds. The endpoint's own `_dash_cache` cannot help: its TTL and
#: the poll interval are the same number, so every poll was a cache miss and a
#: fresh subprocess. A server going up or down is not something you need to see
#: inside 30s, and every MCP page action already busts this by calling with
#: `refresh=True`.
#: ponytail: process-local dict, no lock — a duplicate probe is harmless
_STATUS_TTL = 30
_status_cache = {}


def get_mcp_status(cfgdir=None, refresh=False):
    """Run `<cli> mcp list`, return list of (name, status) tuples. Cached 30s.

    cfgdir names the account AND the CLI: `claude mcp` honours
    CLAUDE_CONFIG_DIR, and without it the list came from whichever account
    archeus inherited while every other MCP surface resolved the active one.
    `harnesses.of(cfgdir)` turns the same argument into which BINARY to run, so
    a Codex home answers with Codex's servers rather than with Claude Code's.

    Codex was declared as having no MCP for one release, and that was wrong
    rather than cautious: `codex mcp list --json` is a full read, offline and
    unauthenticated, with `get`, `add` and `remove` beside it. It is read here
    through its `--json` form because the text table masks every env value as
    `*****` and its column widths move with the content.
    """
    key = _c.resolve_config_dir(cfgdir)
    hit = _status_cache.get(key)
    if hit and not refresh and time.time() - hit[0] < _STATUS_TTL:
        return list(hit[1])

    def miss():
        """Cache the empty answer too.

        Only the success path wrote the cache, so the three ways this returns []
        — no claude.exe, proc.run gave up, the parse raised — re-spawned a 1.7s
        subprocess on every 10-second dashboard poll. That is the case that
        costs the MOST, because `claude mcp list` returning nothing usually
        means it is slow-failing or timing out. Same argument `paths.py` makes
        for caching a negative result.
        """
        _status_cache[key] = (time.time(), [])
        return []

    from . import harnesses as _h
    hid = _h.of(cfgdir)['id']
    if hid == 'codex':
        # a different binary, a different answer shape, and the same cache.
        # `enabled`/`disabled_reason` is what Codex reports instead of a live
        # connection check, so a disabled server reads 'fail' with its reason
        # rather than being dropped — the state the user most needs to see.
        from . import codex
        try:
            rows = [(r['name'], 'ok' if r['enabled'] else 'fail')
                    for r in codex.mcp_list(_c.resolve_config_dir(cfgdir))]
        except Exception:
            return miss()
        _status_cache[key] = (time.time(), list(rows))
        return rows
    # `get_claude_exe()` for the default harness, NOT `harnesses.exe('claude')`,
    # even though the first is a delegate to the second. This module imports it
    # BY VALUE and the MCP tests stub that name — resolving through `harnesses`
    # instead walked straight past the stub, ran against whatever binary the
    # developer happens to have installed, and passed locally for that reason
    # while every CI leg returned an empty list. Same shape as the by-value
    # bridge-patch lesson: the seam a test owns is the seam to call.
    claude_exe = get_claude_exe() if hid == _h.DEFAULT else _h.exe(hid)
    if not claude_exe:
        return miss()
    # Through proc.run, not subprocess directly. It was the last hand-rolled
    # spawn outside that module, and being outside it had a cost: the test
    # suite's process stubs patch `proc`, so every endpoint test that touched
    # MCP ran the REAL `claude mcp list` against the user's real account —
    # caught by the conftest guard that restores files a test damaged.
    from . import proc
    try:
        r = proc.run([claude_exe, 'mcp', 'list'], timeout=10, cwd=os.getcwd(),
                     env=_c.account_env(cfgdir))
        if r is None:
            return miss()
        lines = (r.stdout + r.stderr).splitlines()
        servers = []
        for line in lines:
            line = line.strip().lstrip('\ufeff')
            if not line or line.startswith('Checking MCP server health'):
                continue
            if ':' not in line:
                continue
            name = render.clean(line.split(':')[0]).strip().replace('claude.ai ', '')
            if not name:
                continue
            status = line.rsplit(' - ', 1)[-1]      # never the URL: it may hold 'auth' or '!'
            if '✔' in status or 'Connected' in status:
                servers.append((name, 'ok'))
            elif '!' in status or 'auth' in status.lower():
                servers.append((name, 'auth'))
            else:
                # A failed/timed-out server used to match neither branch and
                # vanish from the list entirely — the one state the user most
                # needs to see.
                servers.append((name, 'fail'))
        _status_cache[key] = (time.time(), list(servers))
        return servers
    except Exception:
        return miss()


def _status_icon(status):
    if status == 'ok':
        return f'{_c.C_OK}✔{_c.C_RESET}'
    if status == 'fail':
        return f'{_c.C_ERR}✘{_c.C_RESET}'
    return f'{_c.C_WARN}!{_c.C_RESET}'


mcp_servers = []
_mcp_ready = False
_mcp_error = False
_mcp_started = False
_mcp_start_lock = threading.Lock()

def _mcp_background():
    global mcp_servers, _mcp_ready, _mcp_error
    try:
        mcp_servers = get_mcp_status()
    except Exception:
        _mcp_error = True
        _c.log.exception('mcp status failed')
    _mcp_ready = True


def ensure_mcp_background():
    """Start the one background probe on first use. Importing this module spawns nothing:
    `claude mcp list` costs seconds and a test or a CLI that never reads status must not pay it."""
    global _mcp_started
    with _mcp_start_lock:
        if _mcp_started:
            return
        _mcp_started = True
    threading.Thread(target=_mcp_background, daemon=True).start()


# ── global CLAUDE.md / MCP analysis ──────────────────────────

def analyze_mcp_tools(mcp_name):
    """Run claude --print to get MCP tool list. Shows progress. Returns markdown string."""
    if not re.fullmatch(r'[\w.\-: ]+', mcp_name):
        return ''   # quoted in the prompt; spaces and colons are real ("claude.ai Notion", "plugin:x:y")
    claude_exe = get_claude_exe()
    if not claude_exe:
        return ''
    prompt = (
        f"Using the MCP server named \"{mcp_name}\", call the tools/list endpoint and list every available tool. "
        f"For each tool output: tool name, one-line description, and key parameters. "
        f"Format as markdown. Be concise. No intro text. "
        f"Do not create, write, or edit any files — output the markdown directly."
    )
    from . import memory
    out = memory._claude_stdin(
        prompt, None, timeout=120,
        crumbs=('ARCHEUS', mcp_name, 'MCP ANALYSIS'),
        label=f'Analyzing {mcp_name} MCP tools via Claude...  (15-60s)')
    return (out or '').strip()


_TOOLS_DOC_MAX = 8 * 1024   # a tool list is a few KB; every session reads the file it lands in

#: what an empty global CLAUDE.md starts as, so the TUI and the GUI create the
#: same file rather than two slightly different ones.
GLOBAL_MD_STUB = ('# Global Claude Context\n'
                  '<!-- This file is read by Claude in every session -->\n\n')


def update_global_claude_md_mcp(mcp_name, tools_doc, cfgdir=None):
    """Write/update MCP section in global CLAUDE.md using per-MCP sentinels.

    Atomic, because Claude Code reads this file every session: a plain
    open(...,'w') that dies partway leaves a half-written file and breaks the
    user's whole session, not just archeus. The existing gate only walks
    writers NAMED settings, so it never looked here.
    """
    path      = _c.global_claude_md_for(cfgdir)
    start_tag = f'<!-- MCP:{mcp_name}:START -->'
    end_tag   = f'<!-- MCP:{mcp_name}:END -->'
    if len(tools_doc.encode('utf-8')) > _TOOLS_DOC_MAX:
        return False   # the model reply is not a doc of any size: refuse rather than cut it
    tools_doc = redact(tools_doc)
    if '<!--' in tools_doc:
        return False   # tools_doc comes from the server: it could close, nest or plant any block
    if not re.fullmatch(r'[\w.\-]+', mcp_name):
        return False   # the name is built into the marker comments: plain names only
    section   = f"{start_tag}\n## MCP: {mcp_name}\n{tools_doc}\n{end_tag}\n"

    existing = ''
    if os.path.exists(path):
        try:
            # newline='' keeps CRLF outside the block; strict decoding refuses what it cannot round-trip
            with open(path, encoding='utf-8', newline='') as f:
                existing = f.read()
        except Exception:
            return False   # its text is unknown: not ours to replace

    eol = '\r\n' if '\r\n' in existing else '\n'
    section = section.replace('\r\n', '\n').replace('\n', eol)
    if not well_formed(existing, start_tag, end_tag):
        return False   # stray markers: not ours to rewrite, same as unreadable
    span = block_span(existing, start_tag, end_tag)
    if span:
        if block_span(existing[span[1]:], start_tag, end_tag):
            return False   # a second pair under this name: which one is ours?
        # the span stops before END's own line break, which existing[span[1]:] keeps
        final = existing[:span[0]] + section.rstrip('\n') + existing[span[1]:]
    elif existing:
        final = existing.rstrip('\r\n') + eol * 2 + section
    else:
        final = '# Global Claude Context\n<!-- Edit freely — MCP sections auto-updated -->\n\n' + section

    return _c.write_atomic(path, final)


def global_claude_md_menu():
    """Sub-menu: pick MCP to analyze, or edit global CLAUDE.md."""
    from . import config as _c
    global_claude_md = _c.global_claude_md_for()
    mcp_items = []
    for name, status in mcp_servers:
        icon = _status_icon(status)
        mcp_items.append((f"{icon}  {name}", f'mcp:{name}'))
    mcp_items += [(f"{'─' * W}", None), ('📝  Edit global CLAUDE.md in editor', '__edit__')]

    while True:
        sel = menu(mcp_items, "GLOBAL CLAUDE.md  /  Select MCP to analyze")
        if not sel:
            return
        if sel == '__edit__':
            if not os.path.exists(global_claude_md):
                _c.write_atomic(global_claude_md, GLOBAL_MD_STUB)
            open_in_editor(global_claude_md)
            return
        if sel.startswith('mcp:'):
            mcp_name = sel[4:]
            tools_doc = analyze_mcp_tools(mcp_name)
            if tools_doc:
                ok = update_global_claude_md_mcp(mcp_name, tools_doc)
                _cls()
                if ok:
                    print(f"\n  ✔ Written to {global_claude_md}\n")
                    print(f"  Claude will see {mcp_name} tool docs in every session.\n")
                    open_in_editor(global_claude_md)
                else:
                    print(f"\n  ✘ Failed to write {global_claude_md}\n")
            else:
                _cls()
                print(f"\n  ✘ No output from Claude — MCP may need authentication.\n")
            pause("  Press Enter to continue...")
            return


# ── MCP server management (claude mcp add/remove/get/list) ───

MCP_SCOPES     = ['local', 'user', 'project']
MCP_TRANSPORTS = ['stdio', 'http', 'sse']


def fence_operands(ops):
    """Operands starting with '-' follow one '--', so the CLI reads them as values."""
    i = next((k for k, t in enumerate(ops) if t.startswith('-')), None)
    return list(ops) if i is None else [*ops[:i], '--', *ops[i:]]


_SECRET_BLOCKS = {'Environment:': '=', 'Headers:': ':'}
# the labels `claude mcp get` prints: only these end an armed block, so `TOKEN: a:b` stays masked
_FIELD_LABELS = {'Scope', 'Status', 'Type', 'URL', 'Command', 'Args', 'Environment', 'Headers'}
# a tab or any Unicode Zs space (no-break, em, ideographic ...) is indent; a BOM, zero-width
# or bidi character may sit before or after the indent, so the lead run takes both. The hidden
# set is skillscan's plus the Arabic letter mark, which skillscan shows but does not flag
_HIDDEN = '(?:' + _HIDDEN_CHARS + '|\u061c)'
_INVISIBLE = re.compile(_HIDDEN)
_LEAD = re.compile(r'(?:[\t \u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]|' + _HIDDEN + ')*')


# a label with its value on the same line; a tab, no space or a no-break space may follow the colon
_LABEL_LINE = re.compile(r'(Environment|Headers):\s*(.*)')


_KEY_NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_.-]*')

# only these end a line: splitlines() also breaks on U+2028, U+0085 and \x0b inside a value,
# and a fragment that reads as a field label would close the armed block
_LINE_END = re.compile(r'\r\n|\r|\n')
# the breaks _LINE_END does not cut on: a secret label after one of them is still a label
_BREAK = re.compile(r'[\u2028\u2029\u0085\x0b\x0c\x1c-\x1e]')


def _mask_pair(text, sep):
    key, found, _ = text.partition(sep)
    if not (found and _KEY_NAME.fullmatch(key)):   # keep the text before the separator only if it is a key
        return '[redacted]'
    return key + sep + (' ' if sep == ':' else '') + '[redacted]'


def _break_label(body):
    """The separator of a secret label that follows a line break inside this line, or None."""
    for frag in _BREAK.split(body)[1:]:
        m = _LABEL_LINE.match(frag[_LEAD.match(frag).end():])
        if m:
            return _SECRET_BLOCKS[m.group(1) + ':']
    return None


def mask_detail(text):
    """`claude mcp get` text with each Environment and Headers value replaced by
    a mask and its key kept. A value is a credential under any name (MY_SETTING),
    so the pattern redactor cannot be trusted with it."""
    lines = _LINE_END.split(text)
    if len(lines) > 1 and lines[-1] == '':   # the newline that ends the text opens no line
        lines.pop()
    out, sep, block = [], None, 0
    for line in lines:
        lead = _LEAD.match(line).end()
        # the printed line drops the hidden characters, in the indent and inside the label too
        pad, body, raw = _INVISIBLE.sub('', line[:lead]), _INVISIBLE.sub('', line[lead:]), line[lead:]
        line = pad + body
        depth = len(pad)
        hidden = _break_label(body) if _BREAK.search(body) else None
        if not body:
            out.append(line)
        elif sep and depth > block:
            out.append(pad + _mask_pair(body, sep))
        elif hidden:   # `Scope: x<U+2028>Environment: K=v` arms the block; the line is masked whole
            sep, block = hidden, depth
            out.append(pad + '[redacted]')
        elif sep and (_BREAK.search(body) or not (_is_field_label(raw) and depth == block)):
            # a shallower line inside a value (a multi-line PEM, say), or a same-depth line
            # that is not a field label, is still the value; a line with a break is not split
            # here, so it is masked whole. A shallower label is one too: only the block's own
            # depth is a field boundary (a column-0 label may continue an indented value)
            out.append(pad + '[redacted]')
        else:
            m = _LABEL_LINE.match(body)
            if m:   # a secret label re-arms; a plain field label leaves an armed block armed
                sep, block = _SECRET_BLOCKS[m.group(1) + ':'], depth
            if m and m.group(2):   # `Environment: KEY=val`: the value is masked, the block still opens
                out.append(pad + m.group(1) + ': ' + _mask_pair(m.group(2), sep))
            else:
                out.append(line)
    return '\n'.join(out)


def _is_field_label(body):
    label, found, _ = body.partition(':')
    return bool(found) and label in _FIELD_LABELS


def _command_words(target):
    # the platform picks the grammar, never the text: on nt backslashes stay literal
    # (posix=False keeps the quote chars, stripped below); same shape as evidence._split
    try:
        words = shlex.split(target, posix=(os.name != 'nt'))
    except ValueError:                        # unbalanced quotes: today's answer
        words = target.split()
    if os.name == 'nt':                       # non-POSIX keeps the quote chars
        words = [w[1:-1] if len(w) > 1 and w[0] == w[-1] and w[0] in '"\'' else w
                 for w in words]
    return words


def _forget_status(cfgdir=None):
    """A mutation changes what `list` answers, so the cached answer is dropped."""
    _status_cache.pop(_c.resolve_config_dir(cfgdir), None)


def mcp_cli(args, cfgdir=None, timeout=60):
    """`<cli> mcp <args>` against ONE home, no TUI. (ok, output).

    The GUI's counterpart to _mcp_run — same account addressing, without the
    progress screen a request thread cannot draw. The binary comes from the
    home: `codex mcp` takes the same four verbs (`list`, `get`, `add`,
    `remove`), so the subcommand vocabulary is shared and only the executable
    differs. Claude Code's still resolves through the by-value `get_claude_exe`
    this module imports, because that is the name the tests stub — see
    `get_mcp_status` above for what bypassing it cost.
    """
    from . import harnesses as _h
    from . import proc
    d = _h.of(cfgdir)
    exe = get_claude_exe() if d['id'] == _h.DEFAULT else _h.exe(d['id'])
    if not exe:
        return False, '%s not found' % d['exe_names'][0]
    r = proc.run([exe, 'mcp', *args], env=_c.account_env(cfgdir), timeout=timeout)
    _forget_status(cfgdir)   # after the run, so a poll during it cannot refill the old list
    if r is None:
        return False, 'could not run %s' % d['label']
    return r.returncode == 0, ((r.stdout or '') + (r.stderr or '')).strip()


def _mcp_run(args, label, crumbs=('ARCHEUS', 'MCP'), cfgdir=None):
    """Run `claude mcp <args>` with progress. Returns (stdout, cancelled)."""
    claude = get_claude_exe()
    if not claude:
        return None, False
    # server names come from a project's .mcp.json, and a .cmd shim reads them as cmd text
    from .proc import _CMD_REFUSED, _cmd_unsafe
    if _cmd_unsafe([claude, 'mcp', *args]):
        flash(_CMD_REFUSED, ok=False, secs=3)
        return None, False
    try:
        return run_with_progress([claude, 'mcp', *args], crumbs, label, timeout=60,
                                 env=_c.account_env(cfgdir))
    finally:
        _forget_status(cfgdir)


def _list_servers(cfgdir=None):
    """Parsed server rows: [(name, status, raw_line)]."""
    rows = []
    for name, status in get_mcp_status(cfgdir):
        rows.append((name, status))
    return rows


def mcp_manager_menu():
    """Full MCP management: list / add / remove / detail via `claude mcp`."""
    if not get_claude_exe():
        _cls()
        print("\n  claude.exe not found — cannot manage MCP servers.\n")
        pause("  Press Enter...")
        return

    while True:
        servers = _list_servers()
        items = []
        for name, status in servers:
            icon = _status_icon(status)
            items.append((f"{icon}  {name}", f'srv:{name}'))
        if not servers:
            items.append((f"{_c.C_DIM}(no MCP servers configured){_c.C_RESET}", None))
        items += [(f"{'─' * W}", None),
                  ('＋  Add MCP server', '__add__'),
                  ('↻  Re-check status', '__refresh__'),
                  ('📝  Global CLAUDE.md / tool docs', '__docs__')]

        sel = menu(items, "MCP SERVERS")
        if not sel:
            return
        if sel == '__refresh__':
            global mcp_servers, _mcp_ready, _mcp_error
            mcp_servers = get_mcp_status(refresh=True)
            _mcp_ready = True
            _mcp_error = False
            flash("Status refreshed")
        elif sel == '__docs__':
            global_claude_md_menu()
        elif sel == '__add__':
            _mcp_add_flow()
        elif sel.startswith('srv:'):
            _mcp_detail(sel[4:])


def _mcp_add_flow():
    name = text_input("MCP server name:")
    if not name:
        return
    if name.startswith('-'):
        flash("A server name cannot start with -", ok=False, secs=1.4)
        return
    transport = menu([(t, t) for t in MCP_TRANSPORTS], "TRANSPORT")
    if transport is None:
        return
    if transport == 'stdio':
        target = text_input("Command to run (e.g. npx my-mcp-server):")
    else:
        target = text_input(f"Server URL ({transport}):")
    if not target:
        return
    scope = menu([(s, s) for s in MCP_SCOPES], "SCOPE")
    if scope is None:
        return

    args = ['add', '-s', scope, '-t', transport, name]
    if transport == 'stdio':
        # split command into the bare program + args after `--`
        args += ['--', *_command_words(target)]
    else:
        args += fence_operands([target])

    out, cancelled = _mcp_add_with_extras(args, transport, name)
    if cancelled:
        flash("Cancelled", ok=False)
        return
    flash(f"Added {name}" if out is not None else "Add failed",
          ok=out is not None, secs=1.4)


def _mcp_add_with_extras(args, transport, name):
    # optional env vars / headers via line-list temp prompts
    extra = []
    if transport == 'stdio':
        env = text_input("Env vars KEY=VAL (space-separated, blank = none):")
        if env is None:
            return None, True
        for kv in env.split():
            if kv.startswith('-'):
                flash("An env var cannot start with -", ok=False, secs=1.4)
                return None, False
            extra += ['-e', kv]
    else:
        hdr = text_input("Header 'Name: value' (blank = none):")
        if hdr is None:
            return None, True
        if hdr.startswith('-'):
            flash("A header cannot start with -", ok=False, secs=1.4)
            return None, False
        if hdr:
            extra += ['-H', hdr]
    # insert extras before the trailing target/command
    final = args[:3] + extra + args[3:]
    return _mcp_run(final, f"Adding MCP server {name}...")


def _mcp_detail(name):
    if name.startswith('-'):
        flash("A server name cannot start with -", ok=False, secs=1.4)
        return
    out, _ = _mcp_run(['get', name], f"Loading {name}...")
    lines = (redact(mask_detail(out or '')) or 'no details').splitlines() or ['(empty)']
    while True:
        key = pager(('ARCHEUS', 'MCP', name), lines,
                    hint="d remove   t tool docs", extra_keys=('d', 't'))
        if key == 'd':
            scope = menu([(s, s) for s in MCP_SCOPES], f"REMOVE {name} — scope")
            if scope and confirm(f"Remove MCP server '{name}' ({scope})?", danger=True):
                res, cancelled = _mcp_run(['remove', name, '-s', scope], f"Removing {name}...")
                if cancelled:
                    flash("Removal cancelled", secs=1.2)
                    continue
                if res is None:
                    flash(f"Remove failed {name}", ok=False, secs=1.4)
                    continue
                flash(f"Removed {name}", secs=1.2)
                return
        elif key == 't':
            doc = analyze_mcp_tools(name)
            if doc:
                pager(('ARCHEUS', 'MCP', name, 'TOOLS'), doc.splitlines())
            else:
                flash("No tool docs (MCP may need auth)", ok=False, secs=1.4)
        else:
            return


def mcp_status_line():
    ensure_mcp_background()
    if _mcp_error:
        return f'  {_c.C_WARN}MCP: unavailable{_c.C_RESET}'
    if not _mcp_ready:
        return f'  {_c.C_DIM}MCP: checking...{_c.C_RESET}'
    connected = [name for name, status in mcp_servers if status == 'ok']
    if not connected:
        return ''
    servers = '   '.join(f'{_c.C_OK}✔{_c.C_RESET} {n}' for n in connected)
    return f'  {_c.C_DIM}MCP:{_c.C_RESET} {servers}'
