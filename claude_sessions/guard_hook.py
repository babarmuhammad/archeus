"""Claude Code PreToolUse guard — block a tool call when a field of its input
matches a regex. Shell-agnostic (runs as a Python script, not a shell snippet,
so it works whether Claude Code invokes hooks via bash, cmd, or PowerShell).

    <python> guard_hook.py <field> <regex> [message]

Exit 2 = block the tool (Claude sees the message on stderr). Stdin that carries bytes
which cannot be decoded or parsed is refused (exit 2, owner Q119). Empty stdin (or only
whitespace) and any other error → exit 0, so a misconfigured hook does not block every
tool. Used by the block-* hook templates in hooks.py.

The regex runs on the text as typed and, when that does not match, on a normalised
copy (quotes, PowerShell backticks and a .exe suffix removed), so r''m and "rm" meet
the rule for rm. Ceiling: a command held in a variable ($c, %c%) or built at run
time is not read; the rm-rf rule denies -EncodedCommand because its text is unreadable.
"""

import sys
import json
import re

# Claude Code captures our streams as pipes, so CPython picks the locale
# codepage (cp1252 on Windows). Without this, one non-ASCII character in the
# user's own block message raised on the write below, escaped past `return 2`,
# and the fail-safe at the bottom converted a BLOCK into a silent ALLOW.
# Guarded: `sys.stdout` is None in a windowed process (pythonw with no
# console). A hook must degrade to plain output, never die at import.
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except (AttributeError, ValueError, OSError):
    pass

_QUOTES = str.maketrans('', '', '"\'`')

# The fields each tool carries: a payload from one of these tools is only read by
# the hook whose field it carries (a shared entry runs one hook per field).
# Grep reads files by its path and by its glob, so both are guarded.
_FIELD_OF_TOOL = {'Bash': ('command',), 'PowerShell': ('command',), 'Read': ('file_path',),
                  'Write': ('file_path',), 'Edit': ('file_path',), 'MultiEdit': ('file_path',),
                  'Grep': ('path', 'glob')}


def _flat(value):
    # str(list) puts ", " between items, so a multi-token pattern never matched it
    if isinstance(value, dict):
        return ' '.join(_flat(v) for v in value.values())
    if isinstance(value, list):
        return ' '.join(_flat(v) for v in value)
    return '' if value is None else str(value)


def _normalise(text):
    # no re here: tests swap the re name for a fake that only has search
    text = text.translate(_QUOTES)
    low = text.lower()
    out, i = [], 0
    j = low.find('.exe')
    while j >= 0:
        out.append(text[i:j])
        i = j + 4
        j = low.find('.exe', i)
    out.append(text[i:])
    return ''.join(out)


def main():
    if len(sys.argv) < 3:
        return 0
    field, pattern = sys.argv[1], sys.argv[2]
    msg = sys.argv[3] if len(sys.argv) > 3 else 'blocked by archeus'
    try:
        # Raw bytes: the text stream decodes in the locale codepage, and a BOM
        # from the caller breaks json.
        raw = sys.stdin.buffer.read() if hasattr(sys.stdin, 'buffer') else sys.stdin.read().encode('utf-8')
    except Exception:
        return 0
    if not raw.strip():
        return 0
    try:
        data = json.loads(raw.decode('utf-8-sig'))
    except RecursionError:
        # too deep to read is not "no input": a nested command must not slip past the rules
        _say('guard input is nested too deeply to read, refused')
        return 2
    except Exception:
        # a payload that arrived but cannot be read is refused, not allowed
        _say('guard input could not be decoded or parsed, refused')
        return 2
    tool = data.get('tool_name') if isinstance(data, dict) else None
    known = isinstance(tool, str) and tool in _FIELD_OF_TOOL
    try:
        if not isinstance(data, dict):
            val = _flat(data)
        elif not known:
            given = data.get('tool_input', {})
            val = _flat(given.get(field, '')) if isinstance(given, dict) else _flat(given)
        else:
            # a call from a known tool: fail closed when its own field is missing or not text
            if field not in _FIELD_OF_TOOL[tool]:
                return 0
            given = data.get('tool_input')
            if not (isinstance(given, dict) and isinstance(given.get(field), str)):
                # Grep's path is optional: without it the search runs over the working folder
                if tool == 'Grep' and isinstance(given, dict) and field not in given:
                    return 0
                _say('guard input has no text in %r, refused' % field)
                return 2
            val = given[field]
    except RecursionError:
        # too deep to flatten: refused for every tool, as in the json.loads path above
        _say('guard input is nested too deeply to read, refused')
        return 2
    except Exception:
        # a known tool whose input cannot be read is refused, like a missing field
        if not known:
            return 0
        _say('guard input of %s could not be read, refused' % tool)
        return 2
    try:
        hit = re.search(pattern, val)
        if not hit:
            norm = _normalise(val)
            hit = norm != val and re.search(pattern, norm)
    except Exception:
        # a broken block rule must not silently allow what it was written to stop;
        # the explanation is best effort, its failure must not undo the block
        try:
            sys.stderr.write('archeus: invalid guard pattern %r in rule %r; blocking until it is fixed\n'
                             % (pattern, msg))
        except Exception:
            pass
        return 2
    if not hit:
        return 0
    _say(msg)
    return 2


def _say(line):
    # The decision is already made; explaining it must never be able to undo it.
    try:
        sys.stderr.write('archeus: ' + line + '\n')
    except Exception:
        pass


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
