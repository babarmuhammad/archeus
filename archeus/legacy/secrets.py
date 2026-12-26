"""What a snapshot may keep of one old file (P22-H step H2; ADR-0045 §9 C).

The only patterns are `core.redact`'s; the old settings also lose the fields
known to hold a secret, by name. A place is said as a field path or a line of
the stored copy, never with the value, its length or a hash of it."""

import json
import json.decoder
import re
import unicodedata

from ..core.redact import _NEAR, SECRET, redact, redact_json

#: the old settings' secret fields, at any depth (providers, the `_unknown` bucket)
NAMES = frozenset({'api_key', 'gateway_target_api_key', 'provider_api_key',
                   'omniroute_api_key', 'otel_headers'})
MASK = '[redacted]'
#: the newest memory graph whose records we know how to cut out
GRAPH_VERSION = 3
_WS = re.compile(r'[ \t\r\n]*')
_DECODER = json.JSONDecoder()
#: a JSON string escape, and what it stands for
_ESCAPE = re.compile(r'\\(u[0-9a-fA-F]{4}|["\\/ntr])')
_ESCAPED = {'n': '\n', 't': '\t', 'r': '\r'}


def _no_duplicates(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise KeyError('a field name is there twice')
    return out


def _parse(text):
    return json.loads(text.removeprefix('\ufeff'), object_pairs_hook=_no_duplicates)


def _spans(text):
    """({path: (start, end)} of every value, the same of every field name) in *text*,
    which parses. A path is the positions, outermost first."""
    values, names = {}, {}

    def value(i, path):
        i = start = _WS.match(text, i).end()
        if text[i] not in '{[':
            i = _DECODER.raw_decode(text, i)[1]
        else:
            opened, n = text[i], 0
            i = _WS.match(text, i + 1).end()
            while text[i] not in '}]':
                if opened == '{':
                    end = json.decoder.scanstring(text, i + 1)[1]
                    names[path + (n,)] = (i, end)
                    i = _WS.match(text, end).end() + 1          # the colon
                i = _WS.match(text, value(i, path + (n,))).end()
                if text[i] == ',':
                    i = _WS.match(text, i + 1).end()
                n += 1
            i += 1
        values[path] = (start, i)
        return i

    value(1 if text.startswith('\ufeff') else 0, ())
    return values, names


def _edits(old, new, at, path, out):
    """Where *new* (the redacted document) differs from *old*: (is a name, at, new, path)."""
    if isinstance(old, dict) and isinstance(new, dict):
        for n, ((k, v), (k2, v2)) in enumerate(zip(old.items(), new.items())):
            inner = '%s.%s' % (path, k2) if path else k2
            if k != k2:
                out.append((True, at + (n,), k2, inner))
            _edits(v, v2, at + (n,), inner, out)
    elif isinstance(old, list) and isinstance(new, list):
        for n, (v, v2) in enumerate(zip(old, new)):
            _edits(v, v2, at + (n,), '%s[%d]' % (path, n), out)
    elif isinstance(old, str) and old != new or type(old) is not type(new):
        out.append((False, at, new, path or '$'))


def _mask_named(value, settings, hidden=False):
    """*value* with whatever stands under a secret name masked, numbers too:
    `redact_json` only reads strings. Its own test says which names are secret."""
    if isinstance(value, dict):
        return {k: MASK if settings and k in NAMES and v else
                _mask_named(v, settings, hidden or bool(SECRET.search(k + ': x')))
                for k, v in value.items()}
    if isinstance(value, list):
        return [_mask_named(v, settings, hidden) for v in value]
    kept = not hidden or value is None or isinstance(value, bool) or value == ''
    return value if kept else MASK


def _clean_json(text, document, settings):
    new = _mask_named(redact_json(document), settings)
    edits = []
    _edits(document, new, (), '', edits)
    if not edits:
        return text, []
    values, names = _spans(text)
    cuts = sorted(((*(names if is_name else values)[at], value)
                   for is_name, at, value, _path in edits), reverse=True)
    for start, end, value in cuts:
        text = text[:start] + json.dumps(value) + text[end:]
    return text, [{'field': path} for *_, path in edits]


def _decoded(text):
    return _ESCAPE.sub(lambda m: chr(int(m[1][1:], 16)) if m[1][0] == 'u'
                       else _ESCAPED.get(m[1], m[1]), text)


def _holds_json(text, name):
    """A JSON or JSON-lines file, by its name or its first line: only there does a
    backslash start an escape."""
    if '.json' in name.lower():
        return True
    try:
        return isinstance(json.loads(text.removeprefix('\ufeff').lstrip().split('\n', 1)[0]), dict)
    except (ValueError, RecursionError):
        return False


def _clean_text(text, escapes):
    out = redact(text)
    # a file that does not parse may still hold JSON strings: when decoding them shows
    # more to mask than the mask already covers, it cannot be placed: not kept
    if escapes and '\\' in text and redact(_decoded(text)) != _decoded(out):
        return None, []
    if out == text:
        return text, []
    return out, [{'line': n} for n, line in enumerate(out.split('\n'), 1) if MASK in line]


def encoding(data):
    """How *data* is read. What is not UTF-8 is read one byte a character: exact both
    ways, and every pattern is ASCII."""
    try:
        data.decode('utf-8')
    except UnicodeDecodeError:
        return 'latin-1'
    return 'utf-8'


def _names_a_secret(data, text):
    """Does a file that is not UTF-8 hint at a secret, read either way? There a byte
    can pose as the end of a value, and a full-width sign goes unseen."""
    return any(_NEAR.search(unicodedata.normalize('NFKC', read)) or redact(read) != read
               for read in (text, data.decode('utf-8', 'replace')))


def clean(data, *, settings, name=''):
    """(*data* without its secrets, where they were, None), or (None, [], why) when the
    secret part cannot be told apart. Bytes with no secret come back as they are."""
    codec = encoding(data)
    text = data.decode(codec)
    if '\0' in text:
        return None, [], 'not plain text'
    if codec != 'utf-8' and _names_a_secret(data, text):
        return None, [], ('not UTF-8 and a secret-like name stands in it: where a secret '
                          'ends cannot be told')
    try:
        try:
            document = _parse(text)
        except KeyError:
            return None, [], 'a field name is there twice: its values cannot be told apart'
        except ValueError:
            if settings:
                return None, [], 'settings that do not parse: their keys cannot be told apart'
            out, where = _clean_text(text, _holds_json(text, name))
            if out is None:
                return None, [], 'a secret shows only through JSON escapes in a broken file'
        else:
            out, where = _clean_json(text, document, settings)
    except RecursionError:
        return None, [], 'nested too deeply to parse'
    return out.encode(codec, 'surrogatepass'), where, None


def pieces(store, data):
    """(None, 'corrupt' or 'newer'; [(kind, path, bytes)]) for the structured stores:
    each record as the bytes it has in *data*, the stored copy."""
    if store not in ('memory-graph', 'worklog'):
        return None, []
    try:
        codec = encoding(data)
        text = data.decode(codec)
        document = _parse(text)
        if store == 'worklog':
            if not isinstance(document, list):
                return 'corrupt', []
            found = [('worklog-entry', '[%d]' % n, (n,)) for n in range(len(document))]
        else:
            version = document['schema_version'] if 'schema_version' in document else 0
            if isinstance(version, int) and version > GRAPH_VERSION:
                return 'newer', []
            keys, found = list(document), []
            for name, kind in (('entities', 'entity'), ('relations', 'relation')):
                records = document.get(name, [])
                if not isinstance(records, list):
                    return 'corrupt', []
                for n, record in enumerate(records):
                    lesson = isinstance(record, dict) and record.get('type') == 'lesson'
                    found.append(('lesson' if lesson and kind == 'entity' else kind,
                                  '%s[%d]' % (name, n), (keys.index(name), n)))
        values = _spans(text)[0]
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return 'corrupt', []
    return None, [(kind, path, text[slice(*values[at])].encode(codec, 'surrogatepass'))
                  for kind, path, at in found]
