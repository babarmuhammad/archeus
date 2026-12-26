import logging
import os
import re
import subprocess
import time

from .config import W, get_claude_exe, open_in_editor, find_editor
from . import config as _c
from .textdecode import bomless_utf16, bomless_utf16_readings
from .ui import text_input, menu, _cls, pause, flash

_log = logging.getLogger('archeus')

#: a control character other than NUL (tab, CR, LF are not control here): only this makes a UTF-16 reading worth a look
_OTHER_CONTROL = re.compile(r'[\x01-\x08\x0b\x0c\x0e-\x1f\x7f]')
#: a reading is refused if it carries C1 controls, no-break space, zero-width or bidi marks
_UNSAFE_READING = re.compile(
    r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f ​-‏‪-‮⁠-⁤⁦-⁩﻿]')
#: a visible ASCII character (space is not one)
_ASCII_VISIBLE = re.compile(r'[!-~]')
#: longest prompt file read (bytes); a longer file is cut with a warning
_PROMPT_MAX = 1024 * 1024


def _read_prompt(path):
    with open(path, 'rb') as f:
        raw = f.read(_PROMPT_MAX + 1)
    if len(raw) > _PROMPT_MAX:
        raw = raw[:_PROMPT_MAX]
        _log.warning('system prompt %s is larger than %d bytes: only the first %d are used',
                     path, _PROMPT_MAX, _PROMPT_MAX)
    if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return raw.decode('utf-16', errors='ignore').strip()
    try:
        utf8 = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        utf8 = None
    # UTF-16 of ASCII text is valid UTF-8 with a NUL in every second byte; a stray NUL is not
    if utf8 is not None and raw.count(b'\x00') * 3 < len(raw):
        if not _OTHER_CONTROL.search(utf8):
            # no control character, or only stray NULs in ASCII text: the UTF-8 text is the prompt
            return utf8.strip()
        # BOM-less UTF-16 CJK text reads as UTF-8 with NULs and control characters: prefer a reading
        # with no control character and no visible ASCII (a real CJK prompt has none; a stray NUL in
        # ASCII text leaves letters in the UTF-16 reading, so the UTF-8 text is kept)
        clean = [r for r in bomless_utf16_readings(raw)
                 if not _UNSAFE_READING.search(r[1]) and not _ASCII_VISIBLE.search(r[1])]
        if clean:
            return max(clean, key=lambda r: r[0])[1].strip()
        return utf8.strip()
    text = bomless_utf16(raw)
    if text is not None:
        return text.strip()
    return (utf8 if utf8 is not None else raw.decode('utf-8-sig', errors='ignore')).strip()


def merged_system_prompt(sp_file, pointer, out_path):
    """Merge the project's existing system prompt (if any) with a pointer line
    and write it to out_path as ONE file, for --append-system-prompt-file: the
    flag takes one file, and the pointer must not depend on a second flag."""
    base = _read_prompt(sp_file) if sp_file and os.path.isfile(sp_file) else ''
    text = (base + '\n\n' if base else '') + pointer
    os.makedirs(os.path.dirname(out_path) or '.', exist_ok=True)
    if not _c.write_atomic(out_path, text):
        raise OSError(f'could not write {out_path}')
    return out_path


def _read_claude_md(project_path):
    """The first 3000 characters of the project's CLAUDE.md, read without
    loading the rest of a large file into memory. '' when there is none."""
    md_path = os.path.join(project_path, 'CLAUDE.md')
    if not os.path.exists(md_path):
        return ''
    try:
        with open(md_path, encoding='utf-8', errors='ignore') as f:
            return f.read(3000)
    except Exception:
        return ''


def ai_generate_system_prompt(sp_path, project_name, project_path, proj_folder):
    """Use Claude --print to generate a system prompt for this project."""
    claude_exe = get_claude_exe()
    if not claude_exe:
        _cls()
        print(f"\n  ✘ claude.exe not found — cannot generate.\n")
        pause("  Press Enter...")
        return

    claude_md = _read_claude_md(project_path)

    # Optional extra instructions
    _cls()
    print(f"\n  AI SYSTEM PROMPT  /  {project_name}\n")
    print(f"  Optional: extra instructions for generation (ENTER to skip)\n")
    print(f"  Example: 'always respond in Italian' / 'focus on build system rules'\n")
    extra = text_input("Extra instructions:", default='') or ''

    existing = ''
    if os.path.exists(sp_path):
        try:
            existing = _read_prompt(sp_path)
        except Exception as e:
            _cls()
            print(f"\n  ✘ Cannot read {sp_path}: {e}\n  Nothing was generated or changed.\n")
            pause("  Press Enter...")
            return

    # Both blocks are repo content, and the output is written to a file injected
    # before every session in this project — so fence them as data. See the note
    # above fence_untrusted in claude_md.py; the approval gate below is the
    # control that actually matters.
    from .claude_md import fence_untrusted
    context_block = ("CLAUDE.MD CONTENT:\n" + fence_untrusted(claude_md) + "\n\n"
                     if claude_md else '')
    existing_block = ("EXISTING SYSTEM PROMPT (update it, preserve good parts):\n"
                      + fence_untrusted(existing) + "\n\n" if existing else '')
    extra_block = f"ADDITIONAL INSTRUCTIONS: {extra}\n\n" if extra else ''

    prompt = (
        f"Compose the text of a system prompt for a Claude Code project named '{project_name}'.\n\n"
        f"{context_block}"
        f"{existing_block}"
        f"{extra_block}"
        f"The text is added after Claude Code's own system prompt in every session of this project.\n"
        f"Plain text (no markdown code fences). Include:\n"
        f"- What the project is and which platform it targets\n"
        f"- Key codebase rules and conventions specific to this project\n"
        f"- Behavior guidelines (how to respond, what to avoid)\n"
        f"- Any language/tone rules\n\n"
        f"Do NOT create, write, or edit any files and do not use any tools — "
        f"return the system prompt text directly as your response.\n"
        f"Output ONLY the system prompt text. No preamble, no explanation, no code fences."
    )

    from . import memory
    out = memory._claude_stdin(
        prompt, project_path or None, timeout=120,
        crumbs=('ARCHEUS', project_name, 'AI SYSTEM PROMPT'),
        label='Generating system prompt with Claude...  (15-60s)')
    if memory.last_call_cancelled:
        flash("Generation cancelled", ok=False)
        return
    content = (out or '').strip()
    if content:
        # Preview the DIFF (old → proposed) before writing — approve or reject.
        from . import diffview
        if not diffview.confirm(existing, content, f"SYSTEM PROMPT  /  {project_name}"):
            _cls()
            print(f"\n  Rejected — system prompt not written.\n")
            time.sleep(1)
            return
        if not _c.write_atomic(sp_path, content):
            _cls()
            print(f"\n  ✘ Error writing {sp_path}\n")
            pause("  Press Enter...")
            return
        try:
            diffview.record(project_path, proj_folder, 'system_prompt', existing, content)
        except Exception:
            pass
        _cls()
        print(f"\n  ✔ System prompt generated for {project_name}\n")
        print(f"  Opening in editor to review...\n")
        time.sleep(1)
        open_in_editor(sp_path)
    else:
        _cls()
        from .memory import why_failed
        print(f"\n  ✘ {why_failed('No output from Claude (timeout or empty response).')}\n")
        pause("  Press Enter...")


def edit_system_prompt(proj_folder, project_name, project_path=None):
    sp_path = os.path.join(proj_folder, 'system-prompt.txt')

    # Ask: AI generate or manual edit
    exists = os.path.exists(sp_path)
    action_items = [
        ('✦  Generate with AI' + (' (update existing)' if exists else ' (fresh)'), 'ai'),
        ('📝  Edit manually in editor', 'manual'),
    ]
    sel = menu(action_items, f"SYSTEM PROMPT  /  {project_name}")
    if not sel:
        return

    if sel == 'ai':
        if not project_path:
            project_path = ''
        ai_generate_system_prompt(sp_path, project_name, project_path, proj_folder)
        return

    # manual
    if not exists:
        if not _c.write_atomic(
                sp_path,
                f"# System prompt — {project_name}\n"
                f"# Added to Claude Code's own system prompt (--append-system-prompt-file) on every launch for this project.\n\n"):
            return
    if not open_in_editor(sp_path):
        _cls()
        print(f"\n  ✘ No editor found. Edit manually: {sp_path}\n")
        pause("  Press Enter...")
