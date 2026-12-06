"""Transcript viewing, export, and session metadata panel."""

import os
import re
import json
from datetime import datetime

from .config import C_RESET, C_DIM, C_BOLD, C_ACCENT, C_OK
from .config import open_in_editor
from archeus.core.redact import redact
from .sessions import load_name
from . import store
from . import render
from . import transcripts as _t


# ── extraction ───────────────────────────────────────────────

def _read_error(jsonl_path):
    """Why the transcript cannot be opened, or None. A missing file is not an
    error here: it reads as an empty session, as it always has."""
    try:
        with open(jsonl_path, 'rb'):
            return None
    except FileNotFoundError:
        return None
    except OSError as e:
        return str(e)


def iter_transcript(jsonl_path, *, limit=None, offset=0, max_bytes=None):
    """Conversation messages: [{'role','text','ts'}]. Text blocks only —
    tool calls, tool results, thinking blocks and API errors are dropped.

    limit/offset page over TRANSCRIPT LINES, not over the messages returned —
    most lines are tool traffic this drops, so a page of lines yields fewer
    messages than its size. `page()` is the paging-aware wrapper; use it rather
    than trying to reconstruct the next offset from len(messages)."""
    out = []
    for obj in _t.iter_json(jsonl_path, limit=limit, offset=offset,
                            max_bytes=max_bytes):
        m = _message(obj)
        if m:
            out.append(m)
    return out


def _message(obj):
    """One transcript line as {'role','text','ts'}, or None when it is not a
    conversation message at all — tool calls, tool results, thinking blocks and
    API errors are the bulk of the file and all drop out here."""
    if obj.get('isApiErrorMessage'):
        return None
    msg  = obj.get('message') or {}
    if not isinstance(msg, dict):
        return None
    role = obj.get('role') or msg.get('role', '')
    if role not in ('user', 'assistant'):
        return None
    content = obj.get('content') or msg.get('content', '')
    texts = []
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get('type') == 'text' and isinstance(block.get('text'), str):
                t = block['text'].strip()
                if t:
                    texts.append(t)
    elif isinstance(content, str) and content.strip():
        texts.append(content.strip())
    # light noise filter per block: a leading reminder must not take the prompt down with it
    texts = [t for t in texts if not t.startswith(('<', 'Caveat:'))]
    text = '\n'.join(texts)
    if not text:
        return None
    return {'role': role, 'text': text, 'ts': obj.get('timestamp', '')}


def page(jsonl_path, offset=0, limit=400):
    """One window of a transcript, plus where the next one starts.

    A session here reaches 2,787 messages and the file 100 MB; the whole thing
    used to be serialised into a single response. `next_offset` counts LINES
    consumed, so the caller never has to guess how many the filtering dropped.
    """
    limit = max(1, limit)
    lines = 0
    out, more = [], False
    for obj in _t.iter_json(jsonl_path, offset=offset):
        m = _message(obj)
        if m and len(out) == limit:
            more = True     # this line is the next page's first message: not consumed
            break
        lines += 1
        if m:
            out.append(m)
    return {'messages': out, 'offset': offset,
            'next_offset': offset + lines, 'more': more}


# ── metadata ─────────────────────────────────────────────────

def _fmt_ts(epoch):
    if not epoch:
        return '?'
    try:
        return datetime.fromtimestamp(epoch).strftime('%d %b %Y %H:%M')
    except Exception:
        return '?'


def _fmt_duration(first, last):
    if not first or not last or last <= first:
        return ''
    mins = int((last - first) / 60)
    if mins < 60:
        return f"{mins}m"
    return f"{mins // 60}h {mins % 60}m"


def metadata_lines(stats, name, sid, plain=False):
    """Session info lines for the metadata panel / export header.
    plain=True strips colors (markdown export)."""
    from .stats import estimate_cost, _sum_usage, fmt_tok
    d  = '' if plain else C_DIM
    b  = '' if plain else C_BOLD
    r  = '' if plain else C_RESET
    u  = _sum_usage(stats)
    cost, exact = estimate_cost(stats.get('usage_by_model'))
    dur = _fmt_duration(stats.get('first_ts'), stats.get('last_ts'))
    lines = [
        f"{d}Name     :{r} {b}{render.clean(name or stats.get('title') or '(unnamed)')}{r}",
        f"{d}Session  :{r} {render.clean(sid)}",
        f"{d}Model(s) :{r} {render.clean(', '.join(str(m) for m in stats.get('models') or [])) or '?'}",
        f"{d}Branch   :{r} {render.clean(stats.get('branch') or '?')}    {d}CWD:{r} {render.clean(stats.get('cwd') or '?')}",
        f"{d}Activity :{r} {_fmt_ts(stats.get('first_ts'))} → {_fmt_ts(stats.get('last_ts'))}"
        + (f"  ({dur})" if dur else ''),
        f"{d}Messages :{r} {stats.get('count', 0)}"
        + (f"    {d}API errors:{r} {stats['api_errors']}" if stats.get('api_errors') else ''),
        f"{d}Tokens   :{r} in {fmt_tok(u['in'])}  out {fmt_tok(u['out'])}"
        f"  cache-r {fmt_tok(u['cache_read'])}  cache-w {fmt_tok(u['cache_create'])}"
        f"    {d}est. cost:{r} {'~' if not exact else ''}${cost:.2f}",
    ]
    return lines


def show_metadata(proj_folder, sid, project_name):
    """Standalone metadata panel (hotkey 'i')."""
    from .stats import get_session_stats_cached
    from .ui import pager
    jsonl = store.transcript_path(proj_folder, sid)
    stats = get_session_stats_cached(jsonl)
    name  = load_name(proj_folder, sid)
    pager(('ARCHEUS', project_name, 'SESSION INFO'), metadata_lines(stats, name, sid))


# ── viewer ───────────────────────────────────────────────────

def view_transcript(proj_folder, sid, project_name, project_path):
    """Pager over the session conversation. 'i' toggles metadata header,
    'e' exports to markdown."""
    from .stats import get_session_stats_cached
    from .ui import pager, flash

    jsonl = store.transcript_path(proj_folder, sid)
    err = _read_error(jsonl)
    if err:
        flash(f"Cannot read transcript: {err}", ok=False, secs=1.6)
        return
    msgs  = iter_transcript(jsonl)
    stats = get_session_stats_cached(jsonl)
    name  = load_name(proj_folder, sid)

    width = max(40, render.content_width() - 6)
    lines = []
    marks = []   # line index of each message start → pager position counter
    for m in msgs:
        ts = ''
        if m['ts']:
            try:
                ep = datetime.fromisoformat(m['ts'].replace('Z', '+00:00')).timestamp()
                ts = f"  {C_DIM}{datetime.fromtimestamp(ep).strftime('%H:%M')}{C_RESET}"
            except Exception:
                pass
        marks.append(len(lines))
        if m['role'] == 'user':
            lines.append(f"{C_ACCENT}▸ You{C_RESET}{ts}")
        else:
            lines.append(f"{C_OK}▸ Claude{C_RESET}{ts}")
        for para in m['text'].split('\n'):
            wrapped = render.wrap(render.clean(para), width)
            lines.extend(wrapped)
        lines.append('')

    if not lines:
        lines = [f"{C_DIM}(no conversation text in this session){C_RESET}"]
        marks = []

    show_meta = False
    while True:
        header = metadata_lines(stats, name, sid) if show_meta else None
        key = pager(('ARCHEUS', project_name, 'TRANSCRIPT'),
                    lines, hint="i info   e export",
                    header_lines=header, extra_keys=('i', 'e'),
                    marks=marks, mark_label='msg')
        if key == 'i':
            show_meta = not show_meta
            continue
        if key == 'e':
            ok, msg = export_transcript(proj_folder, sid, project_path)
            flash(msg, ok=ok, secs=1.2)
            continue
        return


# ── export ───────────────────────────────────────────────────

def _slug(s):
    return re.sub(r'[^A-Za-z0-9_-]+', '-', s).strip('-')[:40] or 'session'


def export_transcript(proj_folder, sid, project_path):
    """Write the session as markdown next to the project. Returns (ok, message)."""
    from .stats import get_session_stats_cached

    jsonl = store.transcript_path(proj_folder, sid)
    err = _read_error(jsonl)
    if err:
        return False, f"Export failed: {err}"
    msgs  = iter_transcript(jsonl)
    stats = get_session_stats_cached(jsonl)
    name  = load_name(proj_folder, sid)

    title = redact(render.clean(name or stats.get('title') or sid[:8]))
    header = [f"# Claude session — {title}", '']
    header += ['- ' + redact(render.strip_ansi(l))
               for l in metadata_lines(stats, name, sid, plain=True)]
    header += ['', '---', '']

    target_dir = project_path if (project_path and os.path.isdir(project_path)
                                  and os.access(project_path, os.W_OK)) else proj_folder
    base = os.path.join(target_dir, f"claude-session-{_slug(title)}")
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    for fpath in [base + '.md', f'{base}-{stamp}.md'] + [f'{base}-{stamp}-{n}.md' for n in range(2, 100)]:
        try:
            # 'x' creates or fails: an existing export is never overwritten
            f = open(fpath, 'x', encoding='utf-8')
        except FileExistsError:
            continue
        except Exception as e:
            return False, f"Export failed: {e}"
        try:
            with f:
                f.write('\n'.join(header) + '\n')
                for m in msgs:                       # written in file order; msgs is already fully parsed
                    f.write('\n'.join([
                        f"### {'User' if m['role'] == 'user' else 'Assistant'}", '',
                        redact(render.clean_block(redact(m['text']))), '']) + '\n')
        except Exception as e:
            # redact before and after the strip: it can delete a character that
            # glues a token back together, or turn a CR into a break that hides a password
            try:
                os.remove(fpath)
            except OSError:
                pass
            return False, f"Export failed: {e}"
        break
    else:
        return False, 'Export failed: every file name is taken'
    open_in_editor(fpath)
    return True, f"Exported {os.path.basename(fpath)}"
