"""What no event, checkpoint, brief or hand-off artifact may carry
(p11-design-gate §19; p12-design-gate D6): one pattern list, shared by every
writer of text that leaves a process."""

import array
import bisect
import re
import unicodedata

from archeus.core.domain.ids import TOKEN_PREFIXES

# redact() is for free text. A JSON document goes through redact_json, which
# redacts the parsed strings and so can never cut a quote or an escape. Every
# pattern stays linear: a start is anchored or has a bounded prefix, and each
# repeat has one way to match. A PEM runs to its END line, or to the end of the
# text when it has none, whatever the key's lines carry (a Read tool's arrows, a
# docker prefix, `> `) and however long it is: a bound would leave the rest of an
# oversized key in the text, so the scan fails closed instead. A key cut over
# several strings (stream lines, JSON values) is followed by scrub. Not caught by
# any pattern: a marker obfuscated on purpose (zero-width characters, Unicode
# hyphens, a `\u002d` spelled out), a key body that lost its marker, or a token or
# marker cut in two by the string boundary itself (`"sk-ABCD"`, `"EFGHIJKL"`): each
# string is scrubbed alone, so no piece of it is carried to the next.
_MARK = r'(?<!-)-{4,}(?i:(%s)\s+(?:[A-Z0-9]+\s+){0,4}PRIVATE\s+KEY)-*'
_PEM_END = _MARK % 'END'
_PEM_END_AT = re.compile(_PEM_END)
_PEM_MARK = re.compile(_MARK % 'BEGIN|END')
_PEM = _MARK % 'BEGIN' + r'[\s\S]*?(?:%s|\Z)' % _PEM_END
# What may stand before a token: a character that cannot continue it, or the
# `n` or `t` of a literal backslash-n or backslash-t, which a string escaped
# twice has in place of a newline or a tab.
_EDGE = r'(?:(?<![A-Za-z0-9_\-])|(?<=\\[nrt]))'
_QUOTE = r'''(?:\\*["'])?'''

# The minted token prefixes come from ids, so a new credential kind cannot be
# left out. A bare 40-character AWS secret has no marker, so only the keyed form
# is caught.
_PARTS = (
    r'(?:%s)_[A-Za-z0-9_\-]{8,}' % '|'.join(TOKEN_PREFIXES.values()),
    r'sk-[A-Za-z0-9_\-]{8,}', r'(?i:sk-ant)-[A-Za-z0-9_\-]{8,}',
    # a 24-character body keeps prose such as `xai-based` out of the redaction
    _EDGE + r'(?:xai|pplx|pypi)-[A-Za-z0-9_\-]{24,}',
    # minimum bodies from the real formats: a Google access token runs past 100 characters,
    # a SendGrid key is SG. + 22 + . + 43, a Telegram bot token is its id, `:` and 35 characters
    _EDGE + r'ya29\.[A-Za-z0-9_\-]{30,}',
    _EDGE + r'SG\.[A-Za-z0-9_\-]{22,}\.[A-Za-z0-9_\-]{43,}',
    _EDGE + r'\d{8,}:[A-Za-z0-9_\-]{35,}',
    r'(?:gsk|sk_live|sk_test|rk_live|npm)_[A-Za-z0-9]{16,}',
    r'(?:hf|dckr_pat|dop_v1|shpat|sbp)_[A-Za-z0-9]{8,}',
    r'gh[pousr]_[A-Za-z0-9]{8,}', r'github_pat_[A-Za-z0-9_]{8,}', r'glpat-[A-Za-z0-9_\-]{12,}',
    r'(?:AKIA|ASIA)[0-9A-Z]{12,}', r'AIza[0-9A-Za-z_\-]{30,}', r'xox[abprs]-[A-Za-z0-9\-]{8,}',
    r'(?i:bearer)\s+[A-Za-z0-9._~+/=\-]{8,}',
    r'(?i:authorization)' + _QUOTE + r'\s*[:=]\s*' + _QUOTE + r'(?i:basic)\s+[A-Za-z0-9+/=]{8,}',
    _EDGE + r'eyJ[A-Za-z0-9_\-]{4,}\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+',
    # a JWT glued to a word, or one with no signature: from the dot before its
    # payload, which is a JSON object too
    r'\.eyJ[A-Za-z0-9_\-]{4,}\.[A-Za-z0-9_\-]*',
    _PEM,
    r'(?<=://)[^\s/:@]+:[^\s/@]+(?=@)',
    r'(?<=://)[^\s/:@]{8,}(?=@)',
    # T-1089: `-u app:app` (a docker uid:gid) and `-u host:/path` (rsync) are not a password
    r'(?:(?<!\S)|(?<=\\[nrt]))(?:-u|--user)[\s=]*' + _QUOTE + r'''(?P<user>[A-Za-z_][^\s:"'\\]*):'''
    r'''(?![/~])(?!(?P=user)(?![^\s"'\\]))[^\s"'\\]+''',
    r'(?P<keep>(?i:aws_secret_access_key)' + _QUOTE + r'\s*[=:]\s*' + _QUOTE + r')[^\s"\'\\]+',
)
# T-1089 (owner item 100): a value named as a secret, by an assignment, a header or a long
# flag; the name stays. Only the name is anchored, so `PGPASSWORD`, `MYSQL_PWD` and
# `X-Auth-Token` keep their prefix as text; a bare `pass` or `pwd` needs a separator (not
# `bypass`, `OLDPWD`). A value that starts with `-` is left to the PEM rule; one already
# `[redacted]` is not matched again. Every rule is tried behind one class of first
# characters and then a class of second ones, so most positions cost two set tests: as
# alternatives of their own the rules took the time per MB up by half.
_SEP = _QUOTE + r'[ \t]*[=:][ \t]*' + _QUOTE
# a value its separator opened with a quote runs to the closing quote, spaces and escaped
# quotes included; a value after `=` or `:` may start with any punctuation but `-` (the PEM
# rule's dashes), so `password=;x` and `token=<x>` are masked. A flag's value after a space
# keeps the stricter start: `--with-token < t.txt` is a redirect, not a token
_VALUE = (r'''(?!\[redacted)(?:(?<=")(?:\\.|[^"\\\r\n])+|(?<=')(?:\\.|[^'\\\r\n])+'''
          r'''|(?!-)[^\s"'\\]+)''')
_FLAG_VALUE = (r'''(?!\[redacted)(?:"(?:\\.|[^"\\\r\n])*"?|'[^'\\\r\n]*'?'''
               r'''|(?![\-=:<>|&;])[^\s"'\\]+)''')
_HEADER = _QUOTE + r'[ \t]*[:=][ \t]*' + _QUOTE
_HEADER_VALUE = r'''[A-Za-z][\w.\-]*(?:[ \t]+|=)[^\r\n"'\\]+'''
# (first character, second character, the rest of the name, the value)
_KEYED = (
    ('[Pp]', '[Aa]', r'(?i:ss(?:word|wd|phrase|code))' + _SEP, _VALUE),
    ('[Pp]', '[Rr]', r'(?i:ivate)[_\-]?(?i:key)' + _SEP, _VALUE),
    ('[Tt]', '[Oo]', r'(?i:ken)' + _SEP, _VALUE),
    ('[Ss]', '[Ee]', r'(?i:cret)(?:[_\-]?(?i:key))?' + _SEP, _VALUE),
    ('[Cc]', '[Rr]', r'(?i:edentials?)' + _SEP, _VALUE),
    ('[Aa]', '[Pp]', r'(?i:i)[_\-]?(?i:key)' + _SEP, _VALUE),
    ('[Aa]', '[Cc]', r'(?i:cess)[_\-]?(?i:key)' + _SEP, _VALUE),
    ('[_.\\-]', '[Pp]', r'(?i:ass|wd)' + _SEP, _VALUE),
    ('-', '-', r'(?<!\S--)[A-Za-z0-9\-]*?(?i:pass(?:word|wd|phrase)?|token|secret|api-?key)[ \t]+', _FLAG_VALUE),
    ('[Aa]', '[Uu]', r'(?i:thorization)' + _HEADER, _HEADER_VALUE),
    ('[Cc]', '[Oo]', r'(?i:okie)' + _HEADER, _HEADER_VALUE),
    # a URL query's `key` only: a bare key is a field name in JSON and task data
    ('[Kk]', '[Ee]', r'(?i:y)(?<=[?&](?i:key))' + _SEP, _VALUE),
    # a name ending in Key (AccountKey, SharedKey, MASTER_KEY) and not a bare word: the
    # letter before the K is the lookbehind, exact case, so `hotkey:` and `monkey=` stay
    ('[a-z_]K', '[Ee]', r'[Yy]' + _SEP, _VALUE),
)
_PARTS += ('[PpTtSsAaCcKk_.\\-](?:%s)' % '|'.join(
    '%s(?<=%s.)%s(?P<v%d>%s)' % (second, first, rest, i, value)
    for i, (first, second, rest, value) in enumerate(_KEYED)),)
# `pwd` alone is a secret name only as a JSON key or an assignment, and a path value
# (`PWD=/home/app`, the shell's working directory) is not one
_PARTS += (_EDGE + r'(?i:pwd)' + _SEP + r'(?![/\\])(?P<v%d>%s)' % (len(_KEYED), _VALUE),)
# a bare `pin` only as an assignment, and not inside a word (`spin=`, `pinned:`)
_PARTS += (r'(?<![A-Za-z0-9])(?i:pin)' + _SEP + r'(?P<v%d>%s)' % (len(_KEYED) + 1, _VALUE),)
SECRET = re.compile('|'.join(_PARTS))

# A short flag is a password only for the command it belongs to (`-p` is a port for
# docker run, a parent dir for mkdir), so these rules read back to the command word, at
# most 200 characters on the same line. They run before SECRET, which still scans the
# command and the flags they keep.
_SCOPED = re.compile(
    r'(?:(?:sshpass|(?:az|docker|podman|nerdctl)[ \t]+login)(?=\s)[^\n;&|]{0,200}?[ \t]-p[ \t]+'
    r'|redis-cli(?=\s)[^\n;&|]{0,200}?[ \t]-a[ \t]+'
    r'|(?:mysql|mysqldump|mysqladmin|mariadb)(?=\s)[^\n;&|]{0,200}?[ \t]-p' + _QUOTE
    + r'|aws[ \t]+configure[ \t]+set[ \t]+[\w.\-]{0,64}?(?i:secret|token|password)[\w.\-]{0,64}[ \t]+)'
    r'''(?P<v0>(?![\-\s])[^\s"'\\]+|'[^'\n]*'|"[^"\n]*")'''
    r'|echo[ \t]+(?:-[A-Za-z]+[ \t]+)?' + _QUOTE + r'''(?P<v1>[^\s"'\\|]+)'''
    r'(?=' + _QUOTE + r'[ \t]*\|[^\n|]{0,200}--password-stdin)')
_WORD = re.compile(r'[\w.\-]')


def _mask(m):
    g = m.lastgroup
    if g is not None and g[0] == 'v':
        return m.string[m.start():m.start(g)] + '[redacted]'
    return (g == 'keep' and m[g] or '') + '[redacted]'


def _scoped(m):
    if m.start() and _WORD.match(m.string, m.start() - 1):
        return m[0]
    return _mask(m)


_DASHES = frozenset('‐‑‒–—―−')
_QUOTES = {'“': '"', '”': '"', '„': '"', '‟': '"'}


def _fold_char(text, i, quotes):
    c = text[i]
    if c in _DASHES:
        return '-'
    # quotes='flag': a curly quote is folded only where a mysql `-p` flag opens its value; the
    # value rules see it as an ordinary character elsewhere (`-pabc”!def` masks whole), and
    # folding it there would split the token. quotes=True folds all of them (residue pass).
    # The `-p` test reads a dash look-alike as `-`, the same as the copy the rules run on.
    if c in _QUOTES and quotes:
        prev = ''.join(_fold_char(text, j, False) for j in range(max(i - 2, 0), i))
        if quotes is True or prev == '-p':
            return _QUOTES[c]
    return unicodedata.normalize('NFKC', c)


def _folded(text, quotes=False):
    """(the NFKC copy of *text* with dash look-alikes as '-' and curly double quotes as '"'
    (see _fold_char), the index in *text* of the character each copy character came from), or
    None when the copy would equal *text*: a full-width equals sign is then matched as `=`,
    an en dash as `-`."""
    if text.isascii():
        return None
    # ASCII folds to itself, and the indexes go in an array: a list of ints cost 80 bytes
    # a character, gigabytes for one large file
    parts = [c if c < '\x80' else _fold_char(text, i, quotes) for i, c in enumerate(text)]
    norm = ''.join(parts)
    if norm == text:
        return None
    return norm, array.array('I', (i for i, p in enumerate(parts) for _ in p))


def _splice(text, norm, at, rx=SECRET):
    """*rx* over *norm*, the folded copy of *text*. Each match is written from the original
    characters it covers, its kept name too, and the rest of *text* stays as it was."""
    def orig(i):
        return at[i] if i < len(at) else len(text)
    out, last = [], 0
    for m in rx.finditer(norm):
        if rx is _SCOPED and m.start() and _WORD.match(norm, m.start() - 1):
            continue
        g = m.lastgroup
        if g is not None and g[0] == 'v':
            kept = m.start(g)
        elif g == 'keep':
            kept = m.end(g)
        else:
            kept = m.start()
        out.append(text[last:orig(m.start())])
        out.append(text[orig(m.start()):orig(kept)] + '[redacted]')
        last = at[m.end() - 1] + 1
    out.append(text[last:])
    return ''.join(out)


def _scoped_pass(text):
    # every scoped rule needs one of these, and a scan per string is a fifth of the time per MB;
    # the gate reads the folded copy, so a full-width or en-dash `-p` still passes it
    folded = _folded(text, quotes='flag')
    norm = text if folded is None else folded[0]
    if not any(g in norm for g in (' -p', ' -a', '\t-', 'configure', '-stdin')):
        return text
    if folded is None:
        return _SCOPED.sub(_scoped, text)
    return _splice(text, *folded, rx=_SCOPED)


# What a mask leaves behind: the rest of a token or shell word glued to a `[redacted]`
# (`'a\'b'c` masks `'a\'`, leaving `b'c`), or a mysql `-p"..."` value past its first space.
# It only removes text after a mask, so a secret that is masked stays masked. Only token
# characters glue on: a `/`, `.` or `@` after a mask is the text around it.
_RESIDUE = re.compile(
    r'''\[redacted\]['"]?(?=[\w\-+=~]|\\[^\sntr])(?:\\[^\sntr]|[\w\-+=~])'''
    r'''(?:\\[^\sntr]|[\w\-+=~]|'[^'\n]*'|"[^"\n]*")*'?'''
    r'''|(?<=-p["'])\[redacted\][^"'\n]+''')


# A token cut by a line break (a hard wrap, CRLF, a continuation indent) is one secret:
# the break is taken out of a copy, the copy is matched, and each match that a break
# splits is masked in the text whole, break included. Only such a match changes text.
# A break joins only short token runs on both sides (a token's halves are short; a
# long line of base characters is text, and a secret does not run through it).
_RUN = 200
# The base64 and JWT alphabets too: a `+`, `/`, `=` or `.` is a token character where a
# wrap cuts it, so a run of those is one token, not a break between two runs.
_JOIN = r'\w\-+/=.:'
_TOKEN_RUN = re.compile('[%s]*' % _JOIN)
# The fragment after a break starts with a token character, dashes allowed before it (a
# base64url line may start with `-` or `--`; four dashes are a PEM marker, not a tail); a
# `- ` bullet on the next line is not a token's tail. A key's separator (`password=`,
# `token:`, `"token":`) may end the line too, the value (maybe quoted) starting the next.
_WRAP = re.compile(r'(?:(?<=[%s:])|(?<=[%s:][ \t])|(?<=[=:])[ \t]+)\r?\n[ \t]*'
                   r'(?=["\']?(?:[=:]|(?!-{4})-*[\w+/.][%s]{0,%d}(?![%s])))'
                   % (_JOIN, _JOIN, _JOIN, _RUN - 1, _JOIN))


def _run_before(text, i):
    return _TOKEN_RUN.match(text[max(0, i - _RUN):i][::-1]).end()


def _run_after(text, i):
    return _TOKEN_RUN.match(text, i, i + _RUN).end() - i


# A break is worth the joined copy only where a secret could be: a digit or `-` in its
# token halves, or a secret name or a token head on the same line (`password: abc`,
# `ghp_`, `AKIA`). Ordinary prose and code, whose breaks fail both, skip the copy.
_NEAR = re.compile(r'(?i)pass|pwd|token|secret|key|auth|cred|cookie|bearer|\bsk[-_]|xai-|pplx-|'
                   r'pypi-|gh[pousr]_|github_pat|glpat|gsk_|npm_|hf_|dckr|dop_v1|shpat|sbp_|'
                   r'akia|asia|aiza|eyj|xox|ya29|sg\.')


# The same hints as a text-wide gate, as plain substrings: one lower() and `in` per word
# costs a few ms per MB, where the regex above costs a quarter second.
_HINT_WORDS = ('pass', 'pwd', 'token', 'secret', 'key', 'auth', 'cred', 'cookie', 'bearer',
               'sk-', 'sk_', 'xai-', 'pplx-', 'pypi-', 'gh', 'github_pat', 'glpat', 'gsk_',
               'npm_', 'hf_', 'dckr', 'dop_v1', 'shpat', 'sbp_', 'akia', 'asia', 'aiza', 'eyj',
               'xox', 'ya29', 'sg.')
_DIGIT_OR_DASH = re.compile(r'[0-9\-]')


def _hinted(text):
    if _DIGIT_OR_DASH.search(text) is not None:
        return True
    low = text.lower()
    return any(w in low for w in _HINT_WORDS)


# A token cut into several pieces is judged as one run: a chain is the breaks whose pieces
# are token characters only, so its pieces are one token, and the chain joins or stays
# whole. A chain is bounded by its joined length, not by its break count: a token cut into
# 10 or 12 lines is still one token (a break cap split it and leaked its tail). The
# patterns have no finite maximum (`{8,}` runs), so _CHAIN_MAX is a ceiling: a token longer
# than it is joined in chunks. It also keeps a long run of token-only lines (a base64 blob)
# from becoming one joined copy. The plain lines after a keyword are masked up to this cap
# too: over-masking is the cheaper error (owner question Q44); a lower cap leaks the tail of
# a long wrapped token.
_CHAIN_MAX = 4000


def _may_join(text, chain):
    first, last = chain[0].start(), chain[-1].end()
    head = text[first - _run_before(text, first):first]
    tail = text[last:last + _run_after(text, last)]
    pieces = ''.join(text[a.end():b.start()] for a, b in zip(chain, chain[1:]))
    if any(c.isdigit() or c == '-' for c in head + pieces + tail):
        return True
    line = text[max(text.rfind('\n', 0, first) + 1, first - 300):first] + pieces + tail
    return _NEAR.search(line) is not None


def _chains(text):
    chains = []
    for b in _WRAP.finditer(text):
        if _run_before(text, b.start()) >= _RUN:
            continue
        if (chains and b.start() - chains[-1][0].start() < _CHAIN_MAX
                and _run_before(text, b.start()) == b.start() - chains[-1][-1].end()):
            chains[-1].append(b)
        else:
            chains.append([b])
    return chains


# A break right after a separator splits a key from its value: the first token of the next
# line is the value (owner Q116, fyq1287), whatever it is, unless that line is another key
# (`name=`, `name:`, `export NAME=`) without a digit. A digit always marks a value (`ab=cd9`).
# Blank lines and `#` headings never reach here: _WRAP needs a token character to start.
_KEY_LINE = re.compile(r'(?:export[ \t]+)?["\']?[^\W\d][\w.\-]*["\']?[ \t]*[=:][ \t]*[^\s=]')
# The value is the whole run up to whitespace: `abc:x#1` has a digit past its `#`.
_VALUE_TOKEN = re.compile(r'\S+')


def _is_wrapped_value(text, at):
    m = _VALUE_TOKEN.match(text, at)
    if m is None:
        return False
    if any(c.isdigit() for c in m.group()):
        return True
    return _KEY_LINE.match(text, at) is None


def _mask_wrapped(text):
    if '\n' not in text and '\r' not in text:
        return text
    # the gate and the search read the NFKC copy, so `ＰＡＳＳＷＯＲＤ=` (full width) arms it;
    # each span is mapped back to the original characters it covers
    folded = _folded(text)
    work = text if folded is None else folded[0]
    if not _hinted(work):
        return text
    spans = _wrapped_spans(work)
    if folded is not None:
        at = folded[1]
        spans = [(at[a], at[b - 1] + 1) for a, b in spans]
    parts, pos = [], 0
    for a, b in spans:
        parts += text[pos:a], '[redacted]'
        pos = b
    return ''.join(parts) + text[pos:]


def _wrapped_spans(text):
    breaks = [b for chain in _chains(text) if _may_join(text, chain) for b in chain]
    if not breaks:
        return []
    spans = _joined_spans(text, breaks)
    if not spans:
        return spans
    # A match over a break can take in the name that opens the next line (`secret:`), whose
    # own value then matches nothing. So the lines that name a secret are also read unjoined
    # from the line before: what either reading masks is masked.
    raw = sorted(((m.start(), _end(text, m), m.lastgroup) for rx in (SECRET, _SCOPED)
                  for m in rx.finditer(text)), key=lambda x: x[:2])
    names = [start for start, _e, group in raw if group is not None]
    apart = [b for b in breaks if not _named_on_line(text, b.end(), names)]
    if 0 < len(apart) < len(breaks):
        spans += _joined_spans(text, apart)
    return _widened(text, sorted(spans), raw)


def _named_on_line(text, at, names):
    i = bisect.bisect_left(names, at)
    return i < len(names) and '\n' not in text[at:names[i]]


_MARKS = frozenset('"\'') | frozenset(_QUOTES)


def _end(text, m):
    """The end of *m*; of a scoped password that opened with a quote, its closing one."""
    end = m.end()
    if m.re is _SCOPED and not _MARKS.isdisjoint(text[m.start(m.lastgroup) - 1:][:2]):
        while end < len(text) and text[end] not in _MARKS and text[end] != '\n':
            end += 1
    return end


def _joined_spans(text, breaks):
    starts, ends, jpos, cum = [b.start() for b in breaks], [b.end() for b in breaks], [], [0]
    for b in breaks:
        jpos.append(b.start() - cum[-1])
        cum.append(cum[-1] + b.end() - b.start())

    def orig(j):
        return j + cum[bisect.bisect_right(jpos, j)]

    joined = ''.join(text[a:b] for a, b in zip([0] + [b.end() for b in breaks],
                                                [b.start() for b in breaks] + [len(text)]))
    spans = []

    def add(m, base=0):
        g = m.lastgroup
        kept = orig(base + (m.start(g) if g is not None and g[0] == 'v'
                            else m.end(g) if g == 'keep' else m.start()))
        end = orig(base + m.end() - 1) + 1
        i = bisect.bisect_left(starts, orig(base + m.start()))
        # a break right before the value is a line end, not a split, unless the value starts the next line
        while (i < len(starts) and starts[i] < end and ends[i] == kept
               and not _is_wrapped_value(text, kept)):
            i += 1
        if i < len(starts) and starts[i] < end:
            spans.append((kept, end))

    for m in SECRET.finditer(joined):
        add(m)
    # a token may open any line, and glued to the line before it is not seen as one: each
    # line is also read on its own (a slice, for what may not stand before a token)
    for at in jpos:
        m = SECRET.match(joined[at:at + _CHAIN_MAX])
        if m is not None:
            add(m, at)
    return spans


# How far around the end of a masked span the start of another secret is looked for: more
# than the longest name or key header before the end, and the shortest token after it.
_BEFORE_END, _AFTER_END = 64, 128
_OVER_LINES = re.compile(r'(?i)bearer|-----BEGIN')
# A last line that names nothing: the tail of a wrapped value, ending in a digit.
_BARE_WORD = re.compile(r'[A-Za-z0-9]*[0-9]')


def _widened(text, spans, raw):
    """*spans* merged, each run on to the end of any secret that the lines as they stand
    hold across its end: one of *raw* (start, end), or one whose name another match took
    for its value (`--token pwd: x`)."""
    out, i, k = [], 0, 0
    while i < len(spans):
        a, b = spans[i]
        while True:
            before = b
            while i < len(spans) and spans[i][0] < b:
                b = max(b, spans[i][1])
                i += 1
            while k < len(raw) and raw[k][0] < b:
                b = max(b, raw[k][1])
                k += 1
            if b == before:
                b = _past_names(text, a, b)
                if b == before:
                    break
        out.append((a, b))
    return out


def _past_names(text, a, b):
    at = max(a, b - _BEFORE_END)
    # only a PEM block and `Bearer` run over a line end, so only the span's last line counts
    if _OVER_LINES.search(text, at, b) is None:
        at = max(at, text.rfind('\n', at, b) + 1)
        after = text[b:b + 1]
        if after in ('', '\r', '\n') or after.isspace() and _BARE_WORD.fullmatch(text, at, b):
            return b
    for rx in (SECRET, _SCOPED):
        look = at
        while (m := rx.search(text, look, b + _AFTER_END)) is not None and m.start() < b:
            # the search saw a cut text: the match itself is read to its end
            m = rx.match(text, m.start()) or m
            b = max(b, _end(text, m))
            look = max(m.start() + 1, b - _BEFORE_END)
    return b


def redact(text):
    if not isinstance(text, str):
        raise TypeError('redact takes text, not %s' % type(text).__name__)
    text = _mask_wrapped(text)
    text = _scoped_pass(text)
    folded = _folded(text)
    out = SECRET.sub(_mask, text) if folded is None else _splice(text, *folded)
    out = _RESIDUE.sub('[redacted]', out)
    folded = _folded(out, quotes=True)
    return out if folded is None else _splice(out, *folded, rx=_RESIDUE)


# A key's lines may come as several strings: stream lines, or JSON values. The
# state between them is the channel the open key began in (`stderr` for plain
# stream lines, `json` for JSON strings), or None. In its own stderr channel a key
# runs to its END line whatever the lines say. Anywhere else a string is masked
# while it looks like key material (a line ending in 16 base64 characters, or a
# string of nothing but base64 lines however short: the last line of a key);
# prose (three words, not a `Name: value` header) ends a key of the json channel
# and is let through in the other one. An END in the other channel leaves the key
# open: a mention there is not where the key was printed. A field name is masked
# by the first rule only, and never ends a key: a short one is a word of the
# event's own structure. A lowercase word is no short fragment either: it is an
# event's `type` or `subtype`, which every reader of the stream must still see. A
# body line followed by a few other characters (a quote, a comma, a literal `\n`)
# still counts.
_BODY = re.compile(r'[A-Za-z0-9+/=]{16}(?:\\[nrt]|[^A-Za-z0-9+/=\n]){0,4}[ \t\r]*$', re.M)
_LINE = re.compile(r'[A-Za-z0-9+/=]+')
_PROSE = re.compile(r'^(?![ \t]*[A-Za-z][A-Za-z0-9-]*:)[ \t]*\S+[ \t]+\S+[ \t]+\S', re.M)


def last_mark(text):
    """'BEGIN', 'END' or None: the last key marker in *text*."""
    folded = _folded(text)
    last = None
    for last in _PEM_MARK.finditer(text if folded is None else folded[0]):
        pass
    return last and last.group(1).upper()


def _short(text):
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    return bool(lines) and all(_LINE.fullmatch(x) and not (x.isalpha() and x.islower())
                               for x in lines)


def after(state, channel, mark, text=None):
    """The state after a string of *channel* whose last marker is *mark*. *text*
    is the string, when a marker-less one may end a json key."""
    if mark == 'BEGIN':
        return channel
    if mark == 'END':
        return None if state in (None, channel) else state
    if state is None or state == channel == 'stderr' or text is None or _BODY.search(text):
        return state
    return None if state == channel and _PROSE.search(text) else state


def scrub(text, state=None, channel='json', plain=None, name=False):
    """(*text* redacted, the state after it), *state* being the one before it.
    *plain* is the text's own redaction, used when no open key masks it; *name*
    marks a field name."""
    plain = redact(text) if plain is None else plain
    if state is not None:
        m = _PEM_END_AT.search(text)
        if m is not None:
            plain = '[redacted]' + redact(text[m.end():])
        elif state == channel == 'stderr' or _BODY.search(text) or not name and _short(text):
            plain = '[redacted]'
    return plain, after(state, channel, last_mark(text), None if name else text)


_CONTAINERS = (list, tuple, set, frozenset, dict)
_KEY = object()


def _name(k, state):
    if isinstance(k, str):
        return scrub(k, state, 'json', name=True)
    return (k if k is None or isinstance(k, (int, float)) else redact(str(k))), state


def scrub_json(obj, state=None, max_depth=None):
    """(*obj* with every string and key redacted, the state after it): its strings
    and field names are one json channel, taken in document order from *state*. Only
    strings are matched, never their JSON spelling, so the structure cannot change;
    a tuple or a set comes back a list, bytes a string. Iterative, so a deep document
    costs no stack, and a container met twice (shared, or a cycle) is walked once. A
    level deeper than *max_depth* is a RecursionError."""
    root = [None]
    todo = [(obj, root, 0, None, 0)]
    seen, dicts = {}, []
    while todo:
        v, dst, k, key, depth = todo.pop()
        if max_depth is not None and depth > max_depth:
            raise RecursionError('nested over %d levels' % max_depth)
        if key is _KEY:
            dst[k], state = _name(v, state)
            continue
        if isinstance(v, (bytes, bytearray)):
            v = v.decode('utf-8', errors='replace')
        if isinstance(v, str):
            plain = None
            if isinstance(key, str):
                # a secret named by its key (`aws_secret_access_key`, `Authorization: Basic`)
                # is matched on the pair, as it reads in text
                name = redact(key)
                pair = redact('%s: %s' % (key, v))
                plain = pair[len(name) + 2:] if pair.startswith(name + ': ') else '[redacted]'
            dst[k], state = scrub(v, state, 'json', plain)
        elif isinstance(v, _CONTAINERS) and id(v) in seen:
            dst[k] = seen[id(v)]
        elif isinstance(v, dict):
            dst[k] = seen[id(v)] = new = {}
            slots = [[None, None] for _ in v]
            dicts.append((new, slots, list(v)))
            # everything under a secret name is secret: its strings take that name, as a list's do
            inner = key if isinstance(key, str) and SECRET.search(key + ': x') else None
            entries = []
            for slot, (name, x) in zip(slots, v.items()):
                entries += [(name, slot, 0, _KEY, depth + 1), (x, slot, 1, inner or name, depth + 1)]
            todo.extend(reversed(entries))
        elif isinstance(v, _CONTAINERS):
            items = list(v)
            dst[k] = seen[id(v)] = new = [None] * len(items)
            todo.extend((items[i], new, i, key, depth + 1) for i in reversed(range(len(items))))
        else:
            dst[k] = v
    for new, slots, keys in dicts:
        names = [name for name, _ in slots]
        # two keys that redact to one name must stay two fields: when that happens, every
        # key that is or holds `[redacted` takes its position, so no name can repeat
        clash = len(set(names)) < len(names)
        for i, (name, value) in enumerate(slots):
            if clash and isinstance(name, str) and (name != keys[i] or '[redacted' in name):
                name = '%s #%d' % (name, i)
            new[name] = value
    return root[0], state


def redact_json(obj):
    """*obj* with every string and key redacted, a key cut over its strings too."""
    return scrub_json(obj)[0]
