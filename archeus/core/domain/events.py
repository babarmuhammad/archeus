"""The event type registry and the event envelope (api-and-realtime §3).

`TYPES` is the one declaration of what can happen: `(type, subject_kind,
visibility, notify_default, description)`. P1 registers the types the design
documents name; a phase that emits a new fact adds its row here first.

An `Event` is the envelope of api-and-realtime §3.1. `seq` is None until the P2
writer assigns it in the same transaction as the state change the event records
— this module builds and validates events, it never stores them, and the legacy
diagnostic log (`claude_sessions.events`) is not the source of truth for V1.
"""

import contextvars
import json
from dataclasses import dataclass
from datetime import datetime, timezone

from . import ids, instants
from .values import PRINCIPAL_SCOPES, Ref

TYPES = (
    # (type, subject_kind, visibility, notify_default, description)
    ('mission.created', 'mission', 'user', False, 'a mission row was created'),
    ('mission.state_changed', 'mission', 'user', False, 'a mission moved state (payload: from, to, reason)'),
    ('mission.updated', 'mission', 'user', False,
     'a mission\'s requirements, constraints, resources or priority changed (payload: the '
     'fields and what was added)'),
    ('pause_batch.created', 'pause_batch', 'user', False,
     'Pause all paused these EXECUTING missions (payload: mission_ids)'),
    ('pause_batch.resumed', 'pause_batch', 'user', False,
     'Resume all resumed the missions of this batch still paused by it (payload: mission_ids)'),
    ('idea.created', 'idea', 'user', False, 'an idea was captured'),
    ('idea.state_changed', 'idea', 'user', False, 'an idea moved state (payload: from, to, reason)'),
    ('plan.created', 'plan', 'user', False, 'a plan version was proposed'),
    ('plan.state_changed', 'plan', 'user', False,
     'a plan version moved state (ready for policy, superseded; approved/rejected are P9)'),
    ('task.created', 'task', 'user', False, 'a task of a plan was created'),
    ('task.state_changed', 'task', 'user', False, 'a task moved state'),
    ('execution.intent', 'execution', 'system', False, 'an execution was committed before spawn'),
    ('execution.state_changed', 'execution', 'user', False, 'an execution moved state'),
    ('execution.started', 'execution', 'user', False, 'its process exists (pid, create_time)'),
    ('execution.progress', 'execution', 'system', False, 'coalesced stream progress, at most 1/s'),
    ('execution.ended', 'execution', 'user', False, 'the process exited (payload: exit_reason; '
     'an imported end adds origin and automation_touched, advisory)'),
    ('execution.prepared', 'execution', 'system', False,
     'a process of the execution is about to start (payload: process_seq, workdir, branch)'),
    ('execution.hook', 'execution', 'system', False,
     'a hook request was answered (payload: seq, decision, reason; a policy denial adds '
     'by_policy, the one that reaches the denial limit denial_limit)'),
    ('execution.handback_incomplete', 'execution', 'system', False,
     'an ok end\'s hand-back is flagged, never blocked (payload: report_status, missing: the '
     'labelled fields it lacks)'),
    ('execution.peer_text_dropped', 'execution', 'system', False,
     'held owner text was dropped at the hold limit, the oldest first (payload: limit, dropped)'),
    ('execution.handback_waived', 'execution', 'user', False,
     'the coordinator waived an incomplete hand-back, with a reason (payload: reason, report_status)'),
    ('execution.halted', 'execution', 'system', False,
     'the process of an execution waiting for approval exited at its halt'),
    ('execution.peer_text_refused', 'execution', 'system', False,
     'run text over the Core text cap was refused at the end record, not stored (payload: '
     'length, cap)'),
    ('execution.adopted', 'execution', 'user', False,
     'a restarted Core took over a live process (payload: pid, process_seq, offset)'),
    ('session.created', 'session', 'user', False,
     'a provider session is known to Core (payload: mode, harness, account, mission, '
     'handoff_from)'),
    ('session.state_changed', 'session', 'user', False,
     'a session was closed, reopened, found gone or found again'),
    ('session.resumed', 'session', 'system', False,
     'a session was resumed (payload: request, model, effort, package, rebuilt, changes)'),
    ('session.handed_off', 'session', 'user', False,
     'a session was handed off to a new one (payload: from, to, reason, artifact)'),
    ('session.linked', 'session', 'system', False,
     'the mission a session continues changed (payload: from, to)'),
    ('session.renamed', 'session', 'system', False,
     'the user named a session or removed its name (payload: title)'),
    ('session.archived', 'session', 'system', False,
     'a session left the normal list or came back (payload: archived)'),
    ('session.delete_requested', 'session', 'user', False,
     'the user asked to delete a session and its conversation files'),
    ('session.delete_failed', 'session', 'system', False,
     'a delete did not finish: its conversation file was kept (payload: reason)'),
    ('session.deleted', 'session', 'user', False,
     'a session was deleted (payload: file — removed, already_gone or kept)'),
    ('session.observed', 'session', 'system', False,
     'a provider ref, transcript or launch outcome of a session was recorded'),
    ('artifact.recorded', 'artifact_record', 'system', False,
     'an execution produced an artifact (payload: artifact_id, kind, execution, task_id)'),
    ('checkpoint.created', 'checkpoint', 'system', False,
     'a checkpoint was derived at an execution\'s end (payload: execution, trigger)'),
    ('core.estopped', 'principal', 'user', True,
     'the emergency stop: every execution killed, Core disarmed (payload: killed)'),
    ('core.rearmed', 'principal', 'user', False, 'the emergency stop was cleared by a user device'),
    ('approval.requested', 'approval', 'user', True, 'an action or plan needs a decision'),
    ('approval.state_changed', 'approval', 'user', False,
     'an approval moved state (approved, rejected, expired, superseded, consumed)'),
    ('policy_rule.created', 'policy_rule', 'user', False,
     'a policy rule (or a revision of one) was written (payload: before, after)'),
    ('policy_rule.retired', 'policy_rule', 'user', False,
     'a policy rule was retired (payload: before, replaced_by)'),
    ('policy_decision.created', 'policy_decision', 'system', False,
     'a policy evaluation was recorded (payload: stage, decision, outcome, mission, plan, task)'),
    ('verification.created', 'verification', 'user', False, 'a task or criterion is checked'),
    ('verification.state_changed', 'verification', 'user', False, 'a verification moved state'),
    ('review.requested', 'review', 'user', False, 'a mission result awaits review'),
    ('review.state_changed', 'review', 'user', False, 'a review moved state (its verdict)'),
    ('integration.state_changed', 'task', 'user', False,
     "a task's merge-back into the mission branch moved (payload: from, to, reason)"),
    ('automation.created', 'automation', 'user', False,
     'an automation was written (payload: name, trigger, project) — P14'),
    ('automation.state_changed', 'automation', 'user', False,
     'an automation was enabled, disabled, suspended by its loop guard or archived'),
    ('automation.schedule_due', 'automation', 'user', False,
     'a schedule trigger came due and its next time moved past now (payload: due_at, every, '
     'next_run_at) — P21 slice H'),
    ('automation.schedule_rearmed', 'automation', 'user', False,
     'an enabled schedule whose stored next_run_at was refused was re-armed from now '
     '(payload: old_next_run_at, capped, next_run_at) — fyq1512b'),
    ('automation_run.created', 'automation_run', 'system', False,
     'an automation claimed an event (payload: automation, event_seq, depth)'),
    ('automation_run.state_changed', 'automation_run', 'user', False,
     'an automation run was decided (skipped, escalated, mission created) or its mission '
     'settled (payload: from, to, trigger, reason)'),
    ('feedback.received', 'feedback', 'user', False, 'the user gave feedback'),
    ('decision.created', 'decision', 'user', False, 'a decision was recorded'),
    ('meeting.imported', 'meeting', 'user', False, 'meeting notes were imported'),
    ('message.created', 'message', 'user', False, 'a conversation message was written'),
    ('project.changed', 'project', 'user', False, 'repo HEAD moved or files changed (debounced)'),
    ('project.created', 'project', 'user', False, 'a project and its repositories were registered'),
    ('project.consolidation_requested', 'project', 'user', False,
     "the user asked for one consolidation pass over the project's knowledge (payload: "
     'max_items) — T-1093'),
    ('project.folder_added', 'project', 'user', False,
     'a folder joined an existing project (payload: path, repositories)'),
    ('project.folder_removed', 'project', 'user', False,
     'a folder left a project; nothing on disk is touched (payload: path, repositories)'),
    ('project.first_folder_changed', 'project', 'user', False,
     'another folder of a project became its first one (payload: path)'),
    ('repository.registered', 'repository', 'system', False, 'a repository joined a project'),
    ('repository.merged', 'repository', 'user', False,
     "a worktree's branch was merged into the main worktree's (payload: branch, into, commit)"),
    ('repository.review_requested', 'repository', 'user', False,
     "the user asked for a review of a worktree's changes (payload: tree, of, rules: whether "
     "the asker may read the project's CLAUDE.md)"),
    ('repository.review_ended', 'repository', 'system', False,
     'an asked review ended (payload: tree, of, request, state, route_decision_id, sha of the '
     'kept review; never a word of it)'),
    ('repository_inspection.state_changed', 'repository_inspection', 'system', False,
     'an inspection moved state (scheduled, running, completed, failed)'),
    ('architecture.state_changed', 'repository', 'user', False,
     'a repository\'s architecture assessment moved (payload: from, to, trigger, reason)'),
    ('repository.unreadable', 'repository', 'system', False,
     'an assessment could not read back its inspection\'s payload (payload: inspection, '
     'attempts); at MAX_ATTEMPTS the repository is UNREADABLE until HEAD moves — fyq1648'),
    ('knowledge_item.created', 'knowledge_item', 'user', False, 'a knowledge item was recorded'),
    ('knowledge_item.state_changed', 'knowledge_item', 'user', False,
     'a knowledge item moved state (confirmed, superseded, retracted)'),
    ('knowledge_item.purged', 'knowledge_item', 'system', False,
     'the content of a forgotten knowledge item was blanked; its tombstone keeps provenance'),
    ('user.digest_acked', 'user', 'system', False, 'the digest was acknowledged up to a seq'),
    ('user.updated', 'user', 'user', False,
     "the owner's settings changed (payload: the fields, e.g. autonomy_profile)"),
    ('relation.created', 'relation', 'system', False,
     'a relation between two world or knowledge objects was recorded'),
    ('route.decided', 'route_decision', 'system', False,
     'a resource was chosen (or none survived) for a task, a review or an own call'),
    ('archeus_call.ended', 'route_decision', 'system', False,
     'one of Archeus\'s own calls ended (payload: outcome state, items, usage)'),
    ('provider_terms.decided', 'provider_terms', 'user', False,
     'the user answered the provider-terms question for a harness (ADR-0021)'),
    ('context_package.created', 'context_package', 'system', False,
     'a context package was assembled and recorded (payload: subject, items, used_tokens)'),
    ('repository.file_added', 'repository', 'user', False, 'a file appeared in a repository'),
    ('repository.model_added', 'repository', 'user', False, 'inspection found a new model/schema file'),
    ('catalog.model_released', 'model', 'user', False, 'a provider released a new model'),
    ('disk.cleaned', 'principal', 'user', False,
     'a person removed Claude Code leftovers from disk (payload: files, bytes, kept, failed, '
     'skipped_accounts, groups, stopped; counts only, never a path)'),
    ('account.health_changed', 'account', 'user', True, 'an account moved health state'),
    ('account.registered', 'account', 'user', False,
     'an account of a harness was registered (payload: harness_id, label, auth_kind)'),
    ('account_health.state_changed', 'account', 'user', False,
     'an account moved along its health machine (payload: from, to, trigger, reason)'),
    ('account.instructions_saved', 'account', 'user', False,
     "the user wrote an account's global CLAUDE.md (payload: hash, size, restored)"),
    ('project.hidden', 'project', 'system', False,
     'a project left the lists or came back (payload: hidden)'),
    ('project.defaults_changed', 'project', 'user', False,
     "the user set or cleared a project's defaults (payload: fields)"),
    ('project.instructions_saved', 'project', 'user', False,
     "the user wrote a project's CLAUDE.md (payload: hash, size, restored)"),
    ('resource_policy.updated', 'resource_policy', 'user', False,
     "an account's priority, allocation, budgets or restrictions changed (payload: fields)"),
    ('opt_in.changed', 'opt_in', 'user', False,
     'an account or project opted a settings source, plugin or MCP server in or out of its '
     'executions (P20 D6; payload: owner, owner_id, kind, name, opted_in, version)'),
    ('usage.observed', 'account', 'system', False,
     'a provider usage window was observed for an account (payload: window, pct, source)'),
    ('harness.state_changed', 'harness', 'user', False, 'a harness appeared, vanished or broke'),
    ('node.state_changed', 'execution_node', 'user', False, 'a node went online/grace/offline'),
    ('device.state_changed', 'device', 'system', False, 'a device moved state (redeemed, revoked)'),
    ('device.stream_opened', 'device', 'system', False, 'a device opened the event stream'),
    ('device.stream_closed', 'device', 'system', False, 'a device closed the event stream'),
    ('device.step_up_locked', 'device', 'system', False,
     'a paired device was locked out of step-up after wrong PIN proofs (payload: attempts, wait_s, ends_at)'),
    ('principal.created', 'principal', 'system', False, 'an actor was registered'),
    ('migration.created', 'migration_run', 'system', False,
     'a run over one snapshot of the old app was started (payload: records)'),
    ('migration.recorded', 'migration_run', 'system', False,
     'a batch of source records was written for a run (payload: added, linked)'),
    ('migration.state_changed', 'migration_run', 'system', False,
     'a migration run moved state (payload: from, to, reason)'),
    ('legacy.worklog', 'project', 'system', False, 'a legacy worklog entry, imported as history'),
)

REGISTRY = {row[0]: row for row in TYPES}
assert len(REGISTRY) == len(TYPES), 'an event type is registered twice'

VISIBILITIES = ('user', 'system')
MAX_CAUSE_CHAIN = 16

# p21 D13 (b): the chain of the event whose consumer is running now. The writer gives it to every
# event the consumer's commands append without a cause of their own (writer.py `Tx.append`); a
# command submitted outside a consumer (a route: a direct user command) stays its own root.
CAUSE = contextvars.ContextVar('archeus_cause', default=())


def caused_by(event):
    """The `cause_chain` of what *event* issues: its own chain, then its id, oldest dropped first."""
    return (tuple(event.cause_chain) + (event.id,))[-MAX_CAUSE_CHAIN:]


def now_iso():
    """UTC, millisecond precision, `Z` suffix — the envelope's `at` format."""
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


@dataclass(frozen=True, kw_only=True)
class Event:
    id: str
    type: str
    at: str
    # The principal that caused this (domain-model §9.5 `actor_principal_id`):
    # `actor.id` is always a `prn_…` id and `actor.kind` that principal's kind.
    # An execution acts through its own principal; the execution id itself
    # (`exe_…`) is provenance, and belongs in `subject`, `cause_chain` or the
    # payload — never here.
    actor: Ref
    subject: Ref
    workspace: str = ids.GLOBAL_WORKSPACE
    project: str = None
    cause_chain: tuple = ()
    visibility: str = None      # None -> the registry's default for the type
    payload: dict = None
    seq: int = None             # assigned by the P2 writer; the SSE cursor

    def __post_init__(self):
        for f, cls in (('actor', Ref), ('subject', Ref)):
            if isinstance(getattr(self, f), dict):
                object.__setattr__(self, f, cls(**getattr(self, f)))
        # a dict or a string would iterate to its keys or letters and pass as ids
        listed = isinstance(self.cause_chain, (list, tuple))
        object.__setattr__(self, 'cause_chain', tuple(self.cause_chain) if listed else ())
        if self.payload is None:
            object.__setattr__(self, 'payload', {})
        row = REGISTRY.get(self.type)
        if row is None:
            raise ValueError('unregistered event type: %r' % (self.type,))
        if self.visibility is None:
            object.__setattr__(self, 'visibility', row[2])
        problems = []
        if not ids.is_ulid(self.id):
            problems.append('id is not a ULID')
        if instants.instant(self.at) is None:
            problems.append('at is not an instant')
        if self.subject.kind != row[1]:
            problems.append('%s is about a %s, not a %s' % (self.type, row[1], self.subject.kind))
        if self.subject.kind in ids.PREFIXES and not ids.is_id(self.subject.id, self.subject.kind):
            problems.append('subject id %r is not a %s id' % (self.subject.id, self.subject.kind))
        if self.actor.kind not in PRINCIPAL_SCOPES:
            problems.append('actor kind %r is not a principal kind' % self.actor.kind)
        if not ids.is_id(self.actor.id, 'principal'):
            problems.append('actor id %r is not a principal id' % self.actor.id)
        if self.visibility not in VISIBILITIES:
            problems.append('visibility must be user or system')
        if not listed:
            problems.append('cause_chain is a list of event ids')
        if len(self.cause_chain) > MAX_CAUSE_CHAIN:
            problems.append('cause_chain is longer than %d' % MAX_CAUSE_CHAIN)
        if not all(ids.is_ulid(c) for c in self.cause_chain):
            problems.append('cause_chain holds event ids (ULIDs)')
        if not ids.is_id(self.workspace, 'workspace'):
            problems.append('workspace is not a workspace id')
        if self.project is not None and not ids.is_id(self.project, 'project'):
            problems.append('project is not a project id')
        if self.seq is not None and not (isinstance(self.seq, int)
                                         and not isinstance(self.seq, bool) and self.seq > 0):
            problems.append('seq is a positive integer')
        if not isinstance(self.payload, dict):
            problems.append('payload is a JSON object')
        else:
            try:
                json.dumps(self.payload, allow_nan=False, ensure_ascii=False).encode('utf-8')
            except (TypeError, ValueError):
                problems.append('payload is not JSON-serialisable')
            else:
                if not _string_keys(self.payload):
                    problems.append('payload is not JSON-serialisable: a key is not a string')
        if problems:
            raise ValueError('invalid %s event: %s' % (self.type, '; '.join(problems)))

    def to_envelope(self):
        """The wire shape of api-and-realtime §3.1."""
        return {
            'seq': self.seq, 'id': self.id, 'type': self.type, 'at': self.at,
            'actor': {'kind': self.actor.kind, 'id': self.actor.id},
            'cause_chain': list(self.cause_chain),
            'subject': {'kind': self.subject.kind, 'id': self.subject.id},
            'scope': {'workspace': self.workspace, 'project': self.project},
            'visibility': self.visibility, 'payload': self.payload,
        }

    @classmethod
    def from_envelope(cls, env):
        try:
            scope = env.get('scope') or {}
            return cls(seq=env.get('seq'), id=env['id'], type=env['type'], at=env['at'],
                       actor=env['actor'], subject=env['subject'],
                       workspace=scope.get('workspace', ids.GLOBAL_WORKSPACE),
                       project=scope.get('project'), cause_chain=env.get('cause_chain', ()),
                       visibility=env.get('visibility'), payload=env.get('payload'))
        except (KeyError, TypeError, AttributeError) as e:
            raise ValueError('invalid event envelope: %s' % (e,)) from e


def _string_keys(v):
    if isinstance(v, dict):
        return all(isinstance(k, str) and _string_keys(x) for k, x in v.items())
    if isinstance(v, (list, tuple)):
        return all(_string_keys(x) for x in v)
    return True


def new_event(type, subject, actor, payload=None, **kw):
    """An event with a fresh ULID and the current time (both overridable)."""
    kw.setdefault('id', ids.new_ulid())
    kw.setdefault('at', now_iso())
    return Event(type=type, subject=subject, actor=actor, payload=payload, **kw)
