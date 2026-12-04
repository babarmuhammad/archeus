from ..homes import public_value, scrub_shape, scrub_text

_FREEZE = object()


def system_value(value, homes, *, authored=(), path_keys=(), _path=()):
    # Paths describe content provenance; actor identity and field names alone do not.
    # An explicit stack, not recursion: nesting depth must not depend on the interpreter limit.
    out = [None]
    todo = [(value, _path, out, 0, False)]
    while todo:
        v, path, box, at, raw = todo.pop()
        if v is _FREEZE:
            box[at] = tuple(box[at])
            continue
        raw = raw or path in authored
        if isinstance(v, dict):
            box[at] = new = {}
            for k, x in v.items():
                sk = k if raw else scrub_text(k, homes)
                if sk in new:
                    n = 2
                    while '%s #%d' % (sk, n) in new:
                        n += 1
                    sk = '%s #%d' % (sk, n)
                new[sk] = None
                todo.append((x, (*path, k), new, sk, raw))
        elif isinstance(v, (list, tuple)):
            box[at] = new = [None] * len(v)
            if raw and isinstance(v, tuple):
                todo.append((_FREEZE, None, box, at, raw))
            todo += [(x, path, new, i, raw) for i, x in enumerate(v)]
        elif raw:
            box[at] = v
        else:
            projected = public_value(v, homes, path_keys=path_keys,
                                     _key=path[-1] if path else None)
            box[at] = scrub_text(projected, homes)
    return out[0]


#: Authored payload leaves of an event, by type (T-144 O-8/O-10): what the user
#: typed, kept byte for byte (owner 2026-10-25: model-written text is scrubbed).
#: Provenance decides, never the event's actor:
#: every other string of every event is system-owned and gets the fallback scrub.
EVENT_AUTHORED = {
    'mission.created': (('title',),),
    'mission.updated': (('added', 'requirements'), ('added', 'constraints')),
    'idea.created': (('title',),),
    'feedback.received': tuple(('promoted', k) for k in ('title', 'text', 'anchors', 'constraint')),
    'meeting.imported': (('name',),),
    'automation.created': (('name',), ('trigger',)),
    'project.created': (('name',),),
    'repository.registered': (('path',),),
    'repository.model_added': (('path',),),
    'repository.file_added': (('path',),),
    'policy_rule.created': (('before',), ('after',)),
    'policy_rule.retired': (('before',),),
}
PATH_KEYS = ('account_ref', 'ref', 'home_ref', 'home_key')


def scrub_outcome(out):
    """Shape scrub on every key and string of a call outcome or usage, in place. The store keeps
    a Windows home raw for the registry scrub (T-144), so an unregistered profile is replaced here."""
    if isinstance(out, dict):
        items = [(scrub_shape(k), scrub_outcome(v)) for k, v in out.items()]
        out.clear()
        for k, v in items:
            n, sk = 1, k
            while sk in out:
                n += 1
                sk = '%s #%d' % (k, n)
            out[sk] = v
    elif isinstance(out, list):
        for i, v in enumerate(out):
            out[i] = scrub_outcome(v)
    else:
        return scrub_shape(out)
    return out


def public_event(envelope, homes):
    """The envelope with its payload projected; the envelope is not touched."""
    payload = system_value(envelope['payload'], homes, path_keys=PATH_KEYS,
                           authored=EVENT_AUTHORED.get(envelope['type'], ()))
    if envelope['type'] == 'archeus_call.ended' and isinstance(payload, dict):
        for key in ('outcome', 'usage'):
            if key in payload:
                payload[key] = scrub_outcome(payload[key])
    return dict(envelope, payload=payload)


def public_output(out, homes):
    """An execution's output read with every event string scrubbed: agent text
    is an approved scrub lane, and it is scrubbed before any truncation."""
    return dict(out, events=system_value(out['events'], homes, path_keys=PATH_KEYS))


def public_context(body, homes):
    return system_value(body, homes, authored=(('query',),))
