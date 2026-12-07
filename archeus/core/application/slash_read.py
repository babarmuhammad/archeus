"""The READ slash commands (T-153 spec 3.1, P3): each answers with the body its
GET route returns for the same input, from the same query, and writes nothing.
A handler takes the writer's transaction, the command's argument text and the
read homes built from the transaction's connection (None when the caller passes
none, as the queries accept).

/help (a NAVIGATE row) is not here.
"""

from ..world import status as world_status
from . import commands, grammar, live, queries, resources, slash

NEEDLE_MAX = 200      # the longest /search text and /usage account name a command accepts


def _status(tx, arg, h):
    from ...node.local import LocalNode     # local: top-level loads subprocess (fyq907)
    project = arg or None
    return dict(world_status.status(tx.conn, project, h),
                live=live.live_work(tx.conn, project, h), armed=not LocalNode.disarmed(),
                resumable=commands.resumable(tx.conn)[1])


def _projects(tx, arg, h):
    return {'projects': world_status.projects(tx.conn)}


def _missions(tx, arg, h):
    return {'missions': queries.list_missions(tx.conn, None, arg or None, homes=h)}


def _needs(tx, arg, h):
    return {'approvals': queries.list_approvals(tx.conn, None, None, homes=h)}


def _ideas(tx, arg, h):
    return {'ideas': queries.list_ideas(tx.conn)}


def _digest(tx, arg, h):
    # local import: top-level loads claude_sessions.proc (subprocess) into the plan engine (fyq907)
    from ..world import digest as world_digest
    return world_digest.digest(tx.conn)


def _plan(tx, arg, h):
    if not arg:
        raise ValueError('/plan needs a mission id. Nothing sent.')
    return queries.mission_plan(tx.conn, arg)


def _why(tx, arg, h):
    if not arg:
        raise ValueError('/why needs a decision id. Nothing sent.')
    return queries.get_route_decision(tx.conn, arg, homes=h)


def _search(tx, arg, h):
    needle = arg.strip()
    if not 1 <= len(needle) <= NEEDLE_MAX:
        raise ValueError('/search needs 1 to %d characters. Nothing sent.' % NEEDLE_MAX)
    return queries.search(tx.conn, needle, homes=h)


def _usage(tx, arg, h):
    if len(arg.strip()) > NEEDLE_MAX:
        raise ValueError('/usage needs an account name of at most %d characters. Nothing sent.'
                         % NEEDLE_MAX)
    want = grammar.key(arg)
    got = [{'id': a['id'], 'label': a['label'], 'usage': a['usage']}
           for a in resources.accounts(tx.conn, h)
           if not want or want in (grammar.key(a['id']), grammar.key(a['label']))]
    if want and not got:
        raise ValueError('/usage has no account %s. Nothing sent.' % arg.strip())
    return {'accounts': got}


#: name -> (class, handler); the class must equal the row's class (mutant 14)
HANDLERS = {'status': ('READ', _status), 'projects': ('READ', _projects),
            'missions': ('READ', _missions), 'needs': ('READ', _needs),
            'ideas': ('READ', _ideas), 'digest': ('READ', _digest),
            'plan': ('READ', _plan), 'why': ('READ', _why), 'search': ('READ', _search),
            'usage': ('READ', _usage)}


def run(tx, command, homes=None):
    handler = HANDLERS.get(command.row.name)
    if handler is None:             # an available row with no handler: refused like an unknown name
        slash.refuse(slash.Unknown(command.row.name))
    h = None if homes is None else homes(tx.conn)
    return {'kind': 'read', 'command': command.row.name,
            'result': handler[1](tx, command.args, h)}
