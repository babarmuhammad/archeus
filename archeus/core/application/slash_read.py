"""The READ slash commands (T-153 spec 3.1, P3): each answers from a query the
existing route already runs, with the same arguments, and writes nothing. A
handler takes the writer's transaction and the command's argument text.

Not here yet, each for the query it lacks or the homes it needs: /status,
/missions, /needs, /why, /search (their routes pass the registry's homes, which
the chat path does not have yet), /help (a NAVIGATE row), /usage (T-154).
"""

from ..world import digest as world_digest
from ..world import status as world_status
from . import queries


def _projects(tx, arg):
    return world_status.projects(tx.conn)


def _ideas(tx, arg):
    return queries.list_ideas(tx.conn)


def _digest(tx, arg):
    return world_digest.digest(tx.conn)


def _plan(tx, arg):
    if not arg:
        raise ValueError('/plan needs a mission id. Nothing sent.')
    return queries.mission_plan(tx.conn, arg)


#: name -> (class, handler); the class must equal the row's class (mutant 14)
HANDLERS = {'projects': ('READ', _projects), 'ideas': ('READ', _ideas),
            'digest': ('READ', _digest), 'plan': ('READ', _plan)}


def run(tx, command):
    handler = HANDLERS[command.row.name][1]
    return {'kind': 'read', 'command': command.row.name,
            'result': handler(tx, command.args)}
