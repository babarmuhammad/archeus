"""Every entity of domain-model.md, with the minimal fields P1 needs.

The P1 rule (plan §31.1, L7): every entity exists and validates; the other
columns domain-model.md lists arrive with the phase that uses them. So these are
deliberately thin: identity, scope, lifecycle state and the few fields that
define what the thing IS. `version`, timestamps and provenance columns are rows
of the P2 schema, not of this module.

Entities are frozen: a state change is a new value produced by the P2
persistence primitive `Tx.transition()` (which P3's guarded, application-level
transition calls), never an attribute assignment. Validation is declarative (class
variables read by `Entity.__post_init__`) so a new entity is a field list, not
a new copy of the checks. `Event` lives in events.py beside its type registry.
"""

import contextvars
import dataclasses
import re
from dataclasses import dataclass, fields
from datetime import timezone
from typing import ClassVar

from . import ids, states
from .actions import (ACTION_CLASSES, APPROVAL_KINDS, BOUNDARY_KEYS, DECISIONS, MATCH_KEYS,
                      RULE_CLASSES, Action)
from .instants import instant
from .values import ORIGINS, PRINCIPAL_SCOPES, SOURCE_KINDS, Ref, finite_number

_HEX64 = re.compile(r'[0-9a-f]{64}')


def _hex64(v):
    return isinstance(v, str) and _HEX64.fullmatch(v) is not None


def _instant(text):
    """An RFC 3339 stamp as a UTC datetime, read by instants.instant (nanoseconds and
    one-to-six digit fractions included; a naive stamp is UTC)."""
    at = instant(text)
    if at is None:
        raise ValueError('not a time: %r' % (text,))
    return at.astimezone(timezone.utc)


#: a commit id, SHA-1 or SHA-256, lowercase (PV-20 K2, T-049 §9)
SEED_REVISION = re.compile(r'[0-9a-f]{40}|[0-9a-f]{64}')
#: C0 and C1 controls, DEL, the Unicode line and paragraph separators, bidi overrides and
#: zero-width characters; the automation matcher scrubs the same set
# ZWNJ, ZWJ, LRM and RLM (U+200C-200F) stay allowed: emoji sequences and RTL titles carry
# them (Q300); the matcher scrubs them too, so its set is wider
CONTROL = re.compile(r'[\x00-\x1f\x7f-\x9f\u061c\u180e\u200b\u2028\u2029\u202a-\u202e'
                     r'\u2060-\u2064\u2066-\u206f\ufeff\ufff9-\ufffb]+')
#: the rule before fyq1539: a stored row and an unchanged field are held to it, so a row
#: written then still loads and stays updatable (Codex delta53c #1)
STORED_CONTROL = re.compile('[\x00-\x1f\x7f-\x9f\u2028\u2029]')
#: the widest integer JSON carries exactly: a mission priority stays inside it
PRIORITY_LIMIT = 2 ** 53 - 1
#: `_FROZEN` value meaning every field except the state
FROZEN_ALL = ('*',)
#: True while rows.decode builds an entity from a stored row: a `_WRITE_CAP` length is not
#: checked then, so a row written before the cap still loads (owner Q148)
STORED = contextvars.ContextVar('stored_row', default=False)
#: True only while rows.decode builds an entity: a stored Relation may keep a mixed-kind
#: end. rebuilt() sets STORED too, but a rebuilt change is a new write and must be checked.
DECODED = contextvars.ContextVar('decoded_row', default=False)
#: Autonomy profiles, loosest last (p9-design-gate §5, D5)
AUTONOMY_PROFILES = ('careful', 'standard', 'autonomous')
#: the value kinds `Entity._TYPED` names (owner Q106)
_KIND_OK = {'str': lambda v: isinstance(v, str),
            'int': lambda v: isinstance(v, int) and not isinstance(v, bool),
            'float': lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
            'bool': lambda v: isinstance(v, bool),
            'dict': lambda v: isinstance(v, dict),
            'list': lambda v: isinstance(v, (list, tuple)),
            'ref': lambda v: isinstance(v, Ref) or (
                isinstance(v, dict) and set(v) == {'id', 'kind'}
                and all(isinstance(v[k], str) and v[k] for k in ('id', 'kind')))}


class Entity:
    """Declarative validation shared by every entity.

    _ID       id kind in ids.PREFIXES; None = a free-form string identity
    _STATE    (field, machine) validated against states.states(machine); a
              missing value defaults to the machine's initial state
    _TEXT     fields that must be non-empty strings
    _ONE_LINE text fields that refuse control characters and line breaks
    _MAX_LEN  {field: most characters}
    _WRITE_CAP fields whose _MAX_LEN applies to new writes only (a stored row loads whole)
    _CHOICES  {field: allowed values}
    _REFS     {field: id kind or tuple of kinds} for foreign keys
    _NONNEG   integer fields that must be >= 0 (`_MIN1` for >= 1)
    _FROZEN   fields fixed once the row exists: `Tx.update` and a transition's
              `fields` refuse them (FROZEN_ALL: every field but the state)
    _MACHINES {machine: field} for a second lifecycle held on the row (P13 D22,
              Task.integration_state): None until started, moved only by its edges
    _TYPED    {field: str|int|bool|dict|list} security-bearing fields whose type is refused on a
              new write and on a stored row (refuse_wrong_types); None passes when the default is None
    None passes every check when it is the field's default (optional field).
    """
    _ID: ClassVar = None
    _STATE: ClassVar = None
    _TEXT: ClassVar = ()
    _ONE_LINE: ClassVar = ()
    _MAX_LEN: ClassVar = {}
    _WRITE_CAP: ClassVar = ()
    _CHOICES: ClassVar = {}
    _REFS: ClassVar = {}
    _NONNEG: ClassVar = ()
    _MIN1: ClassVar = ()
    _FROZEN: ClassVar = ()
    _MACHINES: ClassVar = {}
    _TYPED: ClassVar = {}

    @classmethod
    def machine_field(cls, machine=None):
        """(field, machine) of the main machine, or of the secondary *machine*."""
        if machine is None or (cls._STATE and machine == cls._STATE[1]):
            return cls._STATE
        return cls._MACHINES[machine], machine

    @classmethod
    def state_fields(cls):
        """Every field only a transition may move."""
        return ({cls._STATE[0]} if cls._STATE else set()) | set(cls._MACHINES.values())

    @classmethod
    def frozen_fields(cls):
        """The names no write after the insert may change (P8, p8-design-gate D12)."""
        if cls._FROZEN == FROZEN_ALL:
            return {f.name for f in fields(cls)} - {cls._STATE[0] if cls._STATE else None}
        return set(cls._FROZEN)

    def __post_init__(self):
        name = type(self).__name__
        optional = {f.name for f in fields(self) if f.default is None}
        for f in fields(self):                       # coerce what JSON flattens
            v = getattr(self, f.name)
            if isinstance(v, list):
                self._set(f.name, tuple(v))
            elif isinstance(v, dict) and f.type is Ref:
                self._set(f.name, Ref.from_wire(v))
            elif isinstance(v, dict) and f.type is Action:
                try:
                    self._set(f.name, Action(**v))
                except TypeError:
                    raise ValueError('%s.%s is not an Action: %r' % (name, f.name, v)) from None

        if not STORED.get():
            type(self).refuse_wrong_types({f: getattr(self, f) for f in self._TYPED})

        def bad(field, why):
            raise ValueError('%s.%s %s: %r' % (name, field, why, getattr(self, field)))

        for f in fields(self):
            if f.type is tuple and not isinstance(getattr(self, f.name), tuple):
                bad(f.name, 'is not a list')

        if 'id' in {f.name for f in fields(self)}:
            if self._ID is not None:
                if not ids.is_id(self.id, self._ID):
                    bad('id', 'is not a %s id' % self._ID)
            elif not (isinstance(self.id, str) and self.id):
                bad('id', 'must be a non-empty string')
        if self._STATE:
            field, machine = self._STATE
            if getattr(self, field) is None:
                self._set(field, states.initial(machine))
            if getattr(self, field) not in states.states(machine):
                bad(field, 'is not a %s state' % machine)
        for machine, field in self._MACHINES.items():
            if getattr(self, field) not in (None,) + states.states(machine):
                bad(field, 'is not a %s state' % machine)
        for field in self._TEXT:
            v = getattr(self, field)
            if not (isinstance(v, str) and v.strip()):
                if not (v is None and field in optional):
                    bad(field, 'must be a non-empty string')
        for field in self._ONE_LINE:
            v = getattr(self, field)
            if (v is not None and (STORED_CONTROL if STORED.get() else CONTROL).search(v)
                    and not (field in self._WRITE_CAP and STORED.get())):
                bad(field, 'has a control character or line break')
        for field, most in self._MAX_LEN.items():
            if field in self._WRITE_CAP and STORED.get():
                continue
            if isinstance(getattr(self, field), str) and len(getattr(self, field)) > most:
                bad(field, 'is longer than %d characters' % most)
        for field, allowed in self._CHOICES.items():
            v = getattr(self, field)
            if v not in allowed and not (v is None and field in optional):
                bad(field, 'must be one of %s' % (allowed,))
        refs = dict(self._REFS)
        for field in ('workspace_id', 'project_id'):
            if hasattr(self, field):
                refs.setdefault(field, field[:-3])
        for field, kinds in refs.items():
            v = getattr(self, field)
            if v is None and field in optional:
                continue
            if not any(ids.is_id(v, k) for k in ((kinds,) if isinstance(kinds, str) else kinds)):
                bad(field, 'is not a %s id' % (kinds,))
        for field in self._NONNEG + self._MIN1:
            v = getattr(self, field)
            low = 1 if field in self._MIN1 else 0
            if not (isinstance(v, int) and not isinstance(v, bool) and v >= low):
                bad(field, 'must be an integer >= %d' % low)
        self._check()

    @classmethod
    def refuse_wrong_types(cls, values):
        """ValueError for a `_TYPED` field given a value of the wrong kind."""
        defaults = {f.name: f.default for f in fields(cls)}
        for field, value in values.items():
            kind = cls._TYPED.get(field)
            if kind is None:
                continue
            if kind not in _KIND_OK:
                raise ValueError('%s._TYPED.%s names an unknown kind %r' % (cls.__name__, field, kind))
            if value is None and defaults.get(field) is None:
                continue
            if not _KIND_OK[kind](value):
                raise ValueError('%s.%s is a %s: %r' % (cls.__name__, field, kind, value))

    def _check(self):
        """Per-entity invariants beyond the declarative ones."""

    def _set(self, field, value):
        object.__setattr__(self, field, value)      # frozen: only during __post_init__

    def to_dict(self):
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data):
        unknown = set(data) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError('%s: unknown fields %s' % (cls.__name__, sorted(unknown)))
        missing = {f.name for f in fields(cls) if f.init and f.default is dataclasses.MISSING
                   and f.default_factory is dataclasses.MISSING} - set(data)
        if missing:
            raise ValueError('%s: missing fields %s' % (cls.__name__, sorted(missing)))
        return cls(**data)


def entity(cls):
    return dataclass(frozen=True, kw_only=True)(cls)


def rebuilt(stored, **changes):
    """dataclasses.replace of a stored entity. A _WRITE_CAP field the change does not
    move off its stored value keeps its stored length (owner Q148), so an old row stays
    updatable, also when a form re-posts it whole."""
    cls = type(stored)
    cls.refuse_wrong_types(changes)
    for k, v in changes.items():                # a changed one-line value is a new write
        if (k in cls._ONE_LINE and isinstance(v, str) and v != getattr(stored, k)
                and CONTROL.search(v)):
            raise ValueError('%s.%s has a control character or line break: %r'
                             % (cls.__name__, k, v))
    if any(getattr(stored, k) != v for k, v in changes.items() if k in cls._WRITE_CAP):
        new = dataclasses.replace(stored, **changes)
    else:
        token = STORED.set(True)
        try:
            new = dataclasses.replace(stored, **changes)
        finally:
            STORED.reset(token)
    # a text the read cut keeps its stored whole value unless this change sets it (owner Q412)
    for k, v in getattr(stored, '_stored_whole', {}).items():
        if k not in changes:
            object.__setattr__(new, k, v)
    return new


# ── identity, principals, devices (domain-model §3) ─────────────────────────

@entity
class User(Entity):
    _ID = 'user'
    _TEXT = ('display_name',)
    _CHOICES = {'autonomy_profile': AUTONOMY_PROFILES}
    _NONNEG = ('last_ack_event_seq',)
    _TYPED = {'id': 'str', 'display_name': 'str', 'last_ack_event_seq': 'int',
              'autonomy_profile': 'str'}
    id: str
    display_name: str
    last_ack_event_seq: int = 0
    # the user's default autonomy: the profile expanded at USER level (P9 §5)
    autonomy_profile: str = 'standard'


@entity
class Identity(Entity):
    _ID = 'identity'
    _REFS = {'user_id': 'user', 'default_workspace_id': 'workspace'}
    _TYPED = {'id': 'str', 'user_id': 'str', 'default_workspace_id': 'str'}
    id: str
    user_id: str
    default_workspace_id: str = ids.GLOBAL_WORKSPACE


@entity
class Principal(Entity):
    _ID = 'principal'
    _CHOICES = {'kind': tuple(PRINCIPAL_SCOPES)}
    id: str
    kind: str
    scopes: tuple = ()

    def _check(self):
        if not (isinstance(self.scopes, (list, tuple))
                and all(isinstance(s, str) for s in self.scopes)):
            raise ValueError('Principal.scopes is a list of scope names: %r' % (self.scopes,))
        extra = set(self.scopes) - set(PRINCIPAL_SCOPES[self.kind])
        if extra:
            raise ValueError('a %s principal cannot hold %s' % (self.kind, sorted(extra)))


#: A step-up PIN at rest (P15 D19): `pbkdf2_sha256$<iterations>$<salt>$<hash>`.
PIN_HASH = re.compile(r'pbkdf2_sha256\$[1-9][0-9]{4,6}\$[0-9a-f]{32}\$[0-9a-f]{64}')

#: Slots one client holds at a time (p20-design-gate D1): redeeming a launch code
#: minted for a slot revokes the client that held it before: the desktop shell, and
#: its page (T-096), whose token lives in the page's memory only.
SUPERSEDE_SLOTS = ('desktop shell', 'desktop shell page')


@entity
class Device(Entity):
    """A CLIENT registration (p15-design-gate D1): one credentialed installation
    of a client program. A physical device is not an entity (D2): `host_label`
    is what the user called it, `platform` what the client declared — both for
    display only. `origin` is Core's own record of the registration path and is
    the only one of these a security decision reads (D5)."""
    _ID = 'device'
    _STATE = ('state', 'device')
    _TEXT = ('name', 'host_label')
    _ONE_LINE = ('host_label',)
    _MAX_LEN = {'name': 200, 'host_label': 200}
    _WRITE_CAP = ('host_label',)
    _CHOICES = {'platform': ('desktop', 'web', 'ios', 'android', 'tui'),
                'origin': ('local', 'paired'), 'client_type': ('cli', 'spa'),
                'supersede': SUPERSEDE_SLOTS}
    _REFS = {'principal_id': 'principal'}
    id: str
    principal_id: str
    name: str
    platform: str
    state: str = None
    # P15: rows written before P15 carry none of these and read as local
    origin: str = 'local'
    client_type: str = None
    host_label: str = None
    pin_hash: str = None
    # P20 D1: the slot this client holds alone; the next redeem into it revokes it
    supersede: str = None

    def _check(self):
        if self.pin_hash is not None and not (isinstance(self.pin_hash, str)
                                              and PIN_HASH.fullmatch(self.pin_hash)):
            raise ValueError('Device.pin_hash is not a pbkdf2_sha256 record')


# ── world (domain-model §4) ─────────────────────────────────────────────────

@entity
class Workspace(Entity):
    _ID = 'workspace'
    _TEXT = ('name',)
    _ONE_LINE = ('name',)
    _TYPED = {'id': 'str', 'name': 'str'}
    id: str
    name: str


@entity
class Organization(Entity):
    _ID = 'organization'
    _TEXT = ('name',)
    _TYPED = {'id': 'str', 'workspace_id': 'str', 'name': 'str'}
    id: str
    workspace_id: str
    name: str


@entity
class Person(Entity):
    _ID = 'person'
    _TEXT = ('name',)
    _TYPED = {'id': 'str', 'workspace_id': 'str', 'name': 'str', 'organization_id': 'str'}
    id: str
    workspace_id: str
    name: str
    organization_id: str = None
    _REFS = {'organization_id': 'organization'}


@entity
class Project(Entity):
    _ID = 'project'
    _TEXT = ('name',)
    _ONE_LINE = ('name',)
    _CHOICES = {'state': ('ACTIVE', 'ARCHIVED')}
    _TYPED = {'id': 'str', 'workspace_id': 'str', 'name': 'str', 'state': 'str',
              'hidden_at': 'str', 'resource_preferences': 'dict', 'session_defaults': 'dict',
              'private': 'bool'}
    id: str
    workspace_id: str
    name: str
    root_paths: tuple = ()
    state: str = 'ACTIVE'
    # a view choice only: not the ARCHIVED state, which holds its automations
    hidden_at: str = None
    # ADR-0041 §4: what new missions and new sessions of the project start with
    # (PROJECT_PREFERENCE_KEYS, SESSION_DEFAULT_KEYS); None: nothing set
    resource_preferences: dict = None
    session_defaults: dict = None
    # gives nothing to other projects and takes nothing they taught (context/assemble)
    private: bool = False

    def _check(self):
        if STORED.get():                             # a stored row loads whole
            return
        for p in self.root_paths:
            if isinstance(p, str) and CONTROL.search(p):
                raise ValueError('Project.root_paths has a control character or line break: %r' % (p,))


@entity
class Repository(Entity):
    """A git working tree of a project. `path_key` is its identity on this
    machine (the real, case-folded path). The drift assessment is current
    state, so it lives here, not on an inspection: `findings` were evaluated
    against exactly `evaluated_constraints` (knowledge item id, version) on the
    observation `last_inspection_id` of revision `last_revision`, and the
    `architecture` machine's guards bind the state to those findings."""
    _ID = 'repository'
    _STATE = ('architecture_state', 'architecture')
    _TEXT = ('path', 'path_key')
    _ONE_LINE = ('path', 'path_key')
    _MAX_LEN = {'path': 4096, 'path_key': 4096}
    _WRITE_CAP = ('path', 'path_key')
    _CHOICES = {'kind': ('repo', 'submodule', 'worktree')}
    _REFS = {'last_inspection_id': 'repository_inspection'}
    _NONNEG = ('unreadable_attempts',)
    _TYPED = {'id': 'str', 'workspace_id': 'str', 'project_id': 'str', 'path': 'str',
              'path_key': 'str', 'kind': 'str', 'architecture_state': 'str',
              'last_inspection_id': 'str', 'last_revision': 'str', 'default_branch': 'str',
              'evaluated_against': 'str', 'unreadable_inspection_id': 'str',
              'unreadable_attempts': 'int', 'removed_at': 'str'}
    id: str
    workspace_id: str
    project_id: str
    path: str
    path_key: str
    kind: str = 'repo'
    architecture_state: str = None
    last_inspection_id: str = None
    last_revision: str = None
    default_branch: str = None
    findings: tuple = ()
    evaluated_against: str = None
    evaluated_constraints: tuple = ()
    unreadable_inspection_id: str = None
    unreadable_attempts: int = 0
    # its folder left the project; `rows.repositories` leaves it out
    removed_at: str = None


@entity
class RepositoryInspection(Entity):
    """One observation of one repository at one revision by one extractor
    version (domain-model §4). The module graph and dependencies it read are
    the artifact `payload_sha256`; the row keeps what a query shows. `attempts`
    counts the failures that count against the retry cap (p4-design-gate §11)."""
    _ID = 'repository_inspection'
    _STATE = ('state', 'repository_inspection')
    _REFS = {'repository_id': 'repository'}
    _NONNEG = ('extractor_version', 'attempts')
    _FROZEN = ('repository_id', 'revision', 'extractor_version')
    _TYPED = {'id': 'str', 'repository_id': 'str', 'extractor_version': 'int',
              'revision': 'str', 'state': 'str', 'attempts': 'int', 'inspected_at': 'str',
              'dirty': 'bool', 'complete': 'bool', 'payload_sha256': 'str',
              'diff_from_previous': 'dict', 'failure': 'str', 'failed_at': 'str'}
    id: str
    repository_id: str
    extractor_version: int
    revision: str = None
    state: str = None
    attempts: int = 0
    inspected_at: str = None
    dirty: bool = None
    complete: bool = None
    languages: tuple = ()
    dependencies: tuple = ()
    frameworks: tuple = ()
    docs: tuple = ()
    agent_config: tuple = ()
    test_commands: tuple = ()
    build_commands: tuple = ()
    notes: tuple = ()
    payload_sha256: str = None
    diff_from_previous: dict = None
    failure: str = None
    failed_at: str = None

    def _check(self):
        if self.payload_sha256 is not None and not _hex64(self.payload_sha256):
            raise ValueError('payload_sha256 is a sha256 hex digest')


@entity
class System(Entity):
    _ID = 'system'
    _TEXT = ('name',)
    _CHOICES = {'environment': ('dev', 'staging', 'prod')}
    _TYPED = {'id': 'str', 'workspace_id': 'str', 'name': 'str', 'environment': 'str',
              'project_id': 'str'}
    id: str
    workspace_id: str
    name: str
    environment: str
    project_id: str = None


@entity
class Idea(Entity):
    """A captured, not-yet-committed thought (domain-model §4). Promotion
    creates a Mission (origin idea) and records it here (P7)."""
    _ID = 'idea'
    _STATE = ('state', 'idea')
    _TEXT = ('text',)
    _REFS = {'origin_message_id': 'message', 'promoted_mission_id': 'mission'}
    _TYPED = {'id': 'str', 'workspace_id': 'str', 'text': 'str', 'title': 'str',
              'project_id': 'str', 'origin_message_id': 'str', 'promoted_mission_id': 'str',
              'state': 'str'}
    id: str
    workspace_id: str
    text: str
    title: str = ''
    project_id: str = None
    origin_message_id: str = None
    promoted_mission_id: str = None
    state: str = None


@entity
class Meeting(Entity):
    """Imported meeting notes (context-and-knowledge §8). The notes are an
    artifact; attendees are person ids, empty until P6+ knows any people."""
    _ID = 'meeting'
    _TEXT = ('name', 'held_at')
    _TYPED = {'id': 'str', 'workspace_id': 'str', 'name': 'str', 'held_at': 'str',
              'project_id': 'str', 'notes_artifact_id': 'str', 'imported_from': 'str'}
    id: str
    workspace_id: str
    name: str
    # None when the notes carry no date (P7: imported undated, and Archeus
    # asks for it); never guessed from the clock or the file
    held_at: str = None
    project_id: str = None
    notes_artifact_id: str = None
    imported_from: str = None
    attendees: tuple = ()

    def _check(self):
        if self.notes_artifact_id is not None and not _hex64(self.notes_artifact_id):
            raise ValueError('Meeting.notes_artifact_id is an artifact sha256')


@entity
class Decision(Entity):
    _ID = 'decision'
    _TEXT = ('statement',)
    _CHOICES = {'status': ('active', 'superseded', 'reversed'),
                'source_kind': ('meeting', 'mission', 'conversation')}
    _REFS = {'supersedes_id': 'decision', 'knowledge_item_id': 'knowledge_item'}
    _TYPED = {'id': 'str', 'workspace_id': 'str', 'statement': 'str', 'status': 'str',
              'project_id': 'str', 'supersedes_id': 'str', 'rationale': 'str',
              'decided_at': 'str', 'source_kind': 'str', 'knowledge_item_id': 'str'}
    id: str
    workspace_id: str
    statement: str
    status: str = 'active'
    project_id: str = None
    supersedes_id: str = None
    rationale: str = ''
    decided_at: str = None
    source_kind: str = None
    source_ref: Ref = None
    # its mirror: "every decision is mirrored as a DECISION knowledge item"
    knowledge_item_id: str = None


# ── knowledge (domain-model §5) ─────────────────────────────────────────────

KNOWLEDGE_TYPES = ('FACT', 'DECISION', 'LESSON', 'PREFERENCE', 'STANDARD',
                   'ARCHITECTURE', 'REFERENCE', 'ENTITY')
#: A relation's confidence tier (domain-model §5.2): labels, not probabilities.
CONFIDENCE_TIERS = ('EXTRACTED', 'INFERRED', 'AMBIGUOUS')
RELATIONS = ('contains', 'depends_on', 'uses', 'calls', 'implements', 'mentions',
             'decided_in', 'constrains', 'motivated', 'produced', 'learned_from',
             'supersedes', 'contradicts', 'blocks', 'relates_to', 'owns', 'attended',
             'copied_from')
#: What may be copied to every project (facts, decisions and architecture stay at home),
#: and so what the floor, the cap and the mark of a shared item apply to.
SHAREABLE = ('LESSON', 'PREFERENCE', 'STANDARD')
BODY_MAX_BYTES = 2048


@entity
class KnowledgeItem(Entity):
    _ID = 'knowledge_item'
    _STATE = ('state', 'knowledge_item')
    _TEXT = ('title',)
    _CHOICES = {'type': KNOWLEDGE_TYPES, 'origin': ORIGINS}
    _REFS = {'supersedes_id': 'knowledge_item', 'superseded_by_id': 'knowledge_item',
             'route_decision_id': 'route_decision', 'context_package_id': 'context_package'}
    _TYPED = {'id': 'str', 'workspace_id': 'str', 'type': 'str', 'title': 'str', 'text': 'str',
              'origin': 'str', 'project_id': 'str', 'supersedes_id': 'str', 'state': 'str',
              'constraint': 'dict', 'source_kind': 'str', 'observed_at': 'str',
              'route_decision_id': 'str', 'context_package_id': 'str', 'valid_until': 'str',
              'superseded_by_id': 'str', 'purged': 'bool', 'pinned': 'bool'}
    id: str
    workspace_id: str
    type: str
    title: str
    text: str = ''          # domain-model's `body`: that name is the row codec's column
    origin: str = 'inferred'
    project_id: str = None
    supersedes_id: str = None
    state: str = None
    constraint: dict = None
    # provenance (domain-model §5.1): what produced it, from what, and when. A
    # model-derived item also names the RouteDecision of the call (its harness,
    # account and model) and the ContextPackage the call was given (P6).
    source_kind: str = None
    source_ref: Ref = None
    observed_at: str = None
    confidence: float = None
    route_decision_id: str = None
    context_package_id: str = None
    valid_until: str = None
    superseded_by_id: str = None
    anchors: tuple = ()
    purged: bool = False
    pinned: bool = False        # no decay (legacy-context-migration: a pinned lesson)

    def _check(self):
        if self.source_kind is not None and self.source_kind not in SOURCE_KINDS:
            raise ValueError('KnowledgeItem.source_kind must be one of %s' % (SOURCE_KINDS,))
        c = self.confidence
        if c is not None and not (isinstance(c, (int, float)) and not isinstance(c, bool)
                                  and 0 <= c <= 1):
            raise ValueError('KnowledgeItem.confidence is a number in 0..1')
        if not isinstance(self.text, str):
            raise ValueError('KnowledgeItem.text is a string: %r' % (self.text,))
        if len(self.text.encode('utf-8')) > BODY_MAX_BYTES:
            raise ValueError('knowledge text is over %d bytes; longer material is an '
                             'artifact' % BODY_MAX_BYTES)
        if self.constraint is not None:
            if self.type not in ('ARCHITECTURE', 'DECISION'):
                raise ValueError('only an ARCHITECTURE or DECISION item carries a constraint')
            check_constraint(self.constraint)


#: The checkable constraint kinds (context-and-knowledge §6). `doc_matches_code`
#: is accepted and reported as uncheckable: it has no deterministic definition.
CONSTRAINT_SPECS = {
    'forbid_dependency': {'from': str, 'to': str},
    'require_layering': {'layers': list},
    'module_exists': {'path': str},
    'framework_pinned': {'package': str, 'version': (str, type(None))},
    'doc_matches_code': {'doc': str, 'code': str},
}


def check_glob(pattern):
    """A repository-relative, `/`-separated pattern that cannot leave the
    repository: no drive, no leading `/`, no backslash, no `..` segment."""
    if not (isinstance(pattern, str) and pattern.strip()):
        raise ValueError('a path pattern is a non-empty string')
    if (pattern.startswith('/') or '\\' in pattern or re.match(r'[A-Za-z]:', pattern)
            or re.search(r'[\x00-\x1f\x7f]', pattern)
            or '..' in pattern.split('/')):
        raise ValueError('%r must be relative to the repository, with / separators and '
                         'no ..' % pattern)


def check_constraint(c):
    """`{kind, spec}`: a known kind and exactly its spec keys, typed."""
    if not isinstance(c, dict) or set(c) != {'kind', 'spec'}:
        raise ValueError('a constraint is {kind, spec}')
    want = CONSTRAINT_SPECS.get(c['kind']) if isinstance(c['kind'], str) else None
    if want is None:
        raise ValueError('unknown constraint kind %r (known: %s)'
                         % (c['kind'], ', '.join(CONSTRAINT_SPECS)))
    spec = c['spec']
    required = {k for k, t in want.items() if not (isinstance(t, tuple) and type(None) in t)}
    if not isinstance(spec, dict) or not required <= set(spec) <= set(want):
        raise ValueError('a %s spec has exactly %s' % (c['kind'], ', '.join(sorted(want))))
    for k, t in want.items():
        if k in spec and not isinstance(spec[k], t):
            raise ValueError('%s.%s has the wrong type' % (c['kind'], k))
    if c['kind'] == 'require_layering':
        if len(spec['layers']) < 2:
            raise ValueError('require_layering needs at least two layers')
        for g in spec['layers']:
            check_glob(g)
    for k in ('from', 'to', 'path', 'doc', 'code'):
        if k in spec:
            check_glob(spec[k])
    if c['kind'] == 'framework_pinned' and not spec['package'].strip():
        raise ValueError('framework_pinned needs a package name')


@entity
class Relation(Entity):
    """`(src_kind, src_id) -rel-> (dst_kind, dst_id)` (domain-model §5.2), flat
    so both ends are indexed columns. A relation never changes the state of
    either end: `contradicts` is evidence for a person to judge, not a
    supersession (P5's constraint conflicts are a separate, deterministic
    thing that needs no relation)."""
    _ID = 'relation'
    _TEXT = ('src_kind', 'src_id', 'dst_kind', 'dst_id')
    _CHOICES = {'rel': RELATIONS, 'confidence_tier': CONFIDENCE_TIERS}
    _REFS = {'route_decision_id': 'route_decision'}
    _TYPED = {'id': 'str', 'src_kind': 'str', 'src_id': 'str', 'rel': 'str', 'dst_kind': 'str',
              'dst_id': 'str', 'confidence_tier': 'str', 'project_id': 'str',
              'source_kind': 'str', 'route_decision_id': 'str', 'valid_until': 'str'}
    id: str
    src_kind: str
    src_id: str
    rel: str
    dst_kind: str
    dst_id: str
    confidence_tier: str = 'EXTRACTED'
    project_id: str = None
    source_kind: str = None
    source_ref: Ref = None
    route_decision_id: str = None
    valid_until: str = None

    def _check(self):
        if self.source_kind is not None and self.source_kind not in SOURCE_KINDS:
            raise ValueError('Relation.source_kind must be one of %s' % (SOURCE_KINDS,))
        if DECODED.get():
            return                  # a stored mixed-kind end stays readable (no migration)
        for end, eid in (('src', self.src_id), ('dst', self.dst_id)):
            kind = getattr(self, end + '_kind')
            found = ids.kind_of(eid)
            if found != kind and (kind in ids.PREFIXES or found is not None):
                raise ValueError('Relation.%s_id %r is an id of another kind, not %s'
                                 % (end, eid, kind))


# ── conversation and intent (domain-model §6) ───────────────────────────────

@entity
class Conversation(Entity):
    _ID = 'conversation'
    _CHOICES = {'kind': ('primary', 'mission')}
    _REFS = {'mission_id': 'mission'}
    _TYPED = {'id': 'str', 'kind': 'str', 'mission_id': 'str'}
    id: str
    kind: str
    mission_id: str = None

    def _check(self):
        if (self.kind == 'mission') != (self.mission_id is not None):
            raise ValueError('a mission thread names its mission; the primary one does not')


#: A reply card's type (domain-model §6): a typed, live reference to a domain
#: object. P7 adds the ones its replies carry (mission, idea, challenge,
#: clarification, knowledge, status) to the documented set; P19 B10 the two
#: confirmations, `estop` and `stop` (a running mission: pause, then cancel),
#: and `change`, a widening or standing directive proposed for a user device.
#: T-151 G6 adds `cancel` and `resume`, the chat asks confirmed by their own words;
#: A-PAUSE-1206 adds `pause` the same way.
CARD_TYPES = ('mission_proposal', 'plan', 'approval', 'route_explanation', 'diff',
              'verification', 'digest', 'mission', 'idea', 'challenge', 'clarification',
              'knowledge', 'status', 'estop', 'stop', 'change', 'cancel', 'resume', 'pause')


def check_ref(r, what):
    """`{kind, id}`, the id of that kind when the kind has an id prefix."""
    if not (isinstance(r, dict) and set(r) == {'kind', 'id'} and isinstance(r['kind'], str)
            and r['kind'] and isinstance(r['id'], str) and r['id']
            and (r['kind'] not in ids.PREFIXES or ids.is_id(r['id'], r['kind']))):
        raise ValueError('%s is a {kind, id} reference: %r' % (what, r))


@entity
class Message(Entity):
    """One turn (domain-model §6). `cards` are `{type, ref, ...}` references to
    what the turn produced; `links` the world objects it touched (`{ref, ...}`)."""
    _ID = 'message'
    _MAX_LEN = {'text': 10_000}
    _CHOICES = {'author': ('user', 'archeus', 'system')}
    _REFS = {'conversation_id': 'conversation', 'in_reply_to': 'message',
             'intent_id': 'intent', 'principal_id': 'principal'}
    _TYPED = {'id': 'str', 'conversation_id': 'str', 'author': 'str', 'text': 'str',
              'in_reply_to': 'str', 'intent_id': 'str', 'principal_id': 'str'}
    id: str
    conversation_id: str
    author: str
    text: str = ''
    in_reply_to: str = None
    cards: tuple = ()
    links: tuple = ()
    intent_id: str = None
    principal_id: str = None

    def _check(self):
        if not isinstance(self.cards, (list, tuple)):
            raise ValueError('Message.cards is a list of {type, ref, ...}: %r' % (self.cards,))
        for c in self.cards:
            if not (isinstance(c, dict) and c.get('type') in CARD_TYPES):
                raise ValueError('a card is {type, ref, ...} with a type in %s: %r'
                                 % (CARD_TYPES, c))
            check_ref(c.get('ref'), 'a card ref')
        for link in self.links:
            if not isinstance(link, dict):
                raise ValueError('a link is {ref, ...}: %r' % (link,))
            check_ref(link.get('ref'), 'a link ref')


INTENT_KINDS = ('control_verb', 'question', 'new_work', 'continue_work', 'feedback',
                'preference', 'idea')
RESOLUTIONS = ('answered', 'mission_created', 'mission_updated', 'clarification_requested',
               'declined')


@entity
class Intent(Entity):
    """What the user wants, read from one message (domain-model §6). `via` says
    who read it: the deterministic grammar, or a brain call (whose
    RouteDecision and ContextPackage it cites). `proposal` is the validated,
    Core-resolved reading a challenge choice or a clarification is applied
    from, so a choice never needs a second model call."""
    _ID = 'intent'
    _TEXT = ('utterance',)
    _CHOICES = {'kind': INTENT_KINDS, 'resolution': RESOLUTIONS,
                'via': ('grammar', 'brain')}
    _REFS = {'message_id': 'message', 'route_decision_id': 'route_decision',
             'context_package_id': 'context_package', 'answers_intent_id': 'intent'}
    _TYPED = {'id': 'str', 'message_id': 'str', 'utterance': 'str', 'kind': 'str', 'via': 'str',
              'workspace_id': 'str', 'project_id': 'str', 'resolution': 'str', 'reason': 'str',
              'proposal': 'dict', 'route_decision_id': 'str', 'context_package_id': 'str',
              'answers_intent_id': 'str'}
    id: str
    message_id: str
    utterance: str
    kind: str
    via: str = 'brain'
    workspace_id: str = ids.GLOBAL_WORKSPACE
    project_id: str = None
    target_refs: tuple = ()
    ambiguities: tuple = ()
    conflicts: tuple = ()
    confidence: float = None
    resolution: str = None
    reason: str = ''
    proposal: dict = None
    route_decision_id: str = None
    context_package_id: str = None
    answers_intent_id: str = None

    def _check(self):
        for r in self.target_refs:
            check_ref(r, 'Intent.target_refs')
        c = self.confidence
        if c is not None and not (isinstance(c, (int, float)) and not isinstance(c, bool)
                                  and 0 <= c <= 1):
            raise ValueError('Intent.confidence is a number in 0..1')


# ── work (domain-model §7) ──────────────────────────────────────────────────

CRITERION_CHECKS = ('automatic', 'human')
#: why a planning round recorded no plan (Mission.planning_blocked, P8)
PLANNING_BLOCKS = ('clarification', 'challenge', 'call', 'policy')
COST_BANDS = ('low', 'medium', 'high')      # bands, never precise (domain-model §7.2)
#: A mission's resource preferences (P10): four id lists, then the plan
#: gate's auto-approve ceiling and when they were set; `directives` (P19 B10)
#: are the list entries a user's message added, each with its `message_id` and
#: `intent_id` (ADR-0042 §3). A user device setting the lists clears them.
RESOURCE_PREFERENCE_KEYS = ('preferred_accounts', 'preferred_harnesses', 'forbidden_accounts',
                            'forbidden_harnesses', 'max_cost_band', 'since', 'directives',
                            'max_tokens', 'max_cost_usd', 'max_parallel', 'from_project',
                            'session_policy', 'from_session')
#: what a project may set for its missions (ADR-0041 §4): the lists and the ceiling
PROJECT_PREFERENCE_KEYS = RESOURCE_PREFERENCE_KEYS[:5] + ('session_policy',)
#: ADR-0055 clause 1: how a mission's attempts choose their session; absent is 'auto'.
#: 'from_session' goes with `from_session`, the id of the session handed over, and is
#: a mission's alone: a project has no default session
SESSION_POLICIES = ('auto', 'new', 'from_session')
SESSION_DEFAULT_KEYS = ('harness_id', 'account_id', 'model', 'effort', 'permission_mode')
#: how many of a mission's workers run at once: its `max_parallel`, else the default (owner Q431)
PARALLEL_DEFAULT, PARALLEL_MAX = 3, 10
#: T-1101: a mission's spend cap, None (the default) for no cap; a number >= 0
SPEND_CAP_KEYS = ('max_tokens', 'max_cost_usd')
DIRECTIVE_KEYS = ('key', 'id', 'message_id', 'intent_id')

#: The kind of object `Mission.origin_ref` names, by the mission's origin. A
#: legacy import has no ref kind. The clients hold the same map (parity cases).
ORIGIN_REF_KIND = {'conversation': 'message', 'idea': 'idea', 'automation': 'automation_run'}


@entity
class Mission(Entity):
    _ID = 'mission'
    _STATE = ('state', 'mission')
    _TEXT = ('title', 'objective')
    _ONE_LINE = ('title',)
    _MAX_LEN = {'title': 200, 'objective': 10_000}
    _WRITE_CAP = ('title',)
    _CHOICES = {'origin': ('conversation', 'idea', 'automation', 'legacy_import', 'api'),
                'autonomy_profile': AUTONOMY_PROFILES}
    _NONNEG = ('max_replans',)
    _REFS = {'context_package_id': 'context_package',
             'origin_ref': ('message', 'idea', 'automation_run'),
             'pause_batch_id': 'pause_batch'}
    _TYPED = {'id': 'str', 'workspace_id': 'str', 'title': 'str', 'objective': 'str',
              'origin': 'str', 'origin_ref': 'str', 'desired_outcome': 'str',
              'project_id': 'str', 'priority': 'int', 'max_replans': 'int', 'held_from': 'str',
              'pause_batch_id': 'str', 'decided_plan_version': 'int',
              'context_package_id': 'str', 'planning_blocked': 'dict',
              'autonomy_profile': 'str', 'resource_preferences': 'dict',
              'integration_base': 'str', 'integration_head': 'str', 'state': 'str'}
    id: str
    workspace_id: str
    title: str
    objective: str
    origin: str = 'conversation'
    # the message, idea or automation run it came from (domain-model §7.1): an
    # id, whose kind is the origin's (ORIGIN_REF_KIND)
    origin_ref: str = None
    desired_outcome: str = ''
    # each {text, origin: explicit|inferred, source_ref?}: what the user asked
    # for, kept apart from what Archeus inferred (P7)
    requirements: tuple = ()
    constraints: tuple = ()
    project_id: str = None
    # dispatch order across missions when capacity is contended, higher first
    # (P19.5, ADR-0030); never a routing or account input
    priority: int = 0
    max_replans: int = 2            # `replan_budget_exhausted` (state-machines §2)
    # the state the mission was in when it last entered BLOCKED or PAUSED;
    # `resume` reads it (current state, never the event log, which retention
    # may prune)
    held_from: str = None
    # the Pause all that paused it, while it is still PAUSED by it: Resume all
    # resumes exactly these; any move out of PAUSED clears it (P19.5)
    pause_batch_id: str = None
    # the plan_version the mission last decided (auto-approved or sent for
    # approval), recorded with that move: the plan gate never decides the same
    # plan twice, so REPLANNING (or PLANNING after request_changes) needs a new one
    decided_plan_version: int = None
    # each {text, check: automatic|human, origin: explicit|inferred}; the
    # `verified` guard reads their verifications (state-machines §2)
    success_criteria: tuple = ()
    # the package the mission's `context_ready` move recorded (P5)
    context_package_id: str = None
    # why planning could not record a plan (P8, p8-design-gate §10): {kind:
    # clarification|challenge|call|policy, round_seq, ...}; cleared when a
    # version is recorded. `policy` (P9): a DENY, never a question of meaning
    planning_blocked: dict = None
    # the profile expanded at MISSION level (P9 §5); None inherits the user's
    autonomy_profile: str = None
    # the mission's own resource choices (resource-router §3, §10 D; P10):
    # RESOURCE_PREFERENCE_KEYS. `since` is when they were set: the mission's
    # earlier placement no longer counts as affinity (§5)
    resource_preferences: dict = None
    # P13 (p13-design-gate §11, §12): the mission branch `archeus/<id>` — the
    # commit it was forked from, and its head as Core last recorded it; mission
    # verifications count only at this head
    integration_base: str = None
    integration_head: str = None
    state: str = None

    def _check(self):
        rp = self.resource_preferences
        if rp is not None:
            if not isinstance(rp, dict) or set(rp) - set(RESOURCE_PREFERENCE_KEYS):
                raise ValueError('Mission.resource_preferences holds only %s: %r'
                                 % (RESOURCE_PREFERENCE_KEYS, rp))
            if rp.get('session_policy') not in (None,) + SESSION_POLICIES:
                raise ValueError('session_policy is one of %s' % (SESSION_POLICIES,))
            sid = rp.get('from_session')
            if (rp.get('session_policy') == 'from_session') != bool(sid) or \
                    not isinstance(sid or '', str):
                raise ValueError("the policy 'from_session' names its session in from_session, "
                                 'and no other policy does')
            if rp.get('max_cost_band') not in (None,) + COST_BANDS:
                raise ValueError('max_cost_band is one of %s' % (COST_BANDS,))
            for k in RESOURCE_PREFERENCE_KEYS[:4]:
                if not (isinstance(rp.get(k, ()), (list, tuple))
                        and all(isinstance(x, str) and x for x in rp.get(k, ()))):
                    raise ValueError('Mission.resource_preferences[%r] is a list of ids' % k)
            for k in SPEND_CAP_KEYS:
                v = rp.get(k)
                if v is not None and not (finite_number(v) and v >= 0):
                    raise ValueError('Mission.resource_preferences[%r] is a number >= 0 or None: '
                                     '%r' % (k, v))
            v = rp.get('max_parallel')
            if v is not None and not (type(v) is int and 1 <= v <= PARALLEL_MAX):
                raise ValueError('max_parallel is a whole number from 1 to %d, or None: %r'
                                 % (PARALLEL_MAX, v))
            if not isinstance(rp.get('directives') or (), (list, tuple)):
                raise ValueError('directives is a list, and a directive is {%s}: %r'
                                 % (', '.join(DIRECTIVE_KEYS), rp['directives']))
            for d in rp.get('directives') or ():
                if not (isinstance(d, dict) and set(d) == set(DIRECTIVE_KEYS)
                        and d['key'] in RESOURCE_PREFERENCE_KEYS[:4]
                        and d['id'] in rp.get(d['key'], ())):
                    raise ValueError('a directive is {%s}, naming an id in its list: %r'
                                     % (', '.join(DIRECTIVE_KEYS), d))
        kind = ORIGIN_REF_KIND.get(self.origin)
        if self.origin_ref and kind and not ids.is_id(self.origin_ref, kind):
            raise ValueError('Mission.origin_ref is a %s id: its origin %r names one'
                             % (kind, self.origin))
        b = self.planning_blocked
        if b is not None and not (isinstance(b, dict) and b.get('kind') in PLANNING_BLOCKS):
            raise ValueError('Mission.planning_blocked is {kind: %s, ...}: %r'
                             % ('|'.join(PLANNING_BLOCKS), b))
        if self.held_from is not None and (not isinstance(self.held_from, str)
                                           or self.held_from not in states.states('mission')):
            raise ValueError('Mission.held_from is not a mission state: %r' % (self.held_from,))
        if not (isinstance(self.priority, int) and not isinstance(self.priority, bool)):
            raise ValueError('Mission.priority is an integer: %r' % (self.priority,))
        v = self.decided_plan_version
        if v is not None and not (isinstance(v, int) and not isinstance(v, bool) and v >= 1):
            raise ValueError('Mission.decided_plan_version is a plan_version >= 1: %r' % (v,))
        for c in self.success_criteria:
            if not (isinstance(c, dict) and isinstance(c.get('text'), str) and c['text'].strip()
                    and c.get('check') in CRITERION_CHECKS
                    and c.get('origin', 'explicit') in ORIGINS
                    and set(c) <= {'text', 'check', 'origin'}):
                raise ValueError('a success criterion is {text, check: automatic|human, '
                                 'origin?}: %r' % (c,))
        if not (isinstance(self.requirements, (list, tuple))
                and isinstance(self.constraints, (list, tuple))):
            raise ValueError('Mission.requirements and constraints are lists of {text, origin}')
        for c in self.requirements + self.constraints:
            if not (isinstance(c, dict) and isinstance(c.get('text'), str) and c['text'].strip()
                    and c.get('origin') in ORIGINS
                    and set(c) <= {'text', 'origin', 'source_ref'}):
                raise ValueError('a requirement or constraint is {text, origin: '
                                 'explicit|inferred, source_ref?}: %r' % (c,))


@entity
class PauseBatch(Entity):
    """One Pause all (P19.5; ADR-0042 §1): the missions it paused, in the order
    it paused them. Immutable. Resume all reads the newest and resumes those of
    its missions that are still PAUSED by it (`Mission.pause_batch_id`)."""
    _ID = 'pause_batch'
    _FROZEN = FROZEN_ALL
    _TYPED = {'id': 'str'}
    id: str
    mission_ids: tuple = ()

    def _check(self):
        if not self.mission_ids or not all(ids.is_id(m, 'mission') for m in self.mission_ids):
            raise ValueError('a pause batch names the missions it paused: %r'
                             % (self.mission_ids,))


@entity
class Plan(Entity):
    """One immutable PlanVersion (p8-design-gate D1): every field but the state
    is fixed at insert, and a replan is a new row. PROPOSED means validated and
    ready for the policy stage — not approved, authorised or executable."""
    _ID = 'plan'
    _STATE = ('state', 'plan')
    _MAX_LEN = {'summary': 10_000}
    _REFS = {'mission_id': 'mission', 'supersedes_plan_id': 'plan',
             'route_decision_id': 'route_decision', 'context_package_id': 'context_package',
             'edited_by': 'principal'}
    _CHOICES = {'estimated_cost': COST_BANDS}
    _TYPED = {'summary': 'str', 'rollback': 'str'}
    _MIN1 = ('plan_version',)
    _FROZEN = FROZEN_ALL
    id: str
    mission_id: str
    # the plan's own number within its mission (1, 2, … per replan), which
    # `action_hash` binds approvals to — not the row's optimistic-concurrency
    # `version`, which the P2 schema owns for every table
    plan_version: int = 1
    summary: str = ''
    # the band Core computed (planning.validate.cost_band), never the model's
    estimated_cost: str = None
    # P8 provenance and content: the version it replaced, the planning round
    # (the seq of the event that started it; None on the stub path), the call
    # and the context package it came from, and the sha256 of its content
    supersedes_plan_id: str = None
    round_seq: int = None
    route_decision_id: str = None
    context_package_id: str = None
    digest: str = None
    # what it planned against: the mission's requirements and constraints as
    # {handle, text, origin}, and which tasks serve each requirement
    inputs: tuple = ()
    coverage: tuple = ()
    # the planner's gap-filling, always origin inferred, and its non-blocking questions
    assumptions: tuple = ()
    questions: tuple = ()
    risks: tuple = ()
    rollback: str = None
    refs: tuple = ()
    # dependencies Core added (D8): {task, after, because}; the model's are the rest
    serialised: tuple = ()
    # P19 S2 (p19-design-gate B4): the principal whose edit this version is;
    # None for a planner's version. An edited one has no planner provenance
    edited_by: str = None
    state: str = None

    def _check(self):
        if self.digest is not None and not _hex64(self.digest):
            raise ValueError('Plan.digest is a sha256 hex digest')
        if self.round_seq is not None and not (isinstance(self.round_seq, int)
                                               and not isinstance(self.round_seq, bool)
                                               and self.round_seq >= 1):
            raise ValueError('Plan.round_seq is an event seq >= 1')
        for a in self.assumptions:
            if not (isinstance(a, dict) and a.get('origin') == 'inferred'
                    and isinstance(a.get('text'), str) and a['text'].strip()):
                raise ValueError('a plan assumption is {text, origin: inferred}: %r' % (a,))
        for s in self.serialised:
            if not (isinstance(s, dict) and set(s) == {'task', 'after', 'because'}):
                raise ValueError('a serialisation edge is {task, after, because}: %r' % (s,))


TASK_KINDS = ('code_change', 'research', 'document', 'presentation', 'inspection',
              'verification', 'human')
#: what a task may need of a resource (resource-router §3)
CAPABILITIES = ('code_edit', 'shell', 'web', 'long_context', 'vision')
MODEL_TIERS = ('small', 'mid', 'large')
#: the scale a task's effort is on, lowest first; a model accepts a subset of it
EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
WORKSPACE_MODES = ('in_place', 'worktree')
#: Why an execution was stopped (P11, p11-design-gate §20.1).
STOP_REASONS = ('user', 'estop', 'ceiling', 'limit', 'pause_timeout', 'cancel',
                'binding', 'disarmed',
                # ADR-0055 clause 6: a kept session that could not be resumed
                'resume_failed',
                # P11 as built (§28 note 11): the task's workspace could not be made
                'workspace',
                # P12 (p12-design-gate §10.1): why an execution handed off; the
                # account changes are the existing `limit` and `ceiling`
                'pressure', 'handoff_user',
                # T-078: Git for Windows refuses the worktree for its path's length
                # alone; the same on every attempt, so its mission waits for the user
                'path_too_long',
                # ADR-0055 clause 2: the chosen session cannot be handed over; its
                # mission waits for the user
                'no_handover',
                # T-106 (O7): the harness started no process; its breaker counts these
                'spawn',
                # FYQ-418 (owner answer 136-138): the ceiling has no policy to check by
                'policy_missing',
                # p11 §15.4: a RUNNING execution whose stream stayed silent for IDLE_OUTPUT_S
                # (charged: it is not in executions.UNCHARGED)
                'output_idle',
                # fyq1532 (Q265 option 1): the execution's stream cannot be read, so a request
                # it holds is refused and the execution halted fail closed (charged, not in UNCHARGED)
                'stream_unreadable')
#: How an adapter classifies an end (p11-design-gate §9.1): who owns it.
FAILURES = ('resource', 'task', 'auth', 'limit')
# Task.failure_class: guards.NOT_RETRYABLE reads policy, credential and human; the rest are
# the classes the code writes. A typo here would otherwise be retried by default (Q101).
TASK_FAILURE_CLASSES = ('execution', 'resource', 'task', 'auth', 'limit', 'policy', 'credential',
                        'human', 'import', 'verification', 'context_insufficient', 'rejected')
#: How an execution's served model is known (ADR-0031 §6, p21-design-gate D4), lowest
#: first: the route asked for it < a proxy says it chose it < the transcript reports it <
#: the usage attributes it. A level is never claimed without its source.
PROVENANCE_LEVELS = ('REQUESTED', 'ROUTED', 'SERVED', 'BILLED')


@entity
class Task(Entity):
    _ID = 'task'
    _STATE = ('state', 'task')
    _MACHINES = {'integration': 'integration_state'}
    _TEXT = ('key', 'title')
    _CHOICES = {'kind': TASK_KINDS, 'min_model_tier': MODEL_TIERS, 'effort': EFFORTS,
                'workspace_mode': WORKSPACE_MODES, 'failure_class': TASK_FAILURE_CLASSES}
    _REFS = {'plan_id': 'plan', 'mission_id': 'mission'}
    _MIN1 = ('max_attempts', 'estimate')
    # the dispatch contract is part of the plan version it belongs to (D12)
    _FROZEN = ('plan_id', 'mission_id', 'key', 'title', 'kind', 'depends_on',
               'action_classes', 'max_attempts', 'objective', 'expected_output',
               'boundaries', 'capabilities_required', 'min_model_tier', 'effort',
               'workspace_mode', 'touches', 'inputs', 'refs', 'serves', 'acceptance', 'estimate')
    _TYPED = {'id': 'str', 'plan_id': 'str', 'mission_id': 'str', 'key': 'str', 'title': 'str',
              'kind': 'str', 'max_attempts': 'int', 'objective': 'str',
              'expected_output': 'str', 'min_model_tier': 'str', 'effort': 'str',
              'workspace_mode': 'str', 'estimate': 'int', 'failure_class': 'str',
              'integration_state': 'str', 'merged_revision': 'str', 'state': 'str'}
    id: str
    plan_id: str
    mission_id: str
    key: str
    title: str
    kind: str
    depends_on: tuple = ()
    action_classes: tuple = ()
    max_attempts: int = 2
    # the four-part dispatch contract (domain-model §7.3): objective, expected
    # output, allowed action classes (above) and boundaries
    objective: str = ''
    expected_output: str = ''
    boundaries: tuple = ()
    capabilities_required: tuple = ()
    min_model_tier: str = None
    effort: str = None
    workspace_mode: str = None
    touches: tuple = ()
    # {from_task: key, what} or {ref: {kind, id}, what}
    inputs: tuple = ()
    refs: tuple = ()
    # the mission requirement handles (r1, …) this task covers
    serves: tuple = ()
    # each {text, check: automatic|human}
    acceptance: tuple = ()
    estimate: int = 1
    # why the task FAILED, set with that move (`task_failed_retryable` reads it)
    failure_class: str = None
    # P13 (state-machines §13): the merge-back of a worktree task's verified
    # revision into the mission branch; None for an in-place task
    integration_state: str = None
    merged_revision: str = None
    conflicts: tuple = ()
    state: str = None

    def _check(self):
        unknown = set(self.action_classes) - set(ACTION_CLASSES)
        if unknown:
            raise ValueError('unknown action classes: %s' % sorted(unknown))
        if self.key in self.depends_on:
            raise ValueError('a task cannot depend on itself')
        unknown = set(self.capabilities_required) - set(CAPABILITIES)
        if unknown:
            raise ValueError('unknown capabilities: %s' % sorted(unknown))
        if not 1 <= self.estimate <= 5:
            raise ValueError('Task.estimate is 1-5: %r' % self.estimate)
        for c in self.acceptance:
            if not (isinstance(c, dict) and set(c) == {'text', 'check'}
                    and isinstance(c['text'], str) and c['text'].strip()
                    and c['check'] in CRITERION_CHECKS):
                raise ValueError('an acceptance criterion is {text, check}: %r' % (c,))
        for r in self.refs:
            check_ref(r, 'a task ref')

    @classmethod
    def from_dict(cls, data):
        # a stored text class from before the list reads as 'human' (blocked, never retried by
        # default) so the row stays decodable; a non-text value is not a legacy class and the
        # constructor refuses it
        fc = data.get('failure_class')
        if isinstance(fc, str) and fc not in TASK_FAILURE_CLASSES:
            data = dict(data, failure_class='human')
        return super().from_dict(data)


@entity
class Execution(Entity):
    _ID = 'execution'
    _STATE = ('state', 'execution')
    _ONE_LINE = ('workdir',)
    _MAX_LEN = {'summary': 10_000, 'workdir': 4096}
    _WRITE_CAP = ('workdir',)
    _REFS = {'task_id': 'task', 'mission_id': 'mission', 'route_decision_id': 'route_decision',
             'account_id': 'account', 'plan_id': 'plan', 'policy_decision_id': 'policy_decision',
             'session_id': 'session', 'handoff_from': 'execution'}
    _MIN1 = ('attempt',)
    _CHOICES = {'exit_reason': ('ok', 'error', 'killed', 'lost', 'abandoned', 'rejected',
                                'handoff'),
                'stop_reason': STOP_REASONS, 'failure': FAILURES,
                'served_level': PROVENANCE_LEVELS,
                'report_status': ('report_invalid', 'report_missing')}
    _NONNEG = ('process_seq', 'hook_seq', 'stream_offset')
    _TYPED = {'charged': 'bool', 'pid': 'int', 'exit_code': 'int', 'hook_token_hash': 'str',
              'broker_token_hash': 'str', 'plan_digest': 'str', 'started_at': 'str',
              'ended_at': 'str'}
    id: str
    task_id: str
    mission_id: str
    attempt: int = 1
    harness_id: str = None
    # where it runs and why (P10): the decision, and its choice denormalised
    # for queries; `account_id` None is the harness's own account
    route_decision_id: str = None
    account_id: str = None
    model: str = None
    effort: str = None
    # the process (pid + creation time guards against PID reuse) and its end
    pid: int = None
    create_time: object = None
    exit_reason: str = None
    exit_code: int = None
    summary: str = ''           # reported by the harness; never the completion signal
    # SQQ-2 (Q277): an ok end whose hand-back lacks a labelled field, or has none; flag only
    report_status: str = None
    # Q321 (MR-4): the coordinator's waiver of that incomplete hand-back, with its reason
    handback_waiver: str = None
    # P11 (p11-design-gate §6, §7, §20): the binding it was dispatched under,
    # where it runs, its processes (the row holds the current one; history is
    # the registry and one `execution.started` per process), the hook's token
    # hash and last served request, the stream offset Core has read to, the
    # latest cumulative usage, the adapter's opaque state, and how it ended
    plan_id: str = None
    plan_digest: str = None
    policy_decision_id: str = None
    workdir: str = None
    branch: str = None
    process_seq: int = 0
    hook_token_hash: str = None
    # PV-20 (PV20-08 §1): the sha256 of this process generation's provider broker
    # token, None when it has none; cleared on every end path with the hook's
    broker_token_hash: str = None
    hook_seq: int = 0
    stream_offset: int = 0
    usage: dict = None
    adapter_state: dict = None
    stop_reason: str = None
    failure: str = None
    # False: an end the task does not own (a stop, a resource) spends no attempt (D9)
    charged: bool = None
    started_at: str = None
    ended_at: str = None
    # ADR-0055 clause 5: {kept, condition, from}, written before its first process
    session_choice: dict = None
    # P12 (p12-design-gate §6, §10.1): the headless session it ran in, the
    # execution it continues after a hand-off, and its last context pressure
    session_id: str = None
    handoff_from: str = None
    pressure: float = None
    # P21 (ADR-0047 §2, §5): the basis `pressure` was read from (its quality is
    # derived at read time, execution/pressure.py), and the measured digest of
    # the workdir at the end (None: not measurable — the guard's no progress)
    context: dict = None
    end_state_digest: str = None
    # P20 (ADR-0049, D6): the artifact recording what its settings sources load
    inventory_sha256: str = None
    # PV-20 (T-035): Core's isolation decision, written once at the first
    # preparation. A decision, never evidence that confinement happened; None
    # is unknown (never prepared, or prepared before the field existed)
    isolated: bool = None
    # PV-20 K2 (T-049 §2): the commit its seed was built from, written once at the
    # first preparation; the only base any later step may use. None: not seeded
    seed_revision: str = None
    # PV-20 K3 (T-051 §5): the commit Core imported its workspace as, written once by
    # its end transaction. None: no import (never seeded, or refused: §7)
    import_revision: str = None
    # P21 (ADR-0031 §6, p21-design-gate D4): the model served and how that is known
    # (`served_level`); `model_revision` is the exact id a SERVED or BILLED source
    # reported, None while only the request is known
    served_model: str = None
    served_level: str = None
    model_revision: str = None
    # P21 (p21-design-gate D6): the last hook request Core judged for it, as the
    # activity chip shows it - {action_class, label, decision, seq}; never raw input
    current_action: dict = None
    state: str = None

    def _check(self):
        if self.started_at and self.ended_at and _instant(self.ended_at) < _instant(self.started_at):
            raise ValueError('Execution.ended_at is before started_at')
        if self.pressure is not None and not finite_number(self.pressure):
            raise ValueError('Execution.pressure is a finite number: %r' % (self.pressure,))
        if self.inventory_sha256 is not None and not _hex64(self.inventory_sha256):
            raise ValueError('Execution.inventory_sha256 names an artifact (a sha256)')
        if self.isolated is not None and not isinstance(self.isolated, bool):
            raise ValueError('Execution.isolated is a bool or None')
        if self.seed_revision is not None and not (
                isinstance(self.seed_revision, str) and SEED_REVISION.fullmatch(self.seed_revision)):
            raise ValueError('Execution.seed_revision is a commit id')
        if self.import_revision is not None and not (
                isinstance(self.import_revision, str)
                and re.fullmatch(r'[0-9a-f]{40}', self.import_revision)):
            raise ValueError('Execution.import_revision is a commit id in a SHA-1 store')


#: How a Session came to exist (p12-design-gate D1): the one an execution ran in,
#: one Archeus launched for the user, or one the user registered.
SESSION_MODES = ('headless', 'interactive_attached', 'manual')
CHECKPOINT_TRIGGERS = ('task_boundary', 'pressure', 'account_change', 'pause', 'failure',
                       'user')


@entity
class Session(Entity):
    """A provider conversation (domain-model §7.5; p12-design-gate §6, §20): one
    harness, one account (None: the harness's own home), one provider session.
    Infrastructure: it owns no work, and its fields are cursors into current
    state (`mission_id`, `last_seen_seq`, `context_package_id`), never copies."""
    _ID = 'session'
    _STATE = ('state', 'session')
    _TEXT = ('harness_id', 'cwd')
    _ONE_LINE = ('cwd', 'transcript_path', 'title')
    _MAX_LEN = {'cwd': 4096, 'transcript_path': 4096, 'title': 200}
    _WRITE_CAP = ('cwd', 'transcript_path', 'title')
    _REFS = {'workspace_id': 'workspace', 'account_id': 'account', 'project_id': 'project',
             'mission_id': 'mission',
             'handoff_from_session_id': 'session', 'execution_id': 'execution',
             'context_package_id': 'context_package'}
    _CHOICES = {'mode': SESSION_MODES}
    _NONNEG = ('last_seen_seq', 'launch_seq', 'launched_seq', 'launch_claimed_seq')
    _TYPED = {'id': 'str', 'harness_id': 'str', 'workspace_id': 'str', 'cwd': 'str',
              'mode': 'str', 'account_id': 'str', 'project_id': 'str', 'mission_id': 'str',
              'provider_session_ref': 'str', 'transcript_path': 'str', 'model': 'str',
              'effort': 'str', 'permission_mode': 'str',
              'handoff_from_session_id': 'str', 'handoff_request': 'str',
              'handoff_artifact_sha': 'str', 'execution_id': 'str', 'last_seen_seq': 'int',
              'context_package_id': 'str', 'last_request': 'str', 'launch_seq': 'int',
              'launched_seq': 'int', 'launch_claimed_seq': 'int', 'launch_error': 'str',
              'started_at': 'str', 'last_active_at': 'str', 'closed_reason': 'str',
              'title': 'str', 'archived_at': 'str', 'deleting_at': 'str',
              'deleted_at': 'str', 'delete_error': 'str', 'state': 'str'}
    id: str
    harness_id: str
    workspace_id: str
    cwd: str
    mode: str
    account_id: str = None
    project_id: str = None
    mission_id: str = None
    provider_session_ref: str = None
    transcript_path: str = None
    # what a resume reopens on, in the harness's own vocabulary (ADR-0023)
    model: str = None
    effort: str = None
    permission_mode: str = None     # how it asks; None: the account's own
    # lineage: the session this one was handed off from, and the request that did it
    handoff_from_session_id: str = None
    handoff_request: str = None
    handoff_artifact_sha: str = None
    # headless: the execution that ran in it
    execution_id: str = None
    # the session's own cursor into the event log, and the package it was last given
    last_seen_seq: int = 0
    context_package_id: str = None
    # the request id of the last resume (a duplicate changes nothing, D10); not
    # named for the word the domain keeps out of fields (domain-model §1 rule 7)
    last_request: str = None
    # launches: a post-commit side effect, never replayed by a restarted Core
    launch_seq: int = 0
    launched_seq: int = 0
    # the launch one request has claimed (T-116): a launch opens one terminal however
    # many requests carry it
    launch_claimed_seq: int = 0
    launch_error: str = None
    started_at: str = None
    last_active_at: str = None
    closed_reason: str = None
    # the user's own curation: Archeus's records only, never the harness's files
    title: str = None
    archived_at: str = None
    # deleting the conversation: asked, then done or why not. The row itself stays
    deleting_at: str = None
    deleted_at: str = None
    delete_error: str = None
    state: str = None

    def _check(self):
        if self.mode == 'headless' and self.execution_id is None:
            raise ValueError('a headless session names the execution it ran')
        if self.launched_seq > self.launch_seq:
            raise ValueError('a session cannot have launched more than it was asked to')
        if self.launch_claimed_seq > self.launch_seq:
            raise ValueError('a session cannot claim a launch it was not asked for')


@entity
class Checkpoint(Entity):
    """Core-derived history of one ended execution (domain-model §7.6;
    p12-design-gate §8): immutable, never read to decide a state; its rendering
    is the next execution's prompt suffix."""
    _ID = 'checkpoint'
    _CHOICES = {'trigger': CHECKPOINT_TRIGGERS}
    _REFS = {'execution_id': 'execution', 'mission_id': 'mission', 'task_id': 'task',
             'session_id': 'session', 'plan_id': 'plan', 'context_package_id': 'context_package'}
    _NONNEG = ('as_of_seq',)
    _TYPED = {'id': 'str', 'execution_id': 'str', 'mission_id': 'str', 'trigger': 'str',
              'task_id': 'str', 'session_id': 'str', 'plan_id': 'str', 'plan_version': 'int',
              'as_of_seq': 'int', 'objective': 'str', 'next_action': 'str',
              'context_package_id': 'str', 'artifact_sha': 'str', 'usage': 'dict'}
    id: str
    execution_id: str
    mission_id: str
    trigger: str
    task_id: str = None
    session_id: str = None
    plan_id: str = None
    plan_version: int = None
    as_of_seq: int = 0
    objective: str = ''
    constraints: tuple = ()
    success_criteria: tuple = ()
    completed_steps: tuple = ()
    files_changed: tuple = ()
    decisions: tuple = ()
    open_problems: tuple = ()
    verification: tuple = ()
    next_action: str = ''
    context_package_id: str = None
    artifact_sha: str = None
    usage: dict = None


#: P13 evidence vocabulary (p13-design-gate §8)
CHECK_KINDS = ('command', 'git', 'state')
CHECK_RESULTS = ('pass', 'fail', 'error', 'skip')
CRITERION_RESULTS = ('satisfied', 'failed', 'unknown')
REVIEW_LISTS = ('requirements_met', 'requirements_missing', 'risks', 'regressions', 'follow_up')


@entity
class Verification(Entity):
    _ID = 'verification'
    _STATE = ('state', 'verification')
    _CHOICES = {'verifier': ('code', 'research', 'document', 'presentation',
                             'automation', 'generic_human')}
    _REFS = {'plan_id': 'plan'}
    # what it is bound to (p13-design-gate §8.2, §9): fixed when it starts
    _FROZEN = ('subject', 'verifier', 'plan_id', 'criterion', 'execution_id', 'revision',
               'base_revision', 'workspace', 'performed_by', 'verifier_version')
    _TYPED = {'id': 'str', 'subject': 'ref', 'verifier': 'str', 'independent': 'bool',
              'plan_id': 'str', 'criterion': 'int', 'execution_id': 'str', 'revision': 'str',
              'base_revision': 'str', 'workspace': 'str', 'performed_by': 'dict',
              'verifier_version': 'str', 'criteria': 'list', 'provenance': 'dict',
              'errors': 'int', 'error': 'str', 'holds_mission': 'bool', 'decided_by': 'str',
              'note': 'str', 'state': 'str'}
    id: str
    subject: Ref
    verifier: str
    independent: bool = False
    # the plan in force when it ran: a verification counts for that plan only
    plan_id: str = None
    # for a mission: the index of the success criterion it checks
    criterion: int = None
    # P13: the execution whose end moved the task to VERIFYING (task rows only)
    execution_id: str = None
    # the commit observed (after the snapshot commit), or None: no repository
    revision: str = None
    base_revision: str = None
    workspace: str = None
    # the verified execution's routed identity, copied from its rows (§22)
    performed_by: dict = None
    verifier_version: str = None
    # each {name, kind: command|git|state, argv?, result: pass|fail|error|skip, exit_code?,
    # duration_ms?, output_sha256?, output_bytes?, truncated?, detail, findings?, baseline?}
    checks: tuple = ()
    # each {index, text, check: automatic|human, result: satisfied|failed|unknown}
    criteria: tuple = ()
    # the stream's reported model against the routed one (§22)
    provenance: dict = None
    # ERROR outcomes of this row, the last reason, and whether it holds the mission
    errors: int = 0
    error: str = None
    holds_mission: bool = False
    # a human's decision (AWAITING_HUMAN): the principal and their note
    decided_by: str = None
    note: str = None
    state: str = None

    def _check(self):
        if not isinstance(self.subject, Ref) or self.subject.kind not in ('task', 'mission'):
            raise ValueError('a verification is of a task or a mission')
        if (self.criterion is not None) != (self.subject.kind == 'mission'):
            raise ValueError('a mission verification names its criterion; a task one does not')
        if self.criterion is not None and not (
                isinstance(self.criterion, int) and not isinstance(self.criterion, bool)
                and self.criterion >= 0):
            raise ValueError('Verification.criterion is an index >= 0: %r' % (self.criterion,))
        if self.execution_id is not None and (self.subject.kind != 'task'
                                              or not ids.is_id(self.execution_id, 'execution')):
            raise ValueError('Verification.execution_id is an execution of a task subject')
        for c in self.checks:
            if not (isinstance(c, dict) and isinstance(c.get('name'), str)
                    and c.get('kind') in CHECK_KINDS and c.get('result') in CHECK_RESULTS):
                raise ValueError('a check is {name, kind: %s, result: %s, ...}: %r'
                                 % ('|'.join(CHECK_KINDS), '|'.join(CHECK_RESULTS), c))
            argv = c.get('argv')
            if argv is not None and not (isinstance(argv, (list, tuple))
                                         and all(isinstance(a, str) for a in argv)):
                raise ValueError('a check argv is a list of strings: %r' % (argv,))
            sha = c.get('output_sha256')
            if sha is not None and not _hex64(sha):
                raise ValueError('a check output is a sha256 artifact id: %r' % (sha,))
        for c in self.criteria:
            index = c.get('index') if isinstance(c, dict) else None
            if not (isinstance(c, dict) and c.get('result') in CRITERION_RESULTS
                    and c.get('check') in CRITERION_CHECKS and isinstance(c.get('text'), str)
                    and (index is None or (isinstance(index, int) and not isinstance(index, bool)
                                           and index >= 0))):
                raise ValueError('a criterion reading is {index, text, check, result: %s}: %r'
                                 % ('|'.join(CRITERION_RESULTS), c))
        if not (isinstance(self.errors, int) and not isinstance(self.errors, bool)
                and self.errors >= 0):
            raise ValueError('Verification.errors is an integer >= 0')


@entity
class Review(Entity):
    _ID = 'review'
    _STATE = ('state', 'review')
    _TEXT = ('reviewer',)
    _MAX_LEN = {'summary': 10_000}
    _CHOICES = {'verdict': ('accept', 'changes_requested', 'reject')}
    _REFS = {'mission_id': 'mission', 'plan_id': 'plan', 'route_decision_id': 'route_decision',
             'principal_id': 'principal'}
    _TYPED = {'id': 'str', 'mission_id': 'str', 'reviewer': 'str', 'independent': 'bool',
              'verdict': 'str', 'plan_id': 'str', 'summary': 'str', 'route_decision_id': 'str',
              'reviewer_resource': 'dict', 'principal_id': 'str', 'state': 'str',
              'dropped': 'list'}
    id: str
    mission_id: str
    reviewer: str
    independent: bool = False
    verdict: str = None
    plan_id: str = None         # the plan whose result was reviewed
    # P13 (domain-model §7.7): what the reviewer found, each a list of strings
    requirements_met: tuple = ()
    requirements_missing: tuple = ()
    risks: tuple = ()
    regressions: tuple = ()
    follow_up: tuple = ()
    summary: str = ''
    # Q433: objections the check did not confirm, each {list, objection, reason}
    dropped: tuple = ()
    # a model review: its own call's decision and the resource it ran on; a
    # user review: the principal (p13-design-gate §14.4)
    route_decision_id: str = None
    reviewer_resource: dict = None
    principal_id: str = None
    state: str = None

    def _check(self):
        for k in REVIEW_LISTS:
            if not all(isinstance(x, str) for x in getattr(self, k)):
                raise ValueError('Review.%s is a list of strings' % k)
        if not all(isinstance(x, dict) and set(x) == {'list', 'objection', 'reason'}
                   and all(isinstance(v, str) for v in x.values()) for x in self.dropped):
            raise ValueError('Review.dropped is a list of {list, objection, reason}')


@entity
class Feedback(Entity):
    """History (domain-model §7.8): promoting it into a PREFERENCE or LESSON is
    an explicit step that yields a CANDIDATE."""
    _ID = 'feedback'
    _CHOICES = {'signal': ('positive', 'negative', 'correction')}
    _REFS = {'principal_id': 'principal', 'promoted_knowledge_id': 'knowledge_item'}
    _TYPED = {'id': 'str', 'signal': 'str', 'text': 'str', 'workspace_id': 'str',
              'project_id': 'str', 'principal_id': 'str', 'promoted_knowledge_id': 'str'}
    id: str
    subject: Ref
    signal: str
    text: str = ''
    workspace_id: str = None
    project_id: str = None
    principal_id: str = None
    promoted_knowledge_id: str = None


@entity
class Artifact(Entity):
    """Content-addressed: the id IS the sha256."""
    _TEXT = ('media_type',)
    _NONNEG = ('size',)
    _TYPED = {'id': 'str', 'media_type': 'str', 'size': 'int'}
    id: str
    media_type: str
    size: int

    def _check(self):
        if not _hex64(self.id):
            raise ValueError('an artifact id is its lowercase hex sha256')


#: What an execution's artifact is (ADR-0034 §1).
ARTIFACT_KINDS = ('architecture', 'plan', 'patch', 'report', 'test_result', 'review',
                  'checkpoint', 'transcript_excerpt')


@entity
class ArtifactRecord(Entity):
    """Who produced an artifact (ADR-0034 §1; domain-model §7.9 `produced_by`,
    `label`; P21 D5). A row of its own because an Artifact is content-addressed:
    the same bytes from two producers are one Artifact and two records.
    Immutable: no command edits it."""
    _ID = 'artifact_record'
    _CHOICES = {'kind': ARTIFACT_KINDS}
    _REFS = {'task_id': 'task', 'mission_id': 'mission'}
    _TYPED = {'id': 'str', 'artifact_id': 'str', 'kind': 'str', 'task_id': 'str',
              'mission_id': 'str', 'label': 'str'}
    id: str
    artifact_id: str
    produced_by: Ref
    kind: str
    task_id: str = None
    mission_id: str = None
    label: str = ''

    def _check(self):
        if not _hex64(self.artifact_id):
            raise ValueError('ArtifactRecord.artifact_id names an artifact (a sha256)')
        if self.produced_by.kind != 'execution' or not ids.is_id(self.produced_by.id,
                                                                 'execution'):
            raise ValueError('an artifact is produced by an execution (ADR-0034 §1): %r'
                             % (self.produced_by,))


#: What a context package can be assembled for (p5-design-gate §3).
CONTEXT_SUBJECTS = ('mission', 'project', 'message')


@entity
class ContextPackage(Entity):
    """An assembled context package (context-and-knowledge §2.3). Immutable: no
    state machine and no command that edits it; a new assembly is a new row.
    Items are references with provenance and reasons, never copies of what they
    point at (the rendering is its first consumer's, P7)."""
    _ID = 'context_package'
    _CHOICES = {'subject_kind': CONTEXT_SUBJECTS}
    _NONNEG = ('as_of_seq',)
    _TYPED = {'id': 'str', 'workspace_id': 'str', 'subject_kind': 'str', 'subject_id': 'str',
              'project_id': 'str', 'as_of_seq': 'int', 'as_of_at': 'str', 'query': 'str',
              'budget': 'dict', 'scoring': 'dict'}
    id: str
    workspace_id: str
    subject_kind: str
    subject_id: str
    project_id: str = None
    as_of_seq: int = 0
    as_of_at: str = None
    query: str = ''
    levels: tuple = ()
    budget: dict = None
    scoring: dict = None
    items: tuple = ()
    excluded: tuple = ()
    conflicts: tuple = ()
    assumptions: tuple = ()
    missing_information: tuple = ()

    def _check(self):
        if not ids.is_id(self.subject_id, self.subject_kind):
            raise ValueError('ContextPackage.subject_id is not a %s id' % self.subject_kind)


# ── resources (domain-model §8) ─────────────────────────────────────────────

#: What one of Archeus's own calls is for (resource-router §3; ADR-0022).
CALL_PURPOSES = ('knowledge_extraction', 'lesson', 'generation', 'brain', 'planner', 'review')
#: A provider-terms answer (ADR-0021).
TERMS = ('unknown', 'permitted', 'refused')
#: How an account authenticates (domain-model §8.2).
AUTH_KINDS = ('subscription_oauth', 'api_key', 'provider_proxy')
#: The provider windows a usage snapshot reports (domain-model §8.5).
USAGE_WINDOWS = ('5h', '7d', 'monthly')


@entity
class ProviderTerms(Entity):
    """The user's ADR-0021 answer for one harness: may Archeus make real
    automated headless calls on its accounts, and rotate across several
    subscriptions of it. `unknown` is the default and blocks exactly as
    `refused` does; only an explicit decision by the user changes it."""
    _CHOICES = {'headless': TERMS, 'rotation': TERMS}
    _TYPED = {'id': 'str', 'headless': 'str', 'rotation': 'str', 'note': 'str'}
    id: str                     # the harness id
    headless: str = 'unknown'
    rotation: str = 'unknown'
    note: str = ''

    def _check(self):
        if not _HARNESS_ID.fullmatch(self.id):
            raise ValueError('ProviderTerms.id is a harness id: %r' % self.id)

_HARNESS_ID = re.compile(r'[a-z][a-z0-9_]*(:[A-Za-z0-9_.-]+)?')


@entity
class Harness(Entity):
    _STATE = ('state', 'harness')
    _CHOICES = {'enforcement': ('hook', 'sandbox', 'none')}
    _TYPED = {'id': 'str', 'enforcement': 'str', 'state': 'str'}
    id: str
    enforcement: str = 'none'
    state: str = None

    def _check(self):
        if not _HARNESS_ID.fullmatch(self.id):
            raise ValueError('harness id %r (e.g. claude_code, generic_cli:aider)' % self.id)


@entity
class Account(Entity):
    """An authenticated instance of a harness (domain-model §8.2): one config
    dir, one home, one API key. `node_id` None is the local node, the only one
    V1 has (ADR-0008). `home_ref` is opaque to Core except for display and for
    the adapter that runs on it. `home_key` is its canonical form (ADR-0048
    D-25.2): one registered account per home, and neither ever changes."""
    _ID = 'account'
    _STATE = ('health', 'account_health')
    _TEXT = ('harness_id', 'label')
    _CHOICES = {'auth_kind': AUTH_KINDS}
    _REFS = {'node_id': 'execution_node'}
    _FROZEN = ('harness_id', 'auth_kind', 'node_id', 'home_ref', 'home_key')
    _TYPED = {'id': 'str', 'harness_id': 'str', 'label': 'str', 'auth_kind': 'str',
              'node_id': 'str', 'home_ref': 'str', 'home_key': 'str', 'limited_until': 'str',
              'health': 'str'}
    id: str
    harness_id: str
    label: str
    auth_kind: str
    node_id: str = None
    home_ref: str = None
    home_key: str = None
    # LIMITED until this instant (P11: a provider limit, state-machines §9)
    limited_until: str = None
    health: str = None

    def _check(self):
        if not _HARNESS_ID.fullmatch(self.harness_id):
            raise ValueError('Account.harness_id is a harness id: %r' % self.harness_id)


@entity
class Model(Entity):
    _TEXT = ('family',)
    _CHOICES = {'tier': ('large', 'mid', 'small')}
    _MIN1 = ('context_window',)
    _TYPED = {'id': 'str', 'family': 'str', 'tier': 'str', 'context_window': 'int'}
    id: str
    family: str
    tier: str
    context_window: int


@entity
class ModelOffer(Entity):
    _TEXT = ('model_id',)
    _REFS = {'account_id': 'account'}
    _TYPED = {'account_id': 'str', 'model_id': 'str', 'available': 'bool'}
    account_id: str
    model_id: str
    available: bool = True


#: What a ResourcePolicy's `budgets` may hold (resource-router §4: the ledger
#: governs an account with no readable window).
BUDGET_KEYS = ('tokens_per_day', 'cost_per_day', 'concurrency')
#: How an account may be consumed (ADR-0041 §1): protection before ordering.
CONSUMPTION = ('normal', 'last_resort', 'explicit_only')


@entity
class ResourcePolicy(Entity):
    """Priority and allocation of one account (domain-model §8.4). Allocation
    is a CEILING on the provider-reported window, never a share Archeus must
    use (resource-router §4)."""
    _ID = 'resource_policy'
    _CHOICES = {'fallback': ('allow', 'ask', 'deny'), 'consumption': CONSUMPTION}
    _REFS = {'account_id': 'account'}
    _NONNEG = ('allocation_pct', 'reserve_pct', 'brain_reserve_pct')
    _MIN1 = ('priority',)
    _FROZEN = ('account_id',)
    _TYPED = {'id': 'str', 'account_id': 'str', 'priority': 'int', 'allocation_pct': 'int',
              'reserve_pct': 'int', 'brain_reserve_pct': 'int', 'fallback': 'str',
              'budgets': 'dict', 'consumption': 'str'}
    id: str
    account_id: str
    priority: int = 1
    allocation_pct: int = 100
    reserve_pct: int = 0
    brain_reserve_pct: int = 0
    fallback: str = 'ask'
    budgets: dict = None
    project_allow: tuple = ()
    project_deny: tuple = ()
    consumption: str = 'normal'

    def _check(self):
        if self.allocation_pct > 100:
            raise ValueError('allocation_pct is a share of the provider window (<= 100)')
        if self.reserve_pct + self.brain_reserve_pct > self.allocation_pct:
            raise ValueError('reserves exceed the allocation: nothing would ever route here')
        for k, v in (self.budgets or {}).items():
            if k not in BUDGET_KEYS or not (finite_number(v) and v >= 0):
                raise ValueError('a budget is one of %s, a number >= 0: %r' % (BUDGET_KEYS,
                                                                            {k: v}))
        for p in self.project_allow + self.project_deny:
            if not ids.is_id(p, 'project'):
                raise ValueError('a project restriction names a project id: %r' % (p,))


#: What an execution may be let load from its settings sources (ADR-0049; P20 D6),
#: and, kind `context`, what Archeus may add to a project's agents' prompts (T-1093),
#: and, kind `verify`, what Core may also run when it verifies a project's work
OPT_IN_KINDS = ('source', 'plugin', 'mcp', 'context', 'verify')
#: `injection`: the mission's context package rendered into each execution's prompt;
#: `review_rules`: the project's REVIEW.md in its reviews (T-1106)
CONTEXT_OPT_INS = ('injection', 'review_rules')
#: `baseline`: a failed test command is run again in a checkout of the base revision,
#: one more checkout per verification (T-1068, owner decision 113)
VERIFY_OPT_INS = ('baseline',)
#: The settings source each owner holds (D6): the account home is the account's;
#: a project's committed `.claude/` and its local settings are the project's
SOURCE_OWNERS = {'account': ('user',), 'project': ('project', 'local')}
#: a plugin (`name@marketplace`) or MCP server name: never a path
_OPT_IN_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.@-]{0,127}')
_SHA256 = re.compile(r'[0-9a-f]{64}')


@entity
class OptIn(Entity):
    """One thing an account's or a project's executions are let load again
    (ADR-0049 §2, P20 D6): a settings source, a plugin or an MCP server.
    Exactly one owner. Set only by a user device through a command; a change is
    the same row's next version (`opted_in` False is an opt-out), never a new
    row, so the history is the row's events."""
    _ID = 'opt_in'
    _TEXT = ('name',)
    _CHOICES = {'kind': OPT_IN_KINDS}
    _REFS = {'account_id': 'account'}
    _FROZEN = ('account_id', 'project_id', 'kind', 'name')
    _TYPED = {'id': 'str', 'kind': 'str', 'name': 'str', 'account_id': 'str',
              'project_id': 'str', 'opted_in': 'bool', 'digest': 'str'}
    id: str
    kind: str
    name: str
    account_id: str = None
    project_id: str = None
    opted_in: bool = True
    #: a project's MCP opt-in pins its .mcp.json: the sha256 of the file's bytes when
    #: approved. A file that changed no longer carries the opt-in (owner item 76)
    digest: str = None

    @property
    def owner(self):
        return 'account' if self.account_id is not None else 'project'

    def _check(self):
        if (self.account_id is None) == (self.project_id is None):
            raise ValueError('an opt-in has exactly one owner: an account or a project')
        if not isinstance(self.opted_in, bool):
            raise ValueError('OptIn.opted_in is a boolean')
        if self.digest is not None and not (isinstance(self.digest, str)
                                            and _SHA256.fullmatch(self.digest)):
            raise ValueError('an opt-in pins a sha256 hex digest, not %r' % (self.digest,))
        if self.digest is not None and (self.kind != 'mcp' or self.owner != 'project'):
            raise ValueError('only a project MCP opt-in pins a digest')
        if not _OPT_IN_NAME.fullmatch(self.name) or '..' in self.name:
            raise ValueError('an opt-in names a source, plugin or MCP server, never a path: %r'
                             % self.name)
        if self.kind == 'source' and self.name not in SOURCE_OWNERS[self.owner]:
            raise ValueError('a %s holds the %s settings source(s), not %r' % (
                self.owner, ' and '.join(SOURCE_OWNERS[self.owner]), self.name))
        if self.kind == 'context' and (self.owner != 'project'
                                       or self.name not in CONTEXT_OPT_INS):
            raise ValueError("a context opt-in is a project's, one of %s: not %s %r" % (
                ', '.join(CONTEXT_OPT_INS), self.owner, self.name))
        if self.kind == 'verify' and (self.owner != 'project'
                                      or self.name not in VERIFY_OPT_INS):
            raise ValueError("a verify opt-in is a project's, one of %s: not %s %r" % (
                ', '.join(VERIFY_OPT_INS), self.owner, self.name))


@entity
class UsageSnapshot(Entity):
    """What the provider reported for one window of one account, when (observed
    truth, domain-model §8.5). `scripted` is the fake usage feed's, as a
    FakeCaller is scripted: unrestricted for testing."""
    _ID = 'usage_snapshot'
    _CHOICES = {'window': USAGE_WINDOWS,
                'source': ('usage_api', 'rate_limit_headers', 'rollout_file', 'scripted')}
    _REFS = {'account_id': 'account'}
    _TEXT = ('observed_at',)
    _FROZEN = FROZEN_ALL
    _TYPED = {'id': 'str', 'account_id': 'str', 'window': 'str', 'source': 'str',
              'observed_at': 'str', 'resets_at': 'str'}
    id: str
    account_id: str
    window: str
    utilisation_pct: float
    source: str
    observed_at: str
    resets_at: str = None

    def _check(self):
        if not (finite_number(self.utilisation_pct) and self.utilisation_pct >= 0):
            raise ValueError('utilisation_pct must be a number >= 0')


#: What a ledger row's figures are (ADR-0048 §3): the harness's own total for
#: that consumer, a lower bound (it ended without its total), or nothing.
LEDGER_BASIS = ('reported_total', 'partial', 'none')


@entity
class UsageLedger(Entity):
    """What Archeus itself consumed, attributable to the RouteDecision that
    chose where it ran (P10): every row names it. A row for one of Archeus's
    own calls has no execution (ADR-0022); an execution's row names both. The
    account is the registered one when the decision chose one, else
    `account_ref` names the harness's own account it ran on."""
    _ID = 'usage_ledger'
    _REFS = {'execution_id': 'execution', 'account_id': 'account',
             'route_decision_id': 'route_decision'}
    _CHOICES = {'basis': LEDGER_BASIS}
    _FIGURES = ('tokens_in', 'tokens_out', 'cache_read', 'cache_write')
    _FROZEN = ('execution_id', 'route_decision_id', 'account_id', 'account_ref')
    _TYPED = {'id': 'str', 'execution_id': 'str', 'route_decision_id': 'str',
              'account_id': 'str', 'account_ref': 'str', 'tokens_in': 'int',
              'tokens_out': 'int', 'cache_read': 'int', 'cache_write': 'int', 'basis': 'str'}
    id: str
    execution_id: str = None
    route_decision_id: str = None
    account_id: str = None
    account_ref: str = None
    # None: not reported, never 0 (ADR-0048 D-25.3)
    tokens_in: int = None
    tokens_out: int = None
    cache_read: int = None
    cache_write: int = None
    cost_usd: float = None
    # a row written before the basis existed never said it was the total
    basis: str = 'partial'

    def _check(self):
        if self.route_decision_id is None:
            raise ValueError('a usage row belongs to the route decision that chose where it '
                             'ran')
        for f in self._FIGURES:
            v = getattr(self, f)
            if v is not None and not (isinstance(v, int) and not isinstance(v, bool) and v >= 0):
                raise ValueError('UsageLedger.%s must be an integer >= 0 or None: %r' % (f, v))
        c = self.cost_usd
        if c is not None and not (finite_number(c) and c >= 0):
            raise ValueError('UsageLedger.cost_usd must be a finite amount >= 0 or None: %r' % (c,))


#: How a routing decision ended (resource-router §5, §7).
ROUTE_RESULTS = ('selected', 'fallback', 'ask', 'blocked')


@entity
class RouteDecision(Entity):
    """One routing decision (domain-model §8.6): what was asked
    (`requirements`), everything it was decided from (`input_snapshot`, which
    replays it), every candidate with the step that eliminated it, and the
    (harness, account, model) chosen. Subjects: `archeus_call` with its purpose
    (ADR-0022) and `task` (an authorised task, `policy_decision_id` the P9
    decision that authorised it). `outcome` — how an own call ended — is
    written once; every other field is frozen: a later decision is a new row."""
    _ID = 'route_decision'
    _CHOICES = {'purpose': CALL_PURPOSES, 'decided_by': ('pre_router', 'router'),
                'result': ROUTE_RESULTS}
    _REFS = {'context_package_id': 'context_package', 'mission_id': 'mission',
             'task_id': 'task', 'account_id': 'account',
             'policy_decision_id': 'policy_decision'}
    _FROZEN = ('subject', 'selected', 'explanation', 'purpose', 'decided_by', 'workspace_id',
               'project_id', 'source', 'requirements', 'candidates', 'account_ref', 'model',
               'input_snapshot', 'context_package_id', 'mission_id', 'task_id', 'harness_id',
               'account_id', 'effort', 'result', 'fallback_from', 'policy_decision_id',
               'unblock_at', 'task_family', 'capability_snapshot')
    _TYPED = {'id': 'str', 'subject': 'ref', 'selected': 'str', 'explanation': 'str',
              'purpose': 'str', 'decided_by': 'str', 'workspace_id': 'str', 'project_id': 'str',
              'source': 'ref', 'requirements': 'dict', 'candidates': 'list',
              'account_ref': 'str', 'model': 'str',
              'input_snapshot': 'dict', 'context_package_id': 'str', 'outcome': 'dict',
              'mission_id': 'str', 'task_id': 'str', 'harness_id': 'str', 'account_id': 'str',
              'effort': 'str', 'result': 'str', 'policy_decision_id': 'str',
              'unblock_at': 'str', 'task_family': 'str', 'capability_snapshot': 'dict'}
    id: str
    subject: Ref
    # the chosen resource at its most specific level: the registered account's
    # id, else the harness id (its own account, `account_ref`); None: nothing
    selected: str = None
    explanation: str = ''
    purpose: str = None
    decided_by: str = None
    workspace_id: str = None
    project_id: str = None
    source: Ref = None
    requirements: dict = None
    candidates: tuple = ()
    account_ref: str = None
    model: str = None
    input_snapshot: dict = None
    context_package_id: str = None
    outcome: dict = None
    mission_id: str = None
    task_id: str = None
    harness_id: str = None
    account_id: str = None
    effort: str = None
    result: str = None
    fallback_from: tuple = ()
    policy_decision_id: str = None
    unblock_at: str = None
    # ADR-0033 §2 snapshot fields (P21): no task family exists before ADR-0032 (V1.x-O1)
    # and no evidence is read yet, so a decision records None and an empty snapshot
    task_family: str = None
    capability_snapshot: dict = None


@entity
class ExecutionNode(Entity):
    _ID = 'execution_node'
    _STATE = ('state', 'execution_node')
    _TEXT = ('name',)
    _CHOICES = {'kind': ('local', 'remote')}
    _TYPED = {'id': 'str', 'name': 'str', 'kind': 'str', 'state': 'str'}
    id: str
    name: str
    kind: str = 'local'
    state: str = None


# ── control (domain-model §9) ───────────────────────────────────────────────

#: Rule levels (p9-design-gate §4.1, D1). ACTION is an approval scope, never a
#: rule's: the most specific "rule" is a valid approval of the exact action.
SCOPE_LEVELS = ('GLOBAL', 'USER', 'WORKSPACE', 'PROJECT', 'MISSION', 'TASK')
POLICY_STAGES = ('plan', 'dispatch', 'action', 'start')
RULE_SOURCES = ('builtin', 'profile', 'user')


@entity
class PolicyRule(Entity):
    """One immutable rule revision (p9-design-gate §4.3, D17): a change is a
    retirement plus the next revision; only `retired_at` is ever written after
    the insert. GLOBAL is Core's own (built-in and profile rules, in code)."""
    _ID = 'policy_rule'
    _CHOICES = {'scope_level': SCOPE_LEVELS, 'action_class': RULE_CLASSES,
                'decision': DECISIONS, 'outside': ('ASK', 'DENY'), 'source': RULE_SOURCES}
    _REFS = {'supersedes_rule_id': 'policy_rule'}
    _MIN1 = ('revision',)
    _TYPED = {'locked': 'bool', 'note': 'str', 'scope_ref': 'str', 'retired_at': 'str',
              'match': 'dict', 'boundary': 'dict'}
    _FROZEN = ('scope_level', 'action_class', 'decision', 'scope_ref', 'locked', 'match',
               'boundary', 'outside', 'expires_at', 'source', 'note', 'revision',
               'supersedes_rule_id')
    id: str
    scope_level: str
    action_class: str
    decision: str
    scope_ref: str = None
    locked: bool = None           # None -> derived: DENY is always locked
    # when it applies (§6.1) and, for ALLOW_WITHIN_BOUNDARY, its limits (§6.2)
    match: dict = None
    boundary: dict = None
    outside: str = 'ASK'
    expires_at: str = None        # a temporary rule is ignored after it
    source: str = 'user'
    note: str = ''
    revision: int = 1
    supersedes_rule_id: str = None
    retired_at: str = None

    def _check(self):
        if self.locked is None:
            self._set('locked', self.decision == 'DENY')
        if self.decision == 'DENY' and not self.locked:
            raise ValueError('DENY is always locked')
        if (self.scope_level == 'GLOBAL') != (self.scope_ref is None):
            raise ValueError('a GLOBAL rule has no scope_ref; every other level names one')
        if self.scope_level == 'GLOBAL' and self.source == 'user':
            raise ValueError('GLOBAL rules are Core\'s own; a user rule starts at USER')
        if not (self.expires_at is None or isinstance(self.expires_at, str)):
            raise ValueError('PolicyRule.expires_at is a timestamp or null: %r'
                             % (self.expires_at,))
        if self.match is not None and not (isinstance(self.match, dict)
                                           and set(self.match) <= set(MATCH_KEYS)):
            raise ValueError('PolicyRule.match keys are %s: %r' % (MATCH_KEYS, self.match))
        if self.match is not None and not all(isinstance(w, str) for v in self.match.values()
                                              for w in (v if isinstance(v, list) else [v])):
            raise ValueError('PolicyRule.match values are strings or lists of strings: %r'
                             % (self.match,))
        if self.boundary is not None:
            if self.decision != 'ALLOW_WITHIN_BOUNDARY':
                raise ValueError('only ALLOW_WITHIN_BOUNDARY has a boundary')
            if not (isinstance(self.boundary, dict) and self.boundary
                    and set(self.boundary) <= set(BOUNDARY_KEYS)):
                raise ValueError('PolicyRule.boundary keys are %s: %r'
                                 % (BOUNDARY_KEYS, self.boundary))
            for k, v in self.boundary.items():      # the shapes rules.check_boundary reads
                if not (v in COST_BANDS if k == 'max_cost_band' else isinstance(v, (list, tuple))
                        and all(isinstance(s, str) and s for s in v)):
                    raise ValueError('PolicyRule.boundary.%s is %s: %r' % (
                        k, 'one of %s' % (COST_BANDS,) if k == 'max_cost_band'
                        else 'a list of non-empty strings', v))
        elif self.decision == 'ALLOW_WITHIN_BOUNDARY':
            raise ValueError('ALLOW_WITHIN_BOUNDARY needs a boundary')


@entity
class PolicyDecision(Entity):
    """One evaluation, recorded with the move it justifies (p9-design-gate §9).
    Immutable: when policy changes a later evaluation is a NEW decision; this
    one keeps saying what was decided under the policy of its time."""
    _ID = 'policy_decision'
    _CHOICES = {'decision': DECISIONS, 'stage': POLICY_STAGES}
    _REFS = {'mission_id': 'mission', 'plan_id': 'plan', 'task_id': 'task',
             'execution_id': 'execution', 'approval_id': 'approval'}
    _FROZEN = FROZEN_ALL
    _TYPED = {'id': 'str', 'decision': 'str', 'reason': 'str', 'stage': 'str',
              'mission_id': 'str', 'plan_id': 'str', 'plan_version': 'int',
              'plan_digest': 'str', 'task_id': 'str', 'execution_id': 'str',
              'action_hash': 'str', 'outcome': 'str', 'cost': 'dict', 'profiles': 'dict',
              'estop': 'bool', 'principal': 'dict', 'policy_version': 'str',
              'engine_version': 'str', 'approval_id': 'str'}
    id: str
    decision: str
    action: Action = None         # the one action of an action-stage decision
    reason: str = ''
    stage: str = None
    subject: Ref = None
    mission_id: str = None
    plan_id: str = None
    plan_version: int = None
    plan_digest: str = None
    task_id: str = None
    execution_id: str = None
    action_hash: str = None
    # plan: auto_approved | needs_approval | denied; dispatch: covered | asked
    # | denied; action: allow | ask | deny
    outcome: str = None
    items: tuple = ()             # per item: decision, rules, boundary, checks, …
    matched_rules: tuple = ()     # full rule snapshots, in precedence order
    cost: dict = None
    profiles: dict = None
    estop: bool = False
    principal: dict = None
    policy_version: str = None
    engine_version: str = None
    approval_id: str = None


@entity
class Approval(Entity):
    """A decision a user device makes about one exact identity (§8). Its
    content is frozen at insert; the decision fields are written once, by the
    deciding transition."""
    _ID = 'approval'
    _STATE = ('state', 'approval')
    _REFS = {'requested_by': 'principal', 'mission_id': 'mission', 'plan_id': 'plan',
             'task_id': 'task', 'execution_id': 'execution',
             'policy_decision_id': 'policy_decision', 'decided_by': 'principal',
             'decided_policy_decision_id': 'policy_decision'}
    _CHOICES = {'kind': APPROVAL_KINDS,
                'decision': ('approve', 'reject', 'request_changes')}
    _TYPED = {'step_up': 'bool', 'plan_version': 'int', 'policy_version': 'str',
              'expires_at': 'str', 'presented': 'dict'}
    _FROZEN = ('kind', 'subject', 'action_hash', 'requested_by', 'step_up', 'mission_id',
               'plan_id', 'plan_version', 'plan_digest', 'task_id', 'execution_id',
               'presented', 'items', 'expires_at', 'policy_decision_id', 'policy_version')
    id: str
    subject: Ref
    action_hash: str
    requested_by: str
    step_up: bool = False
    kind: str = None              # None -> the subject's kind
    mission_id: str = None
    plan_id: str = None
    plan_version: int = None
    plan_digest: str = None
    task_id: str = None
    execution_id: str = None
    presented: dict = None
    items: tuple = ()             # what it covers, exactly (§8.4)
    expires_at: str = None
    policy_decision_id: str = None
    policy_version: str = None
    decision: str = None
    decided_by: str = None
    decided_at: str = None
    decision_note: str = None
    decided_policy_decision_id: str = None
    state: str = None

    def _check(self):
        if not (isinstance(self.action_hash, str) and _HEX64.fullmatch(self.action_hash)):
            raise ValueError('action_hash is the hex sha256 of the canonical action')
        if self.kind is None:
            self._set('kind', self.subject.kind)
        if self.kind not in APPROVAL_KINDS:
            raise ValueError('Approval.kind is one of %s: %r' % (APPROVAL_KINDS, self.kind))


@entity
class Automation(Entity):
    _ID = 'automation'
    _STATE = ('state', 'automation')
    _TEXT = ('name',)
    _ONE_LINE = ('name',)
    _MIN1 = ('max_depth', 'rate_limit')
    _NONNEG = ('armed_seq',)
    _REFS = {'principal_id': 'principal'}
    _TYPED = {'id': 'str', 'workspace_id': 'str', 'name': 'str', 'max_depth': 'int',
              'rate_limit': 'int', 'project_id': 'str', 'trigger': 'dict', 'template': 'dict',
              'principal_id': 'str', 'armed_seq': 'int', 'next_run_at': 'str', 'state': 'str'}
    id: str
    workspace_id: str
    name: str
    max_depth: int = 3
    rate_limit: int = 6
    project_id: str = None
    # P14 (p14-design-gate §7): {kind: event, type, where}; validated by
    # core/automation/matcher.py when written, never here
    trigger: dict = None
    # {title, objective, success_criteria?}: the mission it asks for
    template: dict = None
    # its own principal (kind `automation`, scope `create_mission`)
    principal_id: str = None
    # the outbox head when it was last enabled: it never fires for an earlier event
    armed_seq: int = 0
    # P21 slice H (D9): a schedule trigger's next due time, set when it is enabled
    # and moved past now by the transaction that claims its run (claim-and-advance)
    next_run_at: str = None
    state: str = None


@entity
class AutomationRun(Entity):
    _ID = 'automation_run'
    _STATE = ('state', 'automation_run')
    _REFS = {'automation_id': 'automation', 'mission_id': 'mission'}
    _NONNEG = ('triggering_event_seq', 'depth')
    # one decision about one event, fixed when claimed (p14-design-gate §7)
    _FROZEN = ('automation_id', 'triggering_event_seq', 'triggering_event_id', 'depth',
               'cause_chain', 'rationale')
    _TYPED = {'id': 'str', 'automation_id': 'str', 'triggering_event_seq': 'int',
              'triggering_event_id': 'str', 'depth': 'int', 'rationale': 'dict',
              'reason_code': 'str', 'reason': 'str', 'mission_id': 'str', 'state': 'str'}
    id: str
    automation_id: str
    triggering_event_seq: int
    triggering_event_id: str = None
    # the causal depth: the triggering event's + 1 (§10)
    depth: int = 1
    cause_chain: tuple = ()
    # which predicate matched which value
    rationale: dict = None
    # why it ended where it did: condition_false | rate_limited | depth_exceeded |
    # denied | allowed | mission_completed | mission_cancelled
    reason_code: str = None
    reason: str = None
    mission_id: str = None
    state: str = None


@entity
class MigrationRun(Entity):
    """One run over one snapshot of the old app (legacy-context-migration §6). Its
    id is derived from the snapshot's, so the same snapshot is the same run."""
    _ID = 'migration_run'
    _STATE = ('state', 'migration')
    _TEXT = ('tool_version', 'extracted_at')
    _NONNEG = ('records', 'schema_version')
    _TYPED = {'id': 'str', 'snapshot_id': 'str', 'manifest_sha': 'str', 'extracted_at': 'str',
              'tool_version': 'str', 'schema_version': 'int', 'records': 'int', 'state': 'str'}
    id: str
    snapshot_id: str            # the manifest's own id, without the time it was taken
    manifest_sha: str           # the artifact the manifest was read from
    extracted_at: str
    tool_version: str
    schema_version: int
    records: int                # how many source records the snapshot gives
    state: str = None

    def _check(self):
        if not (_hex64(self.snapshot_id) and _hex64(self.manifest_sha)):
            raise ValueError('MigrationRun names its snapshot and manifest by sha256')


@entity
class SourceRecord(Entity):
    """One file, or one logical record inside it, as a snapshot kept it (§8, §9):
    hashes and places, never the content. Only what does not depend on a run, so two
    snapshots share the record of what did not change. Immutable."""
    _ID = 'source_record'
    _TEXT = ('source_kind', 'record_kind', 'path', 'classification')
    _FROZEN = FROZEN_ALL
    _TYPED = {'id': 'str', 'source_kind': 'str', 'folder': 'str', 'path': 'str', 'store': 'str',
              'record_kind': 'str', 'record_key': 'str', 'category': 'str', 'format': 'str',
              'classification': 'str', 'status': 'str', 'reason': 'str', 'sha256': 'str',
              'blob': 'str', 'size': 'int', 'redacted': 'list', 'encoding': 'str',
              'parsed': 'str', 'observed_at': 'str'}
    id: str
    source_kind: str
    folder: str                 # the root it was found under, as shown (scrubbed)
    path: str
    store: str
    record_kind: str            # file, entity, relation, lesson, worklog-entry
    classification: str
    status: str
    record_key: str = ''
    category: str = None
    format: str = None
    reason: str = None
    sha256: str = None          # of the record's own source bytes, where it may be told
    blob: str = None            # the stored copy, when there is one
    size: int = None
    redacted: tuple = ()
    encoding: str = None
    parsed: str = None
    observed_at: str = None     # the old record's own time, never the import's


@entity
class RunSource(Entity):
    """That a run's snapshot holds a source record, and what was true of it there."""
    _ID = 'run_source'
    _REFS = {'run_id': 'migration_run', 'source_id': 'source_record'}
    _FROZEN = FROZEN_ALL
    _TYPED = {'id': 'str', 'run_id': 'str', 'source_id': 'str', 'at': 'str', 'mtime_ns': 'int',
              'file_sha256': 'str'}
    id: str
    run_id: str
    source_id: str
    at: str = ''                # the record's place inside its file
    mtime_ns: int = None
    file_sha256: str = None     # of the file that held it


#: Every entity class, for the tests that walk them all. `Event` is in events.py.
ENTITIES = tuple(c for c in list(globals().values())
                 if isinstance(c, type) and issubclass(c, Entity) and c is not Entity)
