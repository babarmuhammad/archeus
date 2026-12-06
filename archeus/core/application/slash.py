"""The slash-command registry (T-153 spec, P28 S1): one row per command, as
data. A row says its class, its grammar verb (if any), what it waits for, and
its description. Parsing is pure. In S1 no row runs: each one is refused with
the line that names the card or decision it waits for, so no command can act
before its handler card lands.
"""

import re
from collections import namedtuple

Row = namedtuple('Row', 'name aliases cls args verb available reason desc_en desc_it')
Command = namedtuple('Command', 'row args')
Unknown = namedtuple('Unknown', 'name')
Escaped = namedtuple('Escaped', 'text')

#: the plan's S-cards (plan-fyq891-p28-slash.md section 3) name the handler card
_R = 'P28-S2'
ROWS = (
    Row('help', ('?', 'aiuto'), 'NAVIGATE', '', None, False, 'waits for ' + _R,
        'List the commands', 'Elenca i comandi'),
    Row('status', ('stato',), 'READ', '[mission or project]', 'status', False,
        'waits for ' + _R, 'Core and mission status', 'Stato di Core e missioni'),
    Row('usage', ('usa',), 'READ', '[account]', None, False, 'waits for T-154',
        'Account usage windows', 'Finestre di utilizzo degli account'),
    Row('projects', ('progetti',), 'READ', '', None, False, 'waits for ' + _R,
        'List projects', 'Elenca i progetti'),
    Row('missions', (), 'READ', '[project]', None, False, 'waits for ' + _R,
        'List missions', 'Elenca le missioni'),
    Row('needs', (), 'READ', '', None, False, 'waits for ' + _R,
        'Decisions waiting for you', 'Decisioni in attesa'),
    Row('digest', (), 'READ', '', None, False, 'waits for ' + _R,
        'Since-you-left digest', 'Riepilogo dall ultima visita'),
    Row('ideas', (), 'READ', '', None, False, 'waits for ' + _R,
        'List ideas', 'Elenca le idee'),
    Row('plan', (), 'READ', '<mission>', None, False, 'waits for ' + _R,
        'Open a mission plan', 'Apri il piano di una missione'),
    Row('trace', (), 'NAVIGATE', '<mission>', None, False, 'waits for ' + _R,
        'Open a mission trace', 'Apri la traccia di una missione'),
    Row('replay', (), 'NAVIGATE', '[mission]', None, False, 'waits for the Replay view',
        'Open the replay view', 'Apri la vista replay'),
    Row('why', (), 'READ', '<id>', 'why', False, 'waits for ' + _R,
        'Explain a route decision', 'Spiega una decisione di routing'),
    Row('search', (), 'READ', '<text>', None, False, 'waits for ' + _R,
        'Search projects, missions and ideas', 'Cerca progetti, missioni e idee'),
    Row('open', (), 'NAVIGATE', '<name or id>', None, False, 'waits for the object view',
        'Open an object', 'Apri un oggetto'),
    Row('focus', (), 'NAVIGATE', '<project>', None, False, 'waits for the V2 camera step',
        'Focus a project on the map', 'Metti a fuoco un progetto sulla mappa'),
    Row('clear', (), 'NAVIGATE', '', None, False, 'waits for the client history view',
        'Hide earlier messages on this screen', 'Nasconde i messaggi precedenti'),
    Row('theme', (), 'NAVIGATE', 'system, light, dark, contrast', None, False,
        'waits for ADR-0044', 'Set this viewer theme', 'Imposta il tema'),
    Row('motion', (), 'NAVIGATE', 'full, quiet, reduced', None, False,
        'waits for the motion preference', 'Set motion level', 'Imposta il movimento'),
    Row('mission', ('missione',), 'CREATE', '<text> [@project]', None, False,
        'waits for the T-150 gate (P28-S4)', 'Create a mission', 'Crea una missione'),
    Row('idea', (), 'CREATE', '<text>', None, False, 'waits for P28-S3',
        'Capture an idea', "Registra un'idea"),
    Row('feedback', (), 'CREATE', '<text>', None, False, 'waits for P28-S3',
        'Save feedback as a candidate', 'Salva un feedback'),
    Row('remember', (), 'CREATE', '<text>', None, False, 'waits for T-151 (P28-S5)',
        'Remember a preference, after a confirm card', 'Ricorda una preferenza'),
    Row('tell', (), 'CREATE', '<text>', None, False, 'waits for P28-S3',
        'Post text as a message', 'Invia un messaggio'),
    Row('general', (), 'CREATE', '<question>', None, False,
        'waits for T-149 G5 (P28-S9)', 'Ask the general thread', 'Chiedi al filo generale'),
    Row('start', (), 'PROPOSE', '<mission>', None, False, 'waits for T-150 (P28-S7)',
        'Propose starting a mission', 'Proponi l avvio di una missione'),
    Row('stop', (), 'PROPOSE', '[mission]', 'stop', False, 'waits for P28-S6',
        'Propose stopping a mission', 'Proponi di fermare una missione'),
    Row('estop', (), 'PROPOSE', '', 'emergency', False, 'waits for P28-S6',
        'Propose the emergency stop', 'Proponi l arresto di emergenza'),
    Row('pause', (), 'PROPOSE', '[mission or all]', 'pause', False,
        'waits for the pause card (P28-S7)', 'Propose pausing', 'Proponi la pausa'),
    Row('resume', ('rigioca',), 'PROPOSE', '[mission or all]', 'resume', False,
        'waits for the T-151 resume card (P28-S7)', 'Propose resuming',
        'Proponi la ripresa'),
    Row('cancel', (), 'PROPOSE', '<mission>', 'cancel', False, 'waits for P28-S6',
        'Propose cancelling a mission', 'Proponi di annullare una missione'),
    Row('review', (), 'PROPOSE', '[mission]', None, False, 'waits for P28-S6',
        'Open the decision screen', 'Apri la schermata decisioni'),
    Row('approve', (), 'PROPOSE', '<approval id>', 'approve', False, 'waits for P28-S6',
        'Open an approval card', 'Apri una scheda di approvazione'),
    Row('reject', (), 'PROPOSE', '<approval id>', 'reject', False, 'waits for P28-S6',
        'Open an approval card to reject', 'Apri una scheda per rifiutare'),
    Row('account', (), 'PROPOSE', '<account>', None, False,
        'waits for owner decision G8 (P28-S7)', 'Propose an account change',
        'Proponi una modifica di account'),
)

BY_NAME = {n: r for r in ROWS for n in (r.name,) + r.aliases}
assert len(BY_NAME) == sum(1 + len(r.aliases) for r in ROWS), 'a name is ambiguous'
#: `/name`, or `/?`; the name is case-insensitive
_CMD = re.compile(r'/([A-Za-z][A-Za-z-]*|\?)(?:\s+(.*))?\Z', re.S)


def by_name(name):
    return BY_NAME[name]


def parse(text):
    """None for plain text (the grammar's), Escaped for `//` or `\\/` (one slash
    kept, sent as plain text), Command for a known name, Unknown otherwise."""
    s = (text or '').lstrip()
    if s.startswith('//') or s.startswith('\\/'):
        return Escaped(s[1:])
    if not s.startswith('/'):
        return None
    m = _CMD.match(s)
    row = BY_NAME.get(m.group(1).lower()) if m else None
    if row is None:
        return Unknown(m.group(1) if m else (s[1:].split() or [''])[0])
    return Command(row, (m.group(2) or '').strip())


def refuse(parsed):
    """The one line a command gets in S1: why it did not run, nothing sent."""
    if isinstance(parsed, Unknown):
        raise ValueError('Unknown command /%s. Type / for the list, or //%s to send the text '
                         'as a message.' % (parsed.name, parsed.name))
    raise ValueError('/%s %s. Nothing sent.' % (parsed.row.name, parsed.row.reason))


def catalogue():
    return [{'name': r.name, 'aliases': list(r.aliases), 'class': r.cls, 'args': r.args,
             'description': {'en': r.desc_en, 'it': r.desc_it}, 'available': r.available,
             'reason': r.reason} for r in ROWS]
