"""Entity <-> row: the one codec every write and every read shares.

An entity table holds `id`, the fields promoted to columns, the row metadata
(`META`) and `body` — every other field as JSON. Which fields are promoted is
read from the table itself (`PRAGMA table_info`), so a migration that adds a
column promotes that field with no code change here. A field is stored exactly
once: in its column or in `body`, never both, so the two cannot disagree.
"""

import json
import logging
import re
from dataclasses import dataclass, fields

from ...core.domain import entities

log = logging.getLogger('archeus.core')

#: Entity class -> table. The one declaration of which entities the current
#: schema persists; a phase that persists a new entity adds its row here and its
#: table in a migration.
TABLES = {
    entities.Principal: 'principals',
    entities.Device: 'devices',
    entities.Mission: 'missions',
    entities.Plan: 'plans',
    entities.Task: 'tasks',
    entities.Execution: 'executions',
    entities.Verification: 'verifications',
    entities.Review: 'reviews',
    entities.User: 'users',
    entities.Project: 'projects',
    entities.Repository: 'repositories',
    entities.RepositoryInspection: 'repository_inspections',
    entities.KnowledgeItem: 'knowledge_items',
    entities.Artifact: 'artifacts',
    entities.ContextPackage: 'context_packages',
    entities.Relation: 'relations',
    entities.Meeting: 'meetings',
    entities.Feedback: 'feedback',
    entities.RouteDecision: 'route_decisions',
    entities.UsageLedger: 'usage_ledger',
    entities.ProviderTerms: 'provider_terms',
    entities.Conversation: 'conversations',
    entities.Message: 'messages',
    entities.Intent: 'intents',
    entities.Idea: 'ideas',
    entities.PolicyRule: 'policy_rules',
    entities.PolicyDecision: 'policy_decisions',
    entities.Approval: 'approvals',
    entities.Account: 'accounts',
    entities.ResourcePolicy: 'resource_policies',
    entities.UsageSnapshot: 'usage_snapshots',
    entities.Session: 'sessions',
    entities.Checkpoint: 'checkpoints',
    entities.Automation: 'automations',
    entities.AutomationRun: 'automation_runs',
    entities.PauseBatch: 'pause_batches',
    entities.OptIn: 'opt_ins',
    entities.ArtifactRecord: 'artifact_records',
    entities.MigrationRun: 'migration_runs',
    entities.SourceRecord: 'source_records',
    entities.RunSource: 'run_sources',
}

#: Row metadata, never entity fields: optimistic-concurrency version, timestamps,
#: and the audit pair (the acting principal's id).
META = ('version', 'created_at', 'updated_at', 'created_by', 'updated_by')


@dataclass(frozen=True)
class Row:
    entity: object
    version: int
    created_at: str
    updated_at: str
    created_by: str
    updated_by: str


def table(cls):
    try:
        return TABLES[cls]
    except KeyError:
        raise LookupError('%s has no table in the current schema' % cls.__name__) from None


_IDENT = re.compile(r'[A-Za-z0-9_]+')


def columns(conn, name):
    """The column names of table *name*. A name read from the file goes into SQL
    unquoted, so one that is not a plain identifier is refused, never interpolated."""
    found = tuple(r[1] for r in conn.execute('PRAGMA table_info(%s)' % name))
    if not all(_IDENT.fullmatch(c) for c in found):
        raise ValueError('table %s has a column name that is not a plain identifier' % name)
    return found


def _indexed(entity):
    """Index columns that repeat part of a field's value, not fields of their own."""
    if isinstance(entity, entities.RouteDecision):
        src = entity.source
        return {'source_kind': src.kind if src else None, 'source_id': src.id if src else None}
    return {}


def encode(entity, cols):
    """(promoted {column: value}, body JSON) for an entity."""
    data = entity.to_dict()
    clash = set(data) & (set(META) | {'body'})
    if clash:
        raise ValueError('%s fields collide with row metadata: %s'
                         % (type(entity).__name__, sorted(clash)))
    promoted = {c: data.pop(c) for c in cols if c in data}
    promoted.update((c, v) for c, v in _indexed(entity).items() if c in cols)
    return promoted, json.dumps(data, sort_keys=True, allow_nan=False)


def decode(cls, record):
    names = {f.name for f in fields(cls)}
    try:
        data = json.loads(record['body'])
    except RecursionError:
        raise ValueError('a stored body is nested too deeply to read') from None
    data.update({k: record[k] for k in record.keys()
                 if k in names and not (record[k] is None and k in data)})
    # SQLite has no bool: a promoted one comes back as 0 or 1
    data.update({k: bool(data[k]) for k, t in cls._TYPED.items()
                 if t == 'bool' and k in record.keys() and data.get(k) in (0, 1)})
    # owner answer 109: a stored falsy non-list success_criteria reads as no criteria; any other
    # wrong shape is still refused here and skipped by `listed`
    criteria = data.get('success_criteria', [])
    if cls is entities.Mission and not isinstance(criteria, (list, tuple)) and not criteria:
        data['success_criteria'] = []
    # a stored text over its cap loads cut to it: the cap is for new writes (Entity.__post_init__);
    # a write-only cap (`_WRITE_CAP`) loads the text whole; the stored whole text is kept beside
    # the cut one so an update that does not change it writes it back whole (owner Q412)
    whole = {}
    for k, most in cls._MAX_LEN.items():
        if k not in cls._WRITE_CAP and isinstance(data.get(k), str) and len(data[k]) > most:
            whole[k] = data[k]
            data[k] = data[k][:most]
    # a null stored before the field was typed loads as null; new writes still refuse it
    cls.refuse_wrong_types({k: data[k] for k in cls._TYPED if data.get(k) is not None})
    token = entities.STORED.set(True)
    decoded = entities.DECODED.set(True)
    try:
        entity = cls.from_dict(data)
    except ValueError as e:
        if type(e) is not ValueError:       # a subclass says more than its text
            raise
        raise ValueError('%s row %s: %s' % (table(cls), data.get('id'), e)) from e
    finally:
        entities.DECODED.reset(decoded)
        entities.STORED.reset(token)
    if whole:
        object.__setattr__(entity, '_stored_whole', whole)
    return Row(entity, *(record[m] for m in META))


def get(conn, cls, entity_id):
    """The current row of one entity, or None."""
    record = conn.execute('SELECT * FROM %s WHERE id = ?' % table(cls),
                          (entity_id,)).fetchone()
    return None if record is None else decode(cls, record)


def _select(conn, cls, eq, after_rowid=None):
    name = table(cls)
    unknown = set(eq) - set(columns(conn, name))
    if unknown:
        raise LookupError('%s has no column %s' % (name, sorted(unknown)))
    if any(v is None for v in eq.values()):
        raise ValueError('%s: a None value matches no row (= NULL is never true); '
                         'pass a concrete value' % name)
    clauses = ['%s = ?' % c for c in eq]
    params = tuple(eq.values())
    if after_rowid is not None:
        clauses.append('rowid > ?')
        params += (after_rowid,)
    sql = 'SELECT * FROM %s' % name
    if clauses:
        sql += ' WHERE ' + ' AND '.join(clauses)
    return conn.execute(sql + ' ORDER BY rowid', params)


def where(conn, cls, **eq):
    """Every row of *cls* whose promoted columns equal *eq*, oldest first."""
    return [decode(cls, r) for r in _select(conn, cls, eq)]


def in_use(found):
    """The repositories in use among *found*. One whose folder was taken out of its project
    (`removed_at`) keeps its row, because history names it, and is read only by its id."""
    return [r for r in found if not r.entity.removed_at]


def repositories(conn, **eq):
    return in_use(where(conn, entities.Repository, **eq))


def listed(conn, cls, *, after_rowid=None, unreadable=None, **eq):
    """`where` for a listing: a row that will not decode is logged by id and skipped.
    `get` still raises for that row. *after_rowid* reads only the rows past it. A policy
    read passes a list as *unreadable*: each skipped raw row is appended to it, so the
    read can hold the subject the row belongs to (fyq1523)."""
    out = []
    for r in _select(conn, cls, eq, after_rowid):
        try:
            out.append(decode(cls, r))
        except (ValueError, IndexError, KeyError, TypeError, AttributeError) as err:
            log.warning('skipped an unreadable %s row %s: %s', table(cls), r['id'],
                        err.__cause__ or err)
            if unreadable is not None:
                unreadable.append(r)
    return out


def newest_ids(conn, cls, n):
    """The ids of the *n* newest rows of *cls* by creation (rowid), newest first."""
    return [r['id'] for r in conn.execute(
        'SELECT id FROM %s ORDER BY rowid DESC LIMIT ?' % table(cls), (n,))]


def where_not(conn, cls, column, values):
    """Every row of *cls* whose promoted *column* is not one of *values*, oldest first."""
    name = table(cls)
    if column not in columns(conn, name):
        raise LookupError('%s has no column %s' % (name, column))
    values = tuple(values)
    if any(v is None for v in values):
        raise ValueError('where_not excludes concrete values only: NOT IN never matches a NULL')
    sql = 'SELECT * FROM %s WHERE %s NOT IN (%s) ORDER BY rowid' % (
        name, column, ', '.join('?' for _ in values))
    return [decode(cls, r) for r in conn.execute(sql, tuple(values))]


def json_field(conn, cls, key):
    """The *key* field of every row of *cls*, read from the body without building an entity,
    oldest first. json_extract is not used: json1 is absent from some SQLite 3.31 builds."""
    if not _IDENT.fullmatch(key):
        raise ValueError('%r is not a plain field name' % (key,))
    return [_body(r[0]).get(key) for r in conn.execute(
        'SELECT body FROM %s ORDER BY rowid' % table(cls))]


def _body(text):
    try:
        return json.loads(text)
    except RecursionError:
        raise ValueError('a stored body is nested too deeply to read') from None
