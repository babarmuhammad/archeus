"""Context Weight Audit — what Claude auto-loads at session start, in tokens.

Everything counted here is paid on EVERY message of every session for this
project (CLAUDE.md and memory files ride in the context on each turn), so this
screen is the single place to see and shrink the per-turn token floor:
CLAUDE.md (split into its machine blocks vs manual content), the global
CLAUDE.md, .claude/rules (lazy when glob-scoped), the per-project system
prompt, SessionStart hook injections, and MCP server overhead.
"""

import os
import re

from . import config as _c
from . import render
from .config import C_DIM, C_RESET, C_OK, C_WARN
from .memory import tokens_estimate
from .claude_md import _open_fence, _path_lock, block_span

MCP_TOKENS_PER_SERVER = 800     # rough: tool schemas / listing per server
BIG_ITEM_TOKENS = 1000
CLAUDE_MD_LINES_WARN = 200
GLOBAL_TOKENS_WARN = 500
SYSPROMPT_TOKENS_WARN = 500

COMPACT_HEADING = '# Compact instructions'

#: Prompt habits written for older models. Shouted words are counted from SHOUTS_WARN on:
#: one capital for the one rule that must hold is fine, a page of them ranks nothing.
SHOUTS_WARN = 3
_SHOUT_RE = re.compile(r'\b(?:IMPORTANT|CRITICAL|MUST|NEVER|ALWAYS|MANDATORY|EXTREMELY)\b')
_THINK_RE = re.compile(r'\b(?:think (?:very )?(?:hard|harder|deeply)|ultrathink|megathink)\b', re.I)
_CODE_RE = re.compile(r'^(```|~~~).*?^\1|`[^`\n]*`', re.M | re.S)


#: the user-owned fence. Every other sentinel in this codebase protects
#: archeus's output from a human editing it; this one is the reverse, and it
#: is the answer to "if I compress, do I lose what I wrote".
_KEEP_RE = re.compile(re.escape(_c._KEEP_START) + r'.*?' + re.escape(_c._KEEP_END),
                      re.S)


def keep_regions(text):
    """How many ARCHEUS:KEEP regions the text fences off."""
    return len(_KEEP_RE.findall(text or ''))


def protect_section(md_path, needle):
    """Wrap the section containing `needle` in a KEEP fence. Returns True if
    the file changed.

    Section, not line: a heading and the prose under it are one idea, and a
    fence around half of it protects half of it."""
    with _path_lock(md_path):     # read and write as one step, or a rival writer's change is lost
        return _protect_section(md_path, needle)


def _protect_section(md_path, needle):
    try:
        text = open(md_path, encoding='utf-8', newline='').read()
    except Exception:
        return False
    if not needle or needle not in text or _c._KEEP_START in text[
            max(0, text.index(needle) - 400):text.index(needle)]:
        return False
    lines = re.findall(r'[^\n]*\n|[^\n]+', text)    # \n only: splitlines also breaks on \x0c, \x85
    idx = next((i for i, l in enumerate(lines) if needle in l), -1)
    if idx < 0:
        return False

    def heading(i):
        return (lines[i].lstrip().startswith('#')
                and _open_fence(lines[:i]) is None)

    start = idx
    while start > 0 and not heading(start):
        start -= 1
    end = start + 1
    while end < len(lines) and not heading(end):
        end += 1
    eol = '\r\n' if lines[end - 1].endswith('\r\n') else '\n'
    if not lines[end - 1].endswith('\n'):
        lines[end - 1] += eol
    out = (lines[:start] + [_c._KEEP_START + eol] + lines[start:end]
           + [_c._KEEP_END + eol] + lines[end:])
    return bool(_c.write_atomic(md_path, ''.join(out)))


def split_blocks(text):
    """Split CLAUDE.md text into its sentinel machine blocks and the manual
    rest. Returns {'autogen','sessions','memory','agents','loop','manual'}
    ('' when absent).

    `agents` and `loop` were missing, so archeus's own generated tables — the
    subagent delegation table and the loop log — counted as MANUAL everywhere
    this is used: the token audit attributed them to your prose, the CLAUDE.md
    tab labelled them "yours — archeus never rewrites it unprompted", and AI
    compression was handed them to reword. See `_MACHINE_BLOCKS`.
    """
    manual = text or ''
    out = {}
    for key, (start, end) in (
            ('autogen',  (_c._AUTOGEN_START, _c._AUTOGEN_END)),
            ('sessions', (_c._SESSIONS_START, _c._SESSIONS_END)),
            ('memory',   (_c._MEMORY_START, _c._MEMORY_END)),
            ('agents',   (_c._AGENTS_START, _c._AGENTS_END)),
            ('loop',     (_c._LOOP_START, _c._LOOP_END))):
        span = block_span(manual, start, end)
        if span:
            stop = span[1] - 1 if manual[span[1] - 1:span[1]] == '\r' else span[1]
            out[key] = manual[span[0]:stop]
            manual = manual[:span[0]] + manual[stop:]
        else:
            out[key] = ''
    out['manual'] = manual
    return out


def _read(path):
    try:
        with open(path, encoding='utf-8-sig', errors='ignore') as f:
            return f.read()
    except Exception:
        return ''


def dated_habits(text):
    """Warnings for instructions that current models no longer need."""
    text = _CODE_RE.sub('', text or '')
    out, shouts = [], _SHOUT_RE.findall(text)
    if len(shouts) >= SHOUTS_WARN:
        out.append('%d words in capitals (%s): give the reason instead'
                   % (len(shouts), ', '.join(sorted(set(shouts)))))
    think = _THINK_RE.search(text)
    if think:
        out.append('"%s": set the effort level instead' % think.group(0).lower())
    return out


def _rule_is_lazy(text):
    """A rule file with paths: frontmatter only loads when Claude
    touches matching files — zero always-on cost."""
    lines = (text or '').splitlines()
    if not lines or lines[0].strip() != '---':
        return False
    body = lines[1:]
    close = next((i for i, ln in enumerate(body) if ln.strip() == '---'), None)
    if close is None:
        return False
    # `paths:` ONLY. Accepting `globs:` here is what let archeus's own
    # rule files — which wrote `globs:` — be counted as lazy while Claude
    # Code loaded every one of them into every session. The audit's whole
    # job is the always-on total, so a false lazy is the worst answer it
    # can give. Any line of the frontmatter counts, however far down it is.
    return any(re.match(r'paths\s*:', ln) for ln in body[:close])


def audit_items(project_path, proj_folder, settings=None):
    """[{'label','tokens','lazy','warnings','path'}] — one row per auto-loaded
    surface. tokens=None means unknowable statically (shown as ~?)."""
    if settings is None:
        from .config import load_settings
        settings = load_settings()
    items = []

    def add(label, tokens, path=None, lazy=False, warnings=None):
        items.append({'label': label, 'tokens': tokens, 'lazy': lazy,
                      'warnings': warnings or [], 'path': path})

    # ── project CLAUDE.md, split into blocks ──
    md_path = os.path.join(project_path, 'CLAUDE.md') if project_path else ''
    md = _read(md_path) if md_path else ''
    if md:
        blocks = split_blocks(md)
        cap = _c.sessions_cap(settings)
        manual_warn = []
        if len(md.splitlines()) > CLAUDE_MD_LINES_WARN:
            manual_warn.append(f"CLAUDE.md > {CLAUDE_MD_LINES_WARN} lines — compress it (c)")
        if COMPACT_HEADING.lower() not in md.lower():
            manual_warn.append("no '# Compact instructions' section — add one (i)")
        manual_warn += dated_habits(_KEEP_RE.sub('', blocks['manual']))
        add('CLAUDE.md · manual content',
            tokens_estimate(_KEEP_RE.sub('', blocks['manual'])),
            md_path, warnings=manual_warn)
        # what AI compression is forbidden to touch. Reported as its own line
        # because "protected" is a fact about your file you should be able to
        # SEE before you press compress, not one you find out afterwards.
        kept = _KEEP_RE.findall(blocks['manual'])
        if kept:
            add(f'CLAUDE.md · protected ({len(kept)} fenced)',
                tokens_estimate(''.join(kept)), md_path)
        if blocks['autogen']:
            add('CLAUDE.md · autogen (repos/commits)', tokens_estimate(blocks['autogen']),
                md_path)
        if blocks['sessions']:
            n_entries = sum(1 for l in blocks['sessions'].splitlines()
                            if l.strip().startswith('- '))
            w = []
            if not cap:
                w.append('session topics uncapped (cap 0)')
            elif n_entries > cap:
                w.append(f"{n_entries} session entries (cap {cap}) — prune (p)")
            add(f'CLAUDE.md · session topics ({n_entries})',
                tokens_estimate(blocks['sessions']), md_path, warnings=w)
        if blocks['memory']:
            add('CLAUDE.md · memory digest', tokens_estimate(blocks['memory']), md_path)
        # both were counted inside "manual content" until split_blocks learnt
        # them, which is the one number on this screen you cannot act on
        if blocks['agents']:
            add('CLAUDE.md · subagent table', tokens_estimate(blocks['agents']), md_path)
        if blocks['loop']:
            add('CLAUDE.md · loop log', tokens_estimate(blocks['loop']), md_path)
    else:
        add('CLAUDE.md', 0, md_path or None,
            warnings=['missing — press c in the sessions menu to scaffold'])

    # ── global CLAUDE.md (every session of EVERY project) ──
    # Per account, derived per call: `_c.global_claude_md` is bound at import to
    # whichever account was active then, so the audit silently costed the wrong
    # file — and reported nothing at all for the accounts that actually have one.
    from . import workspace as _ws
    for _acct, gpath in _ws._global_md_paths():
        g = _read(gpath)
        if not g:
            continue
        t = tokens_estimate(g)
        label = ('global ~/.claude/CLAUDE.md' if _acct == 'default'
                 else f'global CLAUDE.md ({_acct})')
        add(label, t, gpath,
            warnings=([f'> {GLOBAL_TOKENS_WARN} tok — loads in EVERY project']
                      if t > GLOBAL_TOKENS_WARN else []) + dated_habits(g))

    # ── .claude/rules/*.md ──
    rules_dir = os.path.join(project_path, '.claude', 'rules') if project_path else ''
    if rules_dir and os.path.isdir(rules_dir):
        for nm in sorted(os.listdir(rules_dir)):
            if not nm.endswith('.md'):
                continue
            txt = _read(os.path.join(rules_dir, nm))
            add(f'rule {render.clean(nm)}', tokens_estimate(txt), os.path.join(rules_dir, nm),
                lazy=_rule_is_lazy(txt), warnings=dated_habits(txt))

    # ── per-project system prompt ──
    sp = os.path.join(proj_folder, 'system-prompt.txt') if proj_folder else ''
    if sp and os.path.isfile(sp):
        prompt = _read(sp)
        t = tokens_estimate(prompt)
        add('system-prompt.txt (--append-system-prompt-file)', t, sp,
            warnings=([f'> {SYSPROMPT_TOKENS_WARN} tok'] if t > SYSPROMPT_TOKENS_WARN else [])
            + dated_habits(prompt))

    # ── SessionStart hook injections ──
    try:
        from . import hooks as hooks_mod
        for e in (hooks_mod._load().get('hooks', {}) or {}).get('SessionStart', []):
            for h in e.get('hooks', []) if isinstance(e, dict) else []:
                if not isinstance(h, dict):
                    continue
                cmd = h.get('command', '')
                # the rule TEXT, not the hook module: importing an entry point
                # runs its stdout setup in this process, which is None in a
                # windowed one — and the bare `except` below turned that into a
                # silently under-reported audit
                if 'minimalcode_hook.py' in cmd:
                    from .hookrules import MINIMAL_CODE
                    add('hook minimal-code (SessionStart)',
                        tokens_estimate(MINIMAL_CODE))
                elif 'concise_hook.py' in cmd:
                    from .hookrules import CONCISE
                    add('hook concise-output (SessionStart)',
                        tokens_estimate(CONCISE))
                elif cmd:
                    add(f'hook SessionStart: {render.clean(cmd)[:40]}', None,
                        warnings=['injection size unknown'])
    except Exception:
        add('hook SessionStart (settings unreadable)', None,
            warnings=['could not read the SessionStart hooks; their injection is not counted'])

    # ── MCP servers ──
    try:
        from . import mcp as mcp_mod
        getattr(mcp_mod, 'ensure_mcp_background', lambda: None)()
        ready = getattr(mcp_mod, '_mcp_ready', False)
        n = len(mcp_mod.mcp_servers) if ready else 0
        if not ready or getattr(mcp_mod, '_mcp_error', False):
            add('MCP servers — status unknown', None,
                warnings=['MCP check has not answered; its tool schemas are not counted'])
        elif n:
            add(f'MCP servers ({n}) — rough estimate (tool schemas)',
                n * MCP_TOKENS_PER_SERVER)
    except Exception:
        pass

    for it in items:
        if (not it['lazy'] and it['tokens'] and it['tokens'] > BIG_ITEM_TOKENS
                and not it['warnings']):
            it['warnings'].append(f'> {BIG_ITEM_TOKENS} tok on every turn')
    return items


def audit_total(items):
    """Estimated always-on tokens (lazy/unknown rows excluded)."""
    return sum(i['tokens'] for i in items if not i['lazy'] and i['tokens'])


def append_compact_section(project_path):
    """Add the default '# Compact instructions' section to CLAUDE.md (steers
    Claude Code's auto-compaction). Returns True if written."""
    md_path = os.path.join(project_path, 'CLAUDE.md')
    section = (f"\n{COMPACT_HEADING}\n\n"
               "When compacting, preserve: the current task and its state, recent "
               "code changes with file paths, test results, and decisions made. "
               "Drop: exploration dead-ends, old tool output, and resolved errors.\n")
    # read and write under the path lock, or a writer that read first overwrites
    # the other's change; the write itself is whole-file atomic
    with _path_lock(md_path):
        try:
            md = open(md_path, encoding='utf-8', newline='').read()
        except Exception:
            return False
        if not md or COMPACT_HEADING.lower() in md.lower():
            return False
        return _c.write_atomic(md_path, md + section)


def audit_screen(project_path, proj_folder, project_name):
    from .ui import wait_event, flash, confirm
    while True:
        items = audit_items(project_path, proj_folder)
        total = audit_total(items)
        frame = [render.header('ARCHEUS', project_name, 'CONTEXT WEIGHT'), '',
                 f"  {C_DIM}Estimated tokens auto-loaded on every turn of a session "
                 f"here (chars/4):{C_RESET}", '']
        for it in items:
            tok = '   ~?' if it['tokens'] is None else f"~{it['tokens']:>4}"
            tag = f"  {C_DIM}[lazy — loads on file touch]{C_RESET}" if it['lazy'] else ''
            frame.append(f"  {C_DIM if it['lazy'] else ''}{tok} tok  "
                         f"{it['label']}{C_RESET}{tag}")
            for w in it['warnings']:
                frame.append(f"             {C_WARN}▲ {w}{C_RESET}")
        frame += ['', render.hline(),
                  f"  {C_OK}total always-on ≈ {total} tok / message{C_RESET}"
                  f"  {C_DIM}(+ system prompt & tools from Claude Code itself){C_RESET}",
                  render.hline(), '',
                  render.hint_keys([('p', 'prune sessions/autogen'),
                                    ('c', 'compress CLAUDE.md (AI)'),
                                    ('i', 'add compact instructions'),
                                    ('d', 'deny rules'), ('r', 'refresh'),
                                    ('ESC', 'back')])]
        render.render_frame(frame)
        ev = wait_event()
        if ev[0] == 'esc':
            return
        if ev[0] != 'char':
            continue
        ch = ev[1]
        if ch == 'r':
            continue
        if ch == 'p':
            if confirm("Rebuild AUTOGEN + prune session topics to the configured cap?"):
                from .claude_md import prune_claude_md
                res = prune_claude_md(project_path, proj_folder)
                if res:
                    flash(f"Pruned: ~{res[0]} → ~{res[1]} tok", ok=True, secs=1.6)
                else:
                    flash("Nothing to prune (no CLAUDE.md?)", ok=False, secs=1.4)
        elif ch == 'c':
            from .claude_md import ai_compress_claude_md
            ai_compress_claude_md(project_path, proj_folder)
        elif ch == 'i':
            if append_compact_section(project_path):
                flash("Compact instructions added to CLAUDE.md", ok=True, secs=1.4)
            else:
                flash("Already present (or no CLAUDE.md)", ok=False, secs=1.4)
        elif ch == 'd':
            from .denygen import deny_rules_screen
            deny_rules_screen(project_path, project_name)
