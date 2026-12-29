"""Request and response shapes for the route table (p3.5b §5.1, A11).

Plain dicts in a small JSON-Schema-like subset, because two consumers read the
same declaration: the route boundary validates a request body's SHAPE against
it (domain validation stays in the entities), and tools/gen_api_docs.py turns
it into TypeScript types and the API reference. A shape written twice drifts.

    {'type': 'object', 'properties': {...}, 'required': [...]}  (no extra keys)
    {'type': 'string' | 'integer' | 'number' | 'boolean', 'enum'?: [...]}
    {'type': 'array', 'items': <schema>}
    {'ref': '<name in TYPES>'}          a named type
    'nullable': True                    also accepts null
    {'type': 'object'} with no properties: any JSON object
"""

from ..core.context.levels import LEVELS, STORES
from ..core.domain import entities, shapes, states
from ..core.domain.shapes import Invalid  # noqa: F401 (re-exported)
from ..core.domain.values import ORIGINS
from ..core.application.knowledge import CONSOLIDATE_MAX
from ..core.application.world import MAX_ROOTS
from ..core.planning.validate import MAX_TASKS

ID = {'type': 'string', 'maxLength': 128, 'pattern': r'[^\x00-\x1f\x7f-\x9f]*'}
ID_NULL = dict(ID, nullable=True)
KEY = ID
#: the caps the entities that store these texts already enforce
TITLE_MAX = entities.Mission._MAX_LEN['title']
TEXT_MAX = entities.Message._MAX_LEN['text']
#: an absolute path (a drive, a UNC share or a root), no control characters
ABS_PATH = {'type': 'string', 'maxLength': 4096,
            'pattern': r'(?:[A-Za-z]:[\\/]|\\\\|/)[^\x00-\x1f\x7f-\x9f]*'}
#: missions a single automation may start in an hour
RATE_LIMIT_MAX = 10_000
#: a mission's success criteria (the planner's own bound on the same list)
CRITERIA_MAX = 10
#: ids in one allow or deny list; no cap existed before, and the client sends the whole project
#: list as project_allow, so the cap sits far above any real list
IDS_MAX = 1000
#: items in a review's requirement lists and in a simulation's extra rules (owner chose 50, Q83, 2026-12-08)
REQUEST_LIST_MAX = 50

#: Named types, emitted as TypeScript interfaces.
TYPES = {
    'Criterion': {'type': 'object', 'properties': {
        'text': {'type': 'string'},
        'check': {'type': 'string', 'enum': list(entities.CRITERION_CHECKS)},
        'origin': {'type': 'string', 'enum': list(ORIGINS)}},
        'required': ['text', 'check']},
    'Mission': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'state': {'type': 'string',
                                            'enum': sorted(states.states('mission'))},
        'title': {'type': 'string'}, 'objective': {'type': 'string'},
        'workspace_id': {'type': 'string'}, 'project_id': {'type': 'string', 'nullable': True},
        'version': {'type': 'integer'}, 'created_at': {'type': 'string'},
        'updated_at': {'type': 'string'},
        # the plan in force (P8), on the single-mission view
        'plan_id': {'type': 'string', 'nullable': True},
        'plan_version': {'type': 'integer', 'nullable': True},
        'planning_blocked': {'type': 'object', 'nullable': True},
        # P13: the mission branch and its head as Core last recorded it
        'integration_branch': {'type': 'string'},
        'integration_head': {'type': 'string', 'nullable': True},
        # P19.5: dispatch order across missions (higher first), and the Pause all
        # batch holding it while PAUSED by one
        'priority': {'type': 'integer'},
        'pause_batch_id': {'type': 'string', 'nullable': True}},
        'required': ['id', 'state', 'title', 'objective', 'version', 'created_at',
                     'updated_at']},
    'Transition': {'type': 'object', 'properties': {
        'from': {'type': 'string'}, 'to': {'type': 'string'}, 'trigger': {'type': 'string'},
        'seq': {'type': 'integer'}}, 'required': ['from', 'to', 'trigger', 'seq']},
    'CommandResult': {'type': 'object', 'properties': {
        'id': {'type': 'string'}, 'state': {'type': 'string'}, 'version': {'type': 'integer'},
        'changed': {'type': 'boolean'}, 'seq': {'type': 'integer', 'nullable': True},
        'transitions': {'type': 'array', 'items': {'ref': 'Transition'}}},
        'required': ['id', 'state', 'version', 'changed', 'seq', 'transitions']},
    # P19.5: Pause all / Resume all — the batch and each mission's own move
    'PauseBatchResult': {'type': 'object', 'properties': {
        'pause_batch_id': {'type': 'string', 'nullable': True},
        'changed': {'type': 'boolean'},
        'missions': {'type': 'array', 'items': {'ref': 'CommandResult'}}},
        'required': ['pause_batch_id', 'changed', 'missions']},
    'Created': {'type': 'object', 'properties': {
        'id': {'type': 'string'}, 'state': {'type': 'string'}, 'version': {'type': 'integer'},
        'seq': {'type': 'integer'}}, 'required': ['id', 'state', 'version', 'seq']},
    'Event': {'type': 'object', 'properties': {
        'seq': {'type': 'integer'}, 'id': {'type': 'string'}, 'type': {'type': 'string'},
        'at': {'type': 'string'},
        'actor': {'type': 'object', 'properties': {'kind': {'type': 'string'},
                                                   'id': {'type': 'string'}},
                  'required': ['kind', 'id']},
        'cause_chain': {'type': 'array', 'items': {'type': 'string'}},
        'subject': {'ref': 'Subject'},
        'scope': {'ref': 'Scope'},
        'visibility': {'type': 'string', 'enum': ['user', 'system']},
        'payload': {'type': 'object'}},
        'required': ['seq', 'id', 'type', 'at', 'actor', 'cause_chain', 'subject', 'scope',
                     'visibility', 'payload']},
    'Subject': {'type': 'object', 'properties': {'kind': {'type': 'string'},
                                                 'id': {'type': 'string'}},
                'required': ['kind', 'id']},
    'Scope': {'type': 'object', 'properties': {
        'workspace': {'type': 'string'}, 'project': {'type': 'string', 'nullable': True}},
        'required': ['workspace', 'project']},
    'StreamFrame': {'type': 'object', 'properties': {'subject': {'ref': 'Subject'},
                                                     'scope': {'ref': 'Scope'}},
                    'required': ['subject', 'scope']},
    'Health': {'type': 'object', 'properties': {
        'core': {'type': 'object', 'properties': {
            'pid': {'type': 'integer'}, 'started_at': {'type': 'string'},
            'version': {'type': 'string'}, 'schema': {'type': 'integer'},
            'ports': {'type': 'string', 'enum': ['stub', 'real']}},
            'required': ['pid', 'started_at', 'version', 'schema', 'ports']},
        'engine': {'type': 'object', 'properties': {
            'state': {'type': 'string', 'enum': ['starting', 'reconciling', 'running', 'idle',
                                                 'failed', 'stopped']},
            'observed_seq': {'type': 'integer'}, 'parked': {'type': 'integer'}},
            'required': ['state', 'observed_seq', 'parked']},
        'world': {'type': 'object', 'properties': {
            'state': {'type': 'string', 'enum': ['starting', 'reconciling', 'running', 'idle',
                                                 'failed', 'stopped']},
            'pending': {'type': 'integer'}}, 'required': ['state', 'pending']},
        'knowledge': {'ref': 'Worker'}, 'intent': {'ref': 'Worker'},
        'plan': {'ref': 'Worker'}, 'policy': {'ref': 'Worker'},
        # P21 slice D Health (D12): the worker that fills metrics_daily
        'metrics': {'ref': 'Worker'},
        # the e-stop (P11): False while disarmed; read here and on /v1/status (P19.5)
        'armed': {'type': 'boolean'}},
        'required': ['core', 'engine', 'world', 'knowledge', 'intent', 'plan', 'policy',
                     'metrics', 'armed']},
    # P21 slice D Health (D2, D12): metrics_daily rows, newest first; a figure
    # with nothing to measure is null (unknown), never 0
    'MetricsDaily': {'type': 'object', 'properties': {
        'days': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'day': {'type': 'string'}, 'computed_at': {'type': 'string'},
            'metrics': {'type': 'object', 'open': True, 'properties': {
                'missions_completed': {'type': 'integer'},
                'missions_failed': {'type': 'integer'},
                'median_time_to_complete_s': {'type': 'number', 'nullable': True},
                'approvals_per_mission': {'type': 'number', 'nullable': True},
                'fallback_rate': {'type': 'number', 'nullable': True},
                'verification_failure_rate': {'type': 'number', 'nullable': True},
                'cost_per_mission_band': {'type': 'object', 'open': True},
                'context_tokens_per_task_kind': {'type': 'object', 'open': True}},
                'required': ['missions_completed', 'missions_failed',
                             'median_time_to_complete_s', 'approvals_per_mission',
                             'fallback_rate', 'verification_failure_rate',
                             'cost_per_mission_band', 'context_tokens_per_task_kind']}},
            'required': ['day', 'metrics', 'computed_at']}}},
        'required': ['days']},
    # T-1098: the usage ledger summed by account, mission or learning pass; a figure nothing
    # reported is null, never 0, and `complete` is false while any row is a partial figure
    'Usage': {'type': 'object', 'properties': {
        'by': {'type': 'string', 'enum': ['account', 'mission', 'pass', 'project', 'day']},
        'rows': {'type': 'array', 'items': {'type': 'object', 'open': True, 'properties': {
            'calls': {'type': 'integer'},
            'tokens_in': {'type': 'integer', 'nullable': True},
            'tokens_out': {'type': 'integer', 'nullable': True},
            'cache_read': {'type': 'integer', 'nullable': True},
            'cache_write': {'type': 'integer', 'nullable': True},
            'cost_usd': {'type': 'number', 'nullable': True},
            'complete': {'type': 'boolean'}},
            'required': ['calls', 'tokens_in', 'tokens_out', 'cache_read', 'cache_write',
                         'cost_usd', 'complete']}}},
        'required': ['by', 'rows']},
    'Worker': {'type': 'object', 'properties': {
        'state': {'type': 'string', 'enum': ['starting', 'reconciling', 'running', 'idle',
                                             'failed', 'stopped']},
        'pending': {'type': 'integer'}}, 'required': ['state', 'pending']},
    'Version': {'type': 'object', 'properties': {'version': {'type': 'string'},
                                                 'api': {'type': 'string'}},
                'required': ['version', 'api']},
    'MissionList': {'type': 'object', 'properties': {
        'missions': {'type': 'array', 'items': {'ref': 'Mission'}}}, 'required': ['missions']},
    'EventPage': {'type': 'object', 'properties': {
        'events': {'type': 'array', 'items': {'ref': 'Event'}}}, 'required': ['events']},
    'LaunchCode': {'type': 'object', 'properties': {'code': {'type': 'string'},
                                                    'expires_in': {'type': 'integer'},
                                                    'scopes': {'type': 'array', 'items': {'type': 'string'}}},
                   'required': ['code', 'expires_in', 'scopes']},
    'Redeemed': {'type': 'object', 'properties': {'device_id': {'type': 'string'},
                                                  'token': {'type': 'string'},
                                                  'scopes': {'type': 'array', 'items': {'type': 'string'}}},
                 'required': ['device_id', 'token', 'scopes']},
    # ── clients, pairing, presence, resync (P15, p15-design-gate §18) ──
    'PairingCode': {'type': 'object', 'properties': {
        'code': {'type': 'string'}, 'expires_in': {'type': 'integer'},
        'scopes': {'type': 'array', 'items': {'type': 'string'}},
        'url': {'type': 'string', 'nullable': True}},
        'required': ['code', 'expires_in', 'scopes', 'url']},
    'Paired': {'type': 'object', 'properties': {
        'device_id': {'type': 'string'}, 'token': {'type': 'string'},
        'scopes': {'type': 'array', 'items': {'type': 'string'}},
        'expires_at': {'type': 'string'}},
        'required': ['device_id', 'token', 'scopes', 'expires_at']},
    'PairWithdrawn': {'type': 'object', 'properties': {'withdrawn': {'type': 'boolean'}},
                      'required': ['withdrawn']},
    'Presence': {'type': 'object', 'properties': {
        'state': {'type': 'string', 'enum': ['connected', 'recent', 'absent', 'revoked']},
        'connections': {'type': 'integer'},
        'last_seen_at': {'type': 'string', 'nullable': True}},
        'required': ['state', 'connections', 'last_seen_at']},
    'Client': {'type': 'object', 'properties': {
        'id': {'type': 'string'}, 'principal_id': {'type': 'string'},
        'name': {'type': 'string'}, 'platform': {'type': 'string'},
        'origin': {'type': 'string', 'enum': ['local', 'paired']},
        'client_type': {'type': 'string', 'enum': ['cli', 'spa']},
        'host_label': {'type': 'string', 'nullable': True}, 'state': {'type': 'string'},
        'created_at': {'type': 'string'},
        'scopes': {'type': 'array', 'items': {'type': 'string'}},
        'expires_at': {'type': 'string', 'nullable': True},
        'capabilities': {'type': 'object', 'properties': {
            'step_up': {'type': 'string', 'enum': ['local', 'pin', 'none']}},
            'required': ['step_up']},
        'presence': {'ref': 'Presence'}},
        'required': ['id', 'principal_id', 'name', 'platform', 'origin', 'client_type',
                     'host_label', 'state', 'created_at', 'scopes', 'expires_at',
                     'capabilities', 'presence']},
    'DeviceList': {'type': 'object', 'properties': {
        'devices': {'type': 'array', 'items': {'ref': 'Client'}}}, 'required': ['devices']},
    'Sync': {'type': 'object', 'properties': {
        'client': {'ref': 'Client'},
        'core': {'type': 'object', 'properties': {
            'instance': {'type': 'string'}, 'started_at': {'type': 'string'},
            'version': {'type': 'string'}}, 'required': ['instance', 'started_at', 'version']},
        'head_seq': {'type': 'integer'}, 'floor_seq': {'type': 'integer'},
        'server_time': {'type': 'string'}},
        'required': ['client', 'core', 'head_seq', 'floor_seq', 'server_time']},
    # ── P16 presentation reads (p16-design-gate D3-D5) ──
    'AttentionItem': {'type': 'object', 'open': True, 'properties': {
        'kind': {'type': 'string', 'enum': ['approval', 'verification', 'mission', 'knowledge',
                                            'drift', 'automation', 'account']},
        'ref': {'ref': 'Subject'}, 'state': {'type': 'string'},
        'reason_code': {'type': 'string'}, 'reason': {'type': 'string', 'nullable': True},
        'mission_id': {'type': 'string', 'nullable': True},
        'project_id': {'type': 'string', 'nullable': True}, 'since': {'type': 'string'}},
        'required': ['kind', 'ref', 'state', 'reason_code', 'reason', 'mission_id',
                     'project_id', 'since']},
    'Attention': {'type': 'object', 'properties': {
        'items': {'type': 'array', 'items': {'ref': 'AttentionItem'}},
        'count': {'type': 'integer'}}, 'required': ['items', 'count']},
    'Timeline': {'type': 'object', 'properties': {
        'mission_id': {'type': 'string'},
        'events': {'type': 'array', 'items': {'ref': 'Event'}},
        'next_before': {'type': 'integer', 'nullable': True}},
        'required': ['mission_id', 'events', 'next_before']},
    # ── P21 slice C (p21-design-gate D3, D14): a mission's trace ──
    'TraceStep': {'type': 'object', 'properties': {
        'i': {'type': 'integer'},
        'type': {'type': 'string', 'enum': ['assistant', 'tool', 'tool_result']},
        'text': {'type': 'string'}, 'name': {'type': 'string', 'nullable': True},
        'is_error': {'type': 'boolean'}, 'result': {'type': 'integer'},
        'call': {'type': 'integer'}},
        'required': ['i', 'type']},
    'TraceLane': {'type': 'object', 'properties': {
        'lane': {'type': 'string'}, 'from': {'type': 'integer', 'nullable': True},
        'steps': {'type': 'array', 'items': {'ref': 'TraceStep'}}},
        'required': ['lane', 'from', 'steps']},
    'TraceExecution': {'type': 'object', 'properties': {
        'id': {'type': 'string'}, 'task_id': {'type': 'string', 'nullable': True},
        'state': {'type': 'string'}, 'attempt': {'type': 'integer'},
        'route_decision_id': {'type': 'string', 'nullable': True},
        'policy_decision_id': {'type': 'string', 'nullable': True},
        'checkpoints': {'type': 'array', 'items': {'type': 'string'}},
        'available': {'type': 'boolean'}, 'truncated': {'type': 'boolean'},
        'lanes': {'type': 'array', 'items': {'ref': 'TraceLane'}},
        'session': {'type': 'object', 'nullable': True, 'properties': {
            'kept': {'type': 'boolean'}, 'condition': {'type': 'string'},
            'text': {'type': 'string'}}, 'required': ['kept', 'condition', 'text']}},
        'required': ['id', 'task_id', 'state', 'attempt', 'route_decision_id', 'session',
                     'policy_decision_id', 'checkpoints', 'available', 'truncated', 'lanes']},
    'Trace': {'type': 'object', 'properties': {
        'mission_id': {'type': 'string'},
        'events': {'type': 'array', 'items': {'ref': 'Event'}},
        'truncated': {'type': 'boolean'},
        'policy_decisions': {'type': 'array', 'items': {'ref': 'PolicyDecision'}},
        'route_decisions': {'type': 'array', 'items': {'ref': 'RouteDecision'}},
        'executions': {'type': 'array', 'items': {'ref': 'TraceExecution'}},
        'executions_truncated': {'type': 'boolean'},
        'lessons': {'type': 'array', 'items': {'type': 'string'}},
        'lessons_more': {'type': 'boolean'}},
        'required': ['mission_id', 'events', 'truncated', 'policy_decisions',
                     'route_decisions', 'executions', 'executions_truncated', 'lessons', 'lessons_more']},
    'ReplayRef': {'type': 'object', 'properties': {
        'kind': {'type': 'string'}, 'id': {'type': 'string'}}, 'required': ['kind', 'id']},
    'ReplayApproval': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'action_hash': {'type': 'string'},
        'state': {'type': 'string'}, 'subject': {'ref': 'ReplayRef'},
        'decided_by': {'type': 'string', 'nullable': True}},
        'required': ['id', 'action_hash', 'state', 'subject', 'decided_by']},
    'ReplayPolicyDecision': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'stage': {'type': 'string', 'nullable': True},
        'decision': {'type': 'string'}, 'reason': {'type': 'string'},
        'outcome': {'type': 'string', 'nullable': True},
        'matched_rules': {'type': 'array', 'items': {'type': 'object'}}},
        'required': ['id', 'stage', 'decision', 'reason', 'outcome', 'matched_rules']},
    'ReplayArtifact': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'artifact_id': {'type': 'string'},
        'task_id': {'type': 'string'}, 'produced_by': {'ref': 'ReplayRef'},
        'kind': {'type': 'string'}, 'label': {'type': 'string'}},
        'required': ['id', 'artifact_id', 'task_id', 'produced_by', 'kind', 'label']},
    'ReplayBinding': {'type': 'object', 'properties': {
        'source': {'type': 'string'}, 'revision': {'type': 'string', 'nullable': True},
        'answer': {'type': 'string', 'enum': ['RECORDED', 'UNKNOWN']},
        'reason': {'type': 'string'}}, 'required': ['source', 'revision', 'answer', 'reason']},
    'ReplayRecord': {'type': 'object', 'properties': {
        'ref': {'ref': 'ReplayRef'}, 'machine': {'type': 'string'}, 'state': {'type': 'string'},
        'answer': {'type': 'string', 'enum': ['INTENDED', 'AUTHORIZED', 'RECORDED',
            'MAY-HAVE-TAKEN-EFFECT', 'UNCERTAIN', 'SUSPENDED', 'RECONCILED', 'NONE', 'UNKNOWN']},
        'reason': {'type': 'string'},
        'settled_by': {'type': 'string', 'enum': ['core', 'device', 'unknown']},
        'settlement_reason': {'type': 'string'},
        'settlement_seq': {'type': 'integer', 'nullable': True}},
        'required': ['ref', 'machine', 'state', 'answer', 'reason', 'settled_by',
                     'settlement_reason', 'settlement_seq']},
    'ReplayTask': {'type': 'object', 'properties': {
        'id': {'type': 'string'}, 'scope': {'type': 'object', 'properties': {
            'objective': {'type': 'string'}, 'expected_output': {'type': 'string'},
            'boundaries': {'type': 'array', 'items': {'type': 'string'}},
            'acceptance': {'type': 'array', 'items': {'type': 'object'}}},
            'required': ['objective', 'expected_output', 'boundaries', 'acceptance']}},
        'required': ['id', 'scope']},
    'ReplayExecution': {'type': 'object', 'properties': {
        'id': {'type': 'string'}, 'task_id': {'type': 'string', 'nullable': True},
        'exit_reason': {'type': 'string', 'nullable': True},
        'charged': {'type': 'boolean', 'nullable': True},
        'starting_state': {'ref': 'ReplayBinding'}},
        'required': ['id', 'task_id', 'exit_reason', 'charged', 'starting_state']},
    'ReplayCheckpoint': {'type': 'object', 'properties': {
        'id': {'type': 'string'}, 'execution_id': {'type': 'string'},
        'task_id': {'type': 'string'},
        'files_changed': {'type': 'array', 'items': {'type': 'string'}},
        'files_are': {'type': 'string', 'enum': ['summary', 'paths', 'unknown']},
        'left_out': {'type': 'integer'},
        'complete': {'type': 'boolean', 'enum': [False]}, 'item_limit': {'type': 'integer'},
        'reason': {'type': 'string'}},
        'required': ['id', 'execution_id', 'task_id', 'files_changed', 'files_are', 'left_out',
                     'complete', 'item_limit', 'reason']},
    'ReplayVerification': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'subject': {'ref': 'ReplayRef'}, 'state': {'type': 'string'},
        'checks': {'type': 'array', 'items': {'type': 'object'}},
        'criteria': {'type': 'array', 'items': {'type': 'object'}},
        'validation_recorded': {'type': 'boolean'}, 'passed': {'type': 'boolean'},
        'starting_state': {'ref': 'ReplayBinding'}},
        'required': ['id', 'subject', 'state', 'checks', 'criteria', 'validation_recorded',
                     'passed', 'starting_state']},
    'ReplayHistory': {'type': 'object', 'properties': {
        'answer': {'type': 'string', 'enum': ['RECORDED', 'UNKNOWN']},
        'reason': {'type': 'string'}, 'floor': {'type': 'integer'}, 'head': {'type': 'integer'},
        'oldest_retained_at': {'type': 'string', 'nullable': True},
        'event_days': {'type': 'integer'},
        'open_mission_extension': {'type': 'boolean', 'enum': [False]},
        'gap': {'type': 'string'}},
        'required': ['answer', 'reason', 'floor', 'head', 'oldest_retained_at',
                     'event_days', 'open_mission_extension', 'gap']},
    'Replay': {'type': 'object', 'properties': {
        'mission_id': {'type': 'string'},
        'records': {'type': 'array', 'items': {'ref': 'ReplayRecord'}},
        'starting_state': {'ref': 'ReplayBinding'},
        'current_state': {'ref': 'ReplayBinding'},
        'tasks': {'type': 'array', 'items': {'ref': 'ReplayTask'}},
        'executions': {'type': 'array', 'items': {'ref': 'ReplayExecution'}},
        'policy_decisions': {'type': 'array', 'items': {'ref': 'ReplayPolicyDecision'}},
        'approvals': {'type': 'array', 'items': {'ref': 'ReplayApproval'}},
        'checkpoints': {'type': 'array', 'items': {'ref': 'ReplayCheckpoint'}},
        'artifacts': {'type': 'array', 'items': {'ref': 'ReplayArtifact'}},
        'verifications': {'type': 'array', 'items': {'ref': 'ReplayVerification'}},
        'external_effects': {'type': 'object', 'properties': {
            'answer': {'type': 'string', 'enum': ['UNKNOWN']}, 'reason': {'type': 'string'}},
            'required': ['answer', 'reason']},
        'history': {'ref': 'ReplayHistory'}},
        'required': ['mission_id', 'records', 'starting_state', 'current_state', 'tasks',
                     'executions', 'policy_decisions', 'approvals', 'checkpoints', 'artifacts',
                     'verifications', 'external_effects', 'history']},
    'ExecutionOutput': {'type': 'object', 'properties': {
        'execution_id': {'type': 'string'}, 'offset': {'type': 'integer'},
        'next_offset': {'type': 'integer'},
        'events': {'type': 'array', 'items': {'type': 'object', 'open': True}},
        'truncated': {'type': 'boolean'}, 'available': {'type': 'boolean'}},
        'required': ['execution_id', 'offset', 'next_offset', 'events', 'truncated',
                     'available']},
    # ── P18 graph reads (p18-design-gate A5, A6) ──
    'GraphNode': {'type': 'object', 'open': True, 'properties': {
        'kind': {'type': 'string'}, 'id': {'type': 'string'}, 'label': {'type': 'string'},
        'parent': {'ref': 'Subject', 'nullable': True}},
        'required': ['kind', 'id', 'label']},
    'GraphEdge': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'from': {'ref': 'Subject'}, 'to': {'ref': 'Subject'},
        'field': {'type': 'string'}},
        'required': ['id', 'from', 'to', 'field']},
    'GraphHidden': {'type': 'object', 'properties': {
        'parent': {'ref': 'Subject'}, 'kind': {'type': 'string'}, 'count': {'type': 'integer'}},
        'required': ['parent', 'kind', 'count']},
    'WorldGraph': {'type': 'object', 'properties': {
        'focus': {'ref': 'Subject'}, 'depth': {'type': 'integer'}, 'limit': {'type': 'integer'},
        'as_of_seq': {'type': 'integer'},
        'nodes': {'type': 'array', 'items': {'ref': 'GraphNode'}},
        'edges': {'type': 'array', 'items': {'ref': 'GraphEdge'}},
        'truncated': {'type': 'boolean'},
        'hidden': {'type': 'array', 'items': {'ref': 'GraphHidden'}}},
        'required': ['focus', 'depth', 'limit', 'as_of_seq', 'nodes', 'edges', 'truncated',
                     'hidden']},
    'RepositoryGraph': {'type': 'object', 'open': True, 'properties': {
        'repository_id': {'type': 'string'}, 'focus': {'type': 'string'},
        'depth': {'type': 'integer'}, 'limit': {'type': 'integer'},
        'as_of_seq': {'type': 'integer'}, 'available': {'type': 'boolean'},
        'reason': {'type': 'string', 'nullable': True},
        'nodes': {'type': 'array', 'items': {'ref': 'GraphNode'}},
        'edges': {'type': 'array', 'items': {'ref': 'GraphEdge'}},
        'truncated': {'type': 'boolean'},
        'hidden': {'type': 'array', 'items': {'ref': 'GraphHidden'}},
        'stale': {'type': 'boolean'}, 'revision': {'type': 'string', 'nullable': True}},
        'required': ['repository_id', 'focus', 'depth', 'limit', 'as_of_seq', 'available']},
    # ── the world (P4, p4-design-gate §8-§10) ──
    'Finding': {'type': 'object', 'open': True, 'properties': {
        'constraint_id': {'type': 'string'}, 'constraint': {'type': 'string'},
        'kind': {'type': 'string', 'nullable': True,
                 'enum': sorted(entities.CONSTRAINT_SPECS)},
        'status': {'type': 'string', 'enum': ['violated', 'satisfied', 'unchecked']},
        'reason': {'type': 'string', 'nullable': True},
        'violations': {'type': 'array', 'items': {'type': 'array',
                                                  'items': {'type': 'string'}}},
        'violation_count': {'type': 'integer'}},
        'required': ['constraint_id', 'constraint', 'kind', 'status', 'reason', 'violations',
                     'violation_count']},
    'Repository': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'project_id': {'type': 'string'}, 'path': {'type': 'string'},
        'kind': {'type': 'string', 'enum': ['repo', 'submodule', 'worktree']},
        'architecture_state': {'type': 'string', 'enum': list(states.states('architecture'))},
        'last_revision': {'type': 'string', 'nullable': True},
        'last_inspection_id': {'type': 'string', 'nullable': True},
        'findings': {'type': 'array', 'items': {'ref': 'Finding'}},
        'version': {'type': 'integer'}},
        'required': ['id', 'project_id', 'path', 'kind', 'architecture_state', 'version']},
    'Project': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'name': {'type': 'string'},
        'state': {'type': 'string', 'enum': ['ACTIVE', 'ARCHIVED']},
        'root_paths': {'type': 'array', 'items': {'type': 'string'}},
        'repositories': {'type': 'array', 'items': {'ref': 'Repository'}},
        'version': {'type': 'integer'},
        'hidden_at': {'type': 'string', 'nullable': True},
        'resource_preferences': {'type': 'object', 'nullable': True},
        'session_defaults': {'type': 'object', 'nullable': True},
        'private': {'type': 'boolean'},
        'session_defaults_now': {'type': 'object'},
        'defaults_notes': {'type': 'array', 'items': {'type': 'string'}},
        'session_notes': {'type': 'array', 'items': {'type': 'string'}}},
        'required': ['id', 'name', 'state', 'root_paths', 'version']},
    'FolderSuggestions': {'type': 'object', 'properties': {
        'dirs': {'type': 'array', 'items': {'type': 'string'}}, 'more': {'type': 'integer'},
        'exists': {'type': 'boolean'}, 'reason': {'type': 'string', 'nullable': True},
        'cut': {'type': 'boolean'}},
        'required': ['dirs', 'more', 'exists', 'reason', 'cut']},
    'ProjectList': {'type': 'object', 'properties': {
        'projects': {'type': 'array', 'items': {'ref': 'Project'}}}, 'required': ['projects']},
    'Command': {'type': 'object', 'properties': {
        'name': {'type': 'string'}, 'aliases': {'type': 'array', 'items': {'type': 'string'}},
        'class': {'type': 'string', 'enum': ['READ', 'CREATE', 'PROPOSE', 'NAVIGATE']},
        'args': {'type': 'string'},
        'description': {'type': 'object', 'properties': {
            'en': {'type': 'string'}, 'it': {'type': 'string'}}, 'required': ['en', 'it']},
        'available': {'type': 'boolean'}, 'reason': {'type': 'string'}},
        'required': ['name', 'aliases', 'class', 'args', 'description', 'available', 'reason']},
    'CommandList': {'type': 'object', 'properties': {
        'commands': {'type': 'array', 'items': {'ref': 'Command'}}}, 'required': ['commands']},
    'ProjectCreated': {'type': 'object', 'properties': {
        'project': {'ref': 'Project'},
        'repositories': {'type': 'array', 'items': {'ref': 'Repository'}}},
        'required': ['project', 'repositories']},
    'KnowledgeItem': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'type': {'type': 'string'}, 'title': {'type': 'string'},
        'state': {'type': 'string', 'enum': list(states.states('knowledge_item'))},
        'constraint': {'type': 'object', 'nullable': True}, 'version': {'type': 'integer'}},
        'required': ['id', 'type', 'title', 'state', 'version']},
    'ConstraintDeclared': {'type': 'object', 'properties': {
        'knowledge_item': {'ref': 'KnowledgeItem'}, 'changed': {'type': 'boolean'},
        'stale': {'type': 'array', 'items': {'type': 'string'}}},
        'required': ['knowledge_item', 'changed', 'stale']},
    'Inspection': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'repository_id': {'type': 'string'},
        'revision': {'type': 'string', 'nullable': True},
        'extractor_version': {'type': 'integer'},
        'state': {'type': 'string', 'enum': list(states.states('repository_inspection'))},
        'attempts': {'type': 'integer'}, 'failure': {'type': 'string', 'nullable': True},
        'version': {'type': 'integer'}},
        'required': ['id', 'repository_id', 'revision', 'extractor_version', 'state',
                     'attempts', 'version']},
    'InspectionList': {'type': 'object', 'properties': {
        'inspections': {'type': 'array', 'items': {'ref': 'Inspection'}}},
        'required': ['inspections']},
    'Status': {'type': 'object', 'properties': {
        'source': {'type': 'string', 'enum': ['deterministic']},
        'as_of_seq': {'type': 'integer'},
        'projects': {'type': 'array', 'items': {'type': 'object'}},
        'missions': {'type': 'array', 'items': {'ref': 'Mission'}},
        'drift': {'type': 'array', 'items': {'ref': 'Finding'}},
        'unchecked': {'type': 'array', 'items': {'ref': 'Finding'}},
        'unknown_project': {'type': 'array', 'items': {'type': 'string'}},
        'live': {'type': 'array', 'items': {'ref': 'LiveItem'}},
        'armed': {'type': 'boolean'},
        # P19.5 R10a: the mission ids Resume all would resume now
        'resumable': {'type': 'array', 'items': {'type': 'string'}}},
        'required': ['source', 'as_of_seq', 'projects', 'missions', 'drift', 'unchecked',
                     'unknown_project', 'live', 'armed', 'resumable']},
    # ADR-0043 §2 (P21): one item of work in flight; ADR-0047 §9: its context. An
    # own call in flight has no state, task, attempt, hand-off or context (G8)
    'LiveItem': {'type': 'object', 'open': True, 'properties': {
        'kind': {'type': 'string', 'enum': ['execution', 'own_call']}, 'id': {'type': 'string'},
        'purpose': {'type': 'string'},
        'mission_id': {'type': 'string', 'nullable': True},
        'task_id': {'type': 'string', 'nullable': True},
        'task_key': {'type': 'string'}, 'state': {'type': 'string', 'nullable': True},
        'attempt': {'type': 'integer', 'nullable': True},
        'harness_id': {'type': 'string', 'nullable': True},
        'account_id': {'type': 'string', 'nullable': True},
        'model': {'type': 'string', 'nullable': True},
        'waits_on': {'type': 'string', 'nullable': True},
        'handoff': {'ref': 'Handoff', 'nullable': True},
        'handing_off': {'type': 'string', 'nullable': True},
        'context': {'ref': 'ContextState', 'nullable': True}},
        'required': ['kind', 'id', 'mission_id', 'task_id', 'state', 'attempt', 'handoff',
                     'context']},
    'Handoff': {'type': 'object', 'properties': {
        'from': {'type': 'string', 'nullable': True}, 'count': {'type': 'integer'},
        'reason': {'type': 'string', 'nullable': True}},
        'required': ['from', 'count', 'reason']},
    # ADR-0047 §2: the recorded basis of an execution's pressure and its derived
    # quality; every figure is null when it was not measured, never 0
    'ContextState': {'type': 'object', 'properties': {
        'quality': {'type': 'string', 'enum': ['signalled', 'unavailable', 'stale',
                                               'estimated', 'reported']},
        'pressure': {'type': 'number', 'nullable': True},
        'used_tokens': {'type': 'integer', 'nullable': True},
        'window': {'type': 'integer', 'nullable': True},
        'remaining': {'type': 'integer', 'nullable': True},
        'window_source': {'type': 'string', 'enum': ['offer', 'harness_smallest', 'none']},
        'usage_source': {'type': 'string', 'enum': ['harness_reported', 'none']},
        'at_seq': {'type': 'integer', 'nullable': True},
        'signal': {'type': 'string', 'enum': ['none', 'precompact']},
        'signal_seq': {'type': 'integer', 'nullable': True},
        'summary': {'type': 'string'}},
        'required': ['quality', 'pressure', 'used_tokens', 'window', 'remaining',
                     'window_source', 'usage_source', 'at_seq', 'signal', 'signal_seq',
                     'summary']},
    'DigestGroup': {'type': 'object', 'properties': {
        'ref': {'ref': 'Subject'},
        'headline': {'type': 'string', 'enum': ['needs_you', 'drift_found', 'failed',
                                                'completed', 'drift_cleared', 'progressed',
                                                'new_messages']},
        'count': {'type': 'integer'}, 'first_seq': {'type': 'integer'},
        'last_seq': {'type': 'integer'}, 'project_id': {'type': 'string', 'nullable': True},
        'types': {'type': 'array', 'items': {'type': 'string'}}},
        'required': ['ref', 'headline', 'count', 'first_seq', 'last_seq', 'project_id',
                     'types']},
    'Digest': {'type': 'object', 'properties': {
        'from_seq': {'type': 'integer'}, 'up_to_seq': {'type': 'integer'},
        'count': {'type': 'integer'}, 'groups': {'type': 'array', 'items': {'ref': 'DigestGroup'}},
        'truncated': {'type': 'boolean'}},
        'required': ['from_seq', 'up_to_seq', 'count', 'groups', 'truncated']},
    'Acked': {'type': 'object', 'properties': {
        'up_to_seq': {'type': 'integer'}, 'changed': {'type': 'boolean'}},
        'required': ['up_to_seq', 'changed']},
    'ContextRef': {'type': 'object', 'open': True, 'properties': {
        'kind': {'type': 'string'}, 'id': {'type': 'string'},
        'version': {'type': 'integer'}, 'seq': {'type': 'integer'}},
        'required': ['kind', 'id']},
    'ContextItem': {'type': 'object', 'properties': {
        'ref': {'ref': 'ContextRef'}, 'level': {'type': 'string', 'enum': list(LEVELS)},
        'store': {'type': 'string', 'enum': list(STORES)}, 'type': {'type': 'string'},
        'source_kind': {'type': 'string'}, 'source_ref': {'type': 'string'},
        'observed_at': {'type': 'string', 'nullable': True},
        'freshness': {'type': 'string', 'enum': ['current', 'stale']},
        'relevance': {'type': 'number'}, 'signals': {'type': 'object'},
        'reason': {'type': 'string'}, 'tokens': {'type': 'integer'},
        'conflicts_with': {'type': 'array', 'items': {'type': 'string'}}},
        'required': ['ref', 'level', 'store', 'type', 'source_kind', 'source_ref',
                     'observed_at', 'freshness', 'relevance', 'signals', 'reason', 'tokens',
                     'conflicts_with']},
    'ContextExcluded': {'type': 'object', 'properties': {
        'ref': {'ref': 'ContextRef'}, 'level': {'type': 'string', 'enum': list(LEVELS)},
        'freshness': {'type': 'string', 'enum': ['current', 'stale', 'superseded']},
        'reason': {'type': 'string'}}, 'required': ['ref', 'level', 'freshness', 'reason']},
    'ContextConflict': {'type': 'object', 'properties': {
        'items': {'type': 'array', 'items': {'type': 'string'}},
        'preferred': {'type': 'string'}, 'kind': {'type': 'string'},
        'reason': {'type': 'string'}}, 'required': ['items', 'preferred', 'kind', 'reason']},
    'ContextBudget': {'type': 'object', 'properties': {
        'limit_tokens': {'type': 'integer'}, 'used_tokens': {'type': 'integer'},
        'levels': {'type': 'object'}}, 'required': ['limit_tokens', 'used_tokens', 'levels']},
    'ContextPreview': {'type': 'object', 'open': True, 'properties': {
        'subject_kind': {'type': 'string', 'enum': list(entities.CONTEXT_SUBJECTS)},
        'subject_id': {'type': 'string'}, 'workspace_id': {'type': 'string'},
        'project_id': {'type': 'string', 'nullable': True},
        'as_of_seq': {'type': 'integer'}, 'as_of_at': {'type': 'string', 'nullable': True},
        'query': {'type': 'string'},
        'levels': {'type': 'array', 'items': {'type': 'string', 'enum': list(LEVELS)}},
        'budget': {'ref': 'ContextBudget'}, 'scoring': {'type': 'object'},
        'items': {'type': 'array', 'items': {'ref': 'ContextItem'}},
        'excluded': {'type': 'array', 'items': {'ref': 'ContextExcluded'}},
        'conflicts': {'type': 'array', 'items': {'ref': 'ContextConflict'}},
        'assumptions': {'type': 'array', 'items': {'type': 'string'}},
        'missing_information': {'type': 'array', 'items': {'type': 'string'}}},
        'required': ['subject_kind', 'subject_id', 'workspace_id', 'project_id', 'as_of_seq',
                     'as_of_at', 'query', 'levels', 'budget', 'scoring', 'items', 'excluded',
                     'conflicts', 'assumptions', 'missing_information']},
    'ContextPackage': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'version': {'type': 'integer'},
        'created_at': {'type': 'string'}, 'subject_kind': {'type': 'string'},
        'subject_id': {'type': 'string'}, 'as_of_seq': {'type': 'integer'},
        'budget': {'ref': 'ContextBudget'},
        'items': {'type': 'array', 'items': {'ref': 'ContextItem'}},
        'excluded': {'type': 'array', 'items': {'ref': 'ContextExcluded'}},
        'conflicts': {'type': 'array', 'items': {'ref': 'ContextConflict'}}},
        'required': ['id', 'version', 'created_at', 'subject_kind', 'subject_id', 'as_of_seq',
                     'budget', 'items', 'excluded', 'conflicts']},
    'KnowledgeList': {'type': 'object', 'properties': {
        'knowledge': {'type': 'array', 'items': {'ref': 'KnowledgeItem'}}},
        'required': ['knowledge']},
    # P21 slice F (p21-design-gate D7): the command bar's Core search
    'SearchResult': {'type': 'object', 'properties': {
        'missions': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'id': {'type': 'string'}, 'title': {'type': 'string'},
            'state': {'type': 'string'}, 'version': {'type': 'integer'}},
            'required': ['id', 'title', 'state', 'version']}},
        'projects': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'id': {'type': 'string'}, 'name': {'type': 'string'}}, 'required': ['id', 'name']}},
        'knowledge': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'id': {'type': 'string'}, 'title': {'type': 'string'}}, 'required': ['id', 'title']}}},
        'required': ['missions', 'projects', 'knowledge']},
    'KnowledgeDetail': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'state': {'type': 'string'},
        'chain': {'type': 'array', 'items': {'type': 'string'}},
        'relations': {'type': 'array', 'items': {'type': 'object'}}},
        'required': ['id', 'state', 'chain', 'relations']},
    'KnowledgeChanged': {'type': 'object', 'open': True, 'properties': {
        'knowledge_item': {'ref': 'KnowledgeItem'}, 'changed': {'type': 'boolean'}},
        'required': ['knowledge_item', 'changed']},
    'Forgotten': {'type': 'object', 'properties': {
        'dry_run': {'type': 'boolean'}, 'mode': {'type': 'string', 'enum': ['retract', 'purge']},
        'changes': {'type': 'array', 'items': {'type': 'object'}},
        'changed': {'type': 'boolean'}}, 'required': ['dry_run', 'mode', 'changes', 'changed']},
    'ConsolidationRequested': {'type': 'object', 'properties': {
        'project_id': {'type': 'string'}, 'max_items': {'type': 'integer'},
        'seq': {'type': 'integer'}}, 'required': ['project_id', 'max_items', 'seq']},
    'FeedbackRecorded': {'type': 'object', 'properties': {
        'feedback_id': {'type': 'string'},
        'promoted': {'ref': 'KnowledgeItem', 'nullable': True}, 'seq': {'type': 'integer'}},
        'required': ['feedback_id', 'promoted', 'seq']},
    'Meeting': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'name': {'type': 'string'},
        'held_at': {'type': 'string', 'nullable': True},
        'project_id': {'type': 'string', 'nullable': True},
        'notes_artifact_id': {'type': 'string', 'nullable': True}},
        'required': ['id', 'name', 'held_at', 'project_id']},
    'MeetingImported': {'type': 'object', 'properties': {
        'meeting': {'ref': 'Meeting'}, 'changed': {'type': 'boolean'}},
        'required': ['meeting', 'changed']},
    'RouteDecision': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'purpose': {'type': 'string', 'nullable': True},
        'decided_by': {'type': 'string', 'nullable': True},
        'selected': {'type': 'string', 'nullable': True},
        'model': {'type': 'string', 'nullable': True},
        'candidates': {'type': 'array', 'items': {'type': 'object'}},
        'explanation': {'type': 'string'},
        'outcome': {'type': 'object', 'nullable': True}},
        'required': ['id', 'selected', 'candidates', 'explanation', 'outcome']},
    'RouteDecisionList': {'type': 'object', 'properties': {
        'route_decisions': {'type': 'array', 'items': {'ref': 'RouteDecision'}}},
        'required': ['route_decisions']},
    'ProviderTerms': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'},
        'headless': {'type': 'string', 'enum': list(entities.TERMS)},
        'rotation': {'type': 'string', 'enum': list(entities.TERMS)},
        'note': {'type': 'string'}}, 'required': ['id', 'headless', 'rotation']},
    'ProviderTermsList': {'type': 'object', 'properties': {
        'provider_terms': {'type': 'array', 'items': {'ref': 'ProviderTerms'}}},
        'required': ['provider_terms']},
    'ResourcePolicy': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'account_id': {'type': 'string'},
        'priority': {'type': 'integer'}, 'allocation_pct': {'type': 'integer'},
        'reserve_pct': {'type': 'integer'}, 'brain_reserve_pct': {'type': 'integer'},
        'fallback': {'type': 'string', 'enum': ['allow', 'ask', 'deny']},
        'budgets': {'type': 'object', 'nullable': True}, 'version': {'type': 'integer'},
        'consumption': {'type': 'string', 'enum': list(entities.CONSUMPTION)}},
        'required': ['id', 'account_id', 'priority', 'allocation_pct', 'reserve_pct',
                     'brain_reserve_pct', 'fallback', 'version', 'consumption']},
    'Account': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'harness_id': {'type': 'string'}, 'label': {'type': 'string'},
        'auth_kind': {'type': 'string', 'enum': list(entities.AUTH_KINDS)},
        'health': {'type': 'string', 'enum': sorted(states.states('account_health'))},
        'resource_policy': {'ref': 'ResourcePolicy', 'nullable': True},
        'usage': {'type': 'object', 'nullable': True}, 'version': {'type': 'integer'},
        # ADR-0043 §3, §4 (P21): its consumption and effective policy, as the router reads them
        'policy': {'type': 'object', 'nullable': True}, 'ledger': {'ref': 'Ledger'},
        'consumers': {'type': 'array', 'items': {'ref': 'Consumer'}}},
        'required': ['id', 'harness_id', 'label', 'auth_kind', 'health', 'resource_policy',
                     'usage', 'version', 'policy', 'ledger', 'consumers']},
    # ADR-0043 §3: one live item of an account, the fields its clients name
    'Consumer': {'type': 'object', 'properties': {
        'kind': {'type': 'string', 'enum': ['execution', 'own_call']}, 'id': {'type': 'string'},
        'purpose': {'type': 'string', 'nullable': True},
        'mission_id': {'type': 'string', 'nullable': True},
        'task_key': {'type': 'string', 'nullable': True},
        'state': {'type': 'string', 'nullable': True},
        'attempt': {'type': 'integer', 'nullable': True},
        'account_id': {'type': 'string', 'nullable': True}},
        'required': ['kind', 'id']},
    # ADR-0048 §3: what was reported today is a lower bound unless `complete` says so
    'Ledger': {'type': 'object', 'properties': {
        'tokens_today': {'type': 'integer'}, 'cost_today': {'type': 'number'},
        'running': {'type': 'integer'}, 'complete': {'ref': 'LedgerComplete'}},
        'required': ['tokens_today', 'cost_today', 'running', 'complete']},
    'LedgerComplete': {'type': 'object', 'properties': {
        'tokens': {'type': 'boolean'}, 'cost': {'type': 'boolean'}},
        'required': ['tokens', 'cost']},
    # an account's global CLAUDE.md or a project's: `hash` is what a write is based on,
    # `none` with no file
    'ClaudeMd': {'type': 'object', 'properties': {
        'exists': {'type': 'boolean'}, 'hash': {'type': 'string'}, 'size': {'type': 'integer'},
        'text': {'type': 'string'},
        'parts': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'block': {'type': 'string', 'nullable': True}, 'text': {'type': 'string'},
            'tokens': {'type': 'integer'}}, 'required': ['block', 'text', 'tokens']}},
        'imports': {'type': 'array', 'items': {'type': 'string'}},
        'versions': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'id': {'type': 'string'}, 'at': {'type': 'string'}, 'size': {'type': 'integer'}},
            'required': ['id', 'at', 'size']}},
        'version': {'type': 'object', 'properties': {'id': {'type': 'string'},
                                                     'text': {'type': 'string'}},
                    'required': ['id', 'text']}},
        'required': ['exists', 'hash', 'size', 'text', 'parts', 'imports', 'versions']},
    # which CLAUDE.md and AGENTS.md files a session in a project loads; `exists` is null when the place
    # was not looked at, and `unread` says why
    'LoadedClaudeMd': {'type': 'object', 'properties': {
        'files': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'kind': {'type': 'string',
                     'enum': ['account', 'parent', 'project', 'local', 'agents']},
            # an AGENTS.md only: whether Claude Code reads it here; null when not known
            'claude_reads': {'type': 'boolean', 'nullable': True},
            'account': {'type': 'string', 'nullable': True}, 'path': {'type': 'string'},
            'editable': {'type': 'boolean'},
            'exists': {'type': 'boolean', 'nullable': True},
            'size': {'type': 'integer', 'nullable': True},
            'tokens': {'type': 'integer', 'nullable': True},
            'unread': {'type': 'string', 'nullable': True,
                       'enum': ['link', 'too_large', 'network', 'no_permission', 'not_a_file',
                                'unreadable', 'time']},
            'imports': {'type': 'array', 'items': {'type': 'object', 'properties': {
                'name': {'type': 'string'}, 'exists': {'type': 'boolean', 'nullable': True}},
                'required': ['name', 'exists']}},
            'more_imports': {'type': 'integer'}},
            'required': ['kind', 'account', 'path', 'editable', 'exists', 'size', 'tokens',
                         'unread', 'imports', 'more_imports']}},
        'more_files': {'type': 'integer'}, 'cut': {'type': 'boolean'},
        'tokens': {'type': 'integer'}, 'per_account': {'type': 'boolean'},
        'limits': {'type': 'object', 'properties': {
            'files': {'type': 'integer'}, 'imports': {'type': 'integer'},
            'seconds': {'type': 'number'}}, 'required': ['files', 'imports', 'seconds']}},
        'required': ['files', 'more_files', 'cut', 'tokens', 'per_account', 'limits']},
    'ClaudeMdSaved': {'type': 'object', 'properties': {
        'hash': {'type': 'string'}, 'size': {'type': 'integer'}, 'changed': {'type': 'boolean'}},
        'required': ['hash', 'size', 'changed']},
    # Q500: what to do in the window that just opened; no path, program or argument
    'SignInOpened': {'type': 'object', 'properties': {
        'account_id': {'type': 'string'}, 'text': {'type': 'string'}},
        'required': ['account_id', 'text']},
    'AccountList': {'type': 'object', 'properties': {
        'accounts': {'type': 'array', 'items': {'ref': 'Account'}}}, 'required': ['accounts']},
    # P20 D6 (ADR-0049): one opt-in row, its owner named; and an execution's inventory
    'OptIn': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'kind': {'type': 'string', 'enum': list(entities.OPT_IN_KINDS)},
        'name': {'type': 'string'}, 'opted_in': {'type': 'boolean'},
        'owner': {'type': 'string', 'enum': ['account', 'project']},
        'owner_id': {'type': 'string'},
        'account_id': {'type': 'string', 'nullable': True},
        'project_id': {'type': 'string', 'nullable': True}, 'version': {'type': 'integer'},
        'updated_at': {'type': 'string'}},
        'required': ['id', 'kind', 'name', 'opted_in', 'version']},
    'OptInList': {'type': 'object', 'properties': {
        'opt_ins': {'type': 'array', 'items': {'ref': 'OptIn'}}}, 'required': ['opt_ins']},
    'OptInChanged': {'type': 'object', 'properties': {
        'opt_in': {'ref': 'OptIn', 'nullable': True}, 'changed': {'type': 'boolean'}},
        'required': ['opt_in', 'changed']},
    'LoadableItem': {'type': 'object', 'properties': {
        'kind': {'type': 'string', 'enum': list(entities.OPT_IN_KINDS)},
        'name': {'type': 'string'}, 'from': {'type': 'string'}, 'on': {'type': 'boolean'},
        'opted_in': {'type': 'boolean'}, 'fixed': {'type': 'string', 'nullable': True},
        'note': {'type': 'string', 'nullable': True}, 'brings': {'type': 'string'},
        'skills': {'type': 'array', 'items': {'type': 'string'}},
        'confirm': {'type': 'string', 'nullable': True},
        'digest': {'type': 'string', 'nullable': True}, 'title': {'type': 'string'},
        'state': {'type': 'string'}, 'elsewhere': {'type': 'string', 'nullable': True},
        'opt_in_id': {'type': 'string', 'nullable': True}},
        'required': ['kind', 'name', 'from', 'on', 'opted_in', 'fixed', 'note', 'brings',
                     'skills', 'confirm', 'digest', 'title', 'state', 'elsewhere', 'opt_in_id']},
    'Loadable': {'type': 'object', 'properties': {
        'owner': {'type': 'string', 'enum': ['account', 'project']},
        'owner_id': {'type': 'string'},
        'items': {'type': 'array', 'items': {'ref': 'LoadableItem'}},
        'notes': {'type': 'array', 'items': {'type': 'string'}},
        'unreadable': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'file': {'type': 'string'}, 'error': {'type': 'string'}},
            'required': ['file', 'error']}}},
        'required': ['owner', 'owner_id', 'items', 'notes', 'unreadable']},
    'Hook': {'type': 'object', 'properties': {
        'event': {'type': 'string'}, 'when': {'type': 'string'}, 'matcher': {'type': 'string'},
        'type': {'type': 'string'}, 'command': {'type': 'string', 'nullable': True},
        'cut': {'type': 'boolean'}, 'timeout': {'type': 'number', 'nullable': True},
        'source': {'type': 'string', 'enum': ['account', 'project', 'local', 'plugin', 'managed']},
        'from': {'type': 'string'}, 'on': {'type': 'boolean'},
        'off': {'type': 'string', 'nullable': True}},
        'required': ['event', 'when', 'matcher', 'type', 'command', 'cut', 'timeout', 'source',
                     'from', 'on', 'off']},
    'HookList': {'type': 'object', 'properties': {
        'owner': {'type': 'string', 'enum': ['account', 'project']},
        'owner_id': {'type': 'string'},
        'hooks': {'type': 'array', 'items': {'ref': 'Hook'}},
        'notes': {'type': 'array', 'items': {'type': 'string'}},
        'unreadable': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'file': {'type': 'string'}, 'error': {'type': 'string'}},
            'required': ['file', 'error']}},
        'skipped': {'type': 'integer'}, 'more': {'type': 'integer'}, 'read': {'type': 'boolean'}},
        'required': ['owner', 'owner_id', 'hooks', 'notes', 'unreadable', 'skipped', 'more',
                     'read']},
    'InventoryItem': {'type': 'object', 'open': True, 'properties': {
        'source': {'type': 'string'}, 'type': {'type': 'string'}, 'name': {'type': 'string'},
        'status': {'type': 'string'}}, 'required': ['source', 'type', 'name', 'status']},
    'Inventory': {'type': 'object', 'open': True, 'properties': {
        'inventory_version': {'type': 'integer'}, 'observed': {'type': 'boolean'},
        'flags': {'type': 'object'},
        'opt_ins': {'type': 'array', 'items': {'type': 'object'}},
        'items': {'type': 'array', 'items': {'ref': 'InventoryItem'}},
        'truncated': {'type': 'boolean'}, 'unavailable': {'type': 'string'}},
        'required': []},
    'Harness': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'installed': {'type': 'boolean'},
        'capabilities': {'type': 'array', 'items': {'type': 'string'}},
        'enforcement': {'type': 'string', 'nullable': True},
        'structured_output': {'type': 'string', 'nullable': True},
        'models': {'type': 'array', 'items': {'type': 'object'}},
        'permission_modes': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'id': {'type': 'string'}, 'name': {'type': 'string'},
            'meaning': {'type': 'string'},
            'not_for': {'type': 'array', 'items': {'type': 'string'}}},
            'required': ['id', 'name', 'meaning', 'not_for']}},
        'presets': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'name': {'type': 'string'}, 'meaning': {'type': 'string'},
            'model': {'type': 'string'}, 'effort': {'type': 'string'}},
            'required': ['name', 'meaning', 'model', 'effort']}},
        'execution': {'type': 'boolean'}, 'calls': {'type': 'boolean'},
        'unprobed': {'type': 'boolean'},
        'breaker': {'ref': 'HarnessBreaker', 'nullable': True}},
        'required': ['id', 'installed', 'capabilities', 'models', 'execution', 'calls']},
    # O7's start breaker (T-106): open (not routed to until `until`) or half-open
    # (one task may try); `error` is why its last start failed
    'HarnessBreaker': {'type': 'object', 'properties': {
        'state': {'type': 'string', 'enum': ['open', 'half_open']},
        'until': {'type': 'string', 'nullable': True},
        'error': {'type': 'string', 'nullable': True}},
        'required': ['state', 'until', 'error']},
    'HarnessList': {'type': 'object', 'properties': {
        'harnesses': {'type': 'array', 'items': {'ref': 'Harness'}}},
        'required': ['harnesses']},
    # P22-42: `installed`, `newest` and `command` are null when there is none to show
    'UpdateRow': {'type': 'object', 'properties': {
        'id': {'type': 'string'}, 'name': {'type': 'string'},
        'installed': {'type': 'string', 'nullable': True},
        'newest': {'type': 'string', 'nullable': True},
        'checked_at': {'type': 'string', 'nullable': True},
        'state': {'type': 'string', 'enum': ['up_to_date', 'update_available', 'not_checked',
                                            'check_failed', 'not_installed', 'unknown',
                                            'no_check']},
        'status': {'type': 'string'}, 'command': {'type': 'string', 'nullable': True},
        'programs': {'type': 'array', 'items': {'type': 'string'}},
        # present only when the tool's updater can be run: the words to confirm it with
        'confirm': {'type': 'string'}},
        'required': ['id', 'name', 'installed', 'newest', 'checked_at', 'state', 'status',
                     'command']},
    # fyq1811: what to do in the window that just opened; no program or argument
    'UpdateOpened': {'type': 'object', 'properties': {
        'tool': {'type': 'string'}, 'text': {'type': 'string'}}, 'required': ['tool', 'text']},
    'UpdateList': {'type': 'object', 'properties': {
        'tools': {'type': 'array', 'items': {'ref': 'UpdateRow'}},
        'checking': {'type': 'boolean'}},
        'required': ['tools', 'checking']},
    # P22-43: counts and bytes per account and group; a conversation is named by its date and
    # the last folder name of its project, never by a path
    'DiskTotal': {'type': 'object', 'properties': {
        'files': {'type': 'integer'}, 'bytes': {'type': 'integer'}},
        'required': ['files', 'bytes']},
    'DiskStore': {'type': 'object', 'properties': {
        'store': {'type': 'string'}, 'files': {'type': 'integer'}, 'bytes': {'type': 'integer'}},
        'required': ['store', 'files', 'bytes']},
    'DiskConversation': {'type': 'object', 'properties': {
        'project': {'type': 'string'}, 'date': {'type': 'string'}, 'bytes': {'type': 'integer'}},
        'required': ['project', 'date', 'bytes']},
    'DiskAccount': {'type': 'object', 'properties': {
        'account': {'type': 'string'}, 'days': {'type': 'integer'},
        'days_from': {'type': 'string', 'enum': ['settings', 'default']},
        'skipped': {'type': 'string', 'nullable': True},
        'linked': {'type': 'array', 'items': {'type': 'string'}},
        'caches': {'type': 'array', 'items': {'ref': 'DiskStore'}},
        'conversations': {'type': 'array', 'items': {'ref': 'DiskConversation'}}},
        'required': ['account', 'days', 'days_from', 'skipped', 'linked', 'caches',
                     'conversations']},
    'MigrationRecorded': {'type': 'object', 'properties': {
        'id': {'type': 'string'}, 'state': {'type': 'string', 'enum': list(states.states('migration'))},
        'snapshot_id': {'type': 'string'}, 'records': {'type': 'integer'},
        'added': {'type': 'integer'}, 'already': {'type': 'boolean'}},
        'required': ['id', 'state', 'snapshot_id', 'records', 'added', 'already']},
    'MigrationReport': {'type': 'object', 'properties': {
        'id': {'type': 'string'}, 'state': {'type': 'string', 'enum': list(states.states('migration'))},
        'snapshot_id': {'type': 'string'}, 'extracted_at': {'type': 'string'},
        'tool_version': {'type': 'string'}, 'records': {'type': 'integer'},
        'kinds': {'type': 'object', 'open': True, 'properties': {}},
        'folders': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'folder': {'type': 'string'},
            'counts': {'type': 'object', 'open': True, 'properties': {}}},
            'required': ['folder', 'counts']}},
        'notes': {'type': 'array', 'nullable': True, 'items': {'type': 'string'}},
        'unread': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'folder': {'type': 'string'}, 'path': {'type': 'string'},
            'parsed': {'type': 'string'}}, 'required': ['folder', 'path', 'parsed']}},
        'left_out': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'folder': {'type': 'string'}, 'path': {'type': 'string'},
            'classification': {'type': 'string'}, 'reason': {'type': 'string'}},
            'required': ['folder', 'path', 'classification', 'reason']}}},
        'required': ['id', 'state', 'snapshot_id', 'extracted_at', 'tool_version', 'records',
                     'kinds', 'folders', 'notes', 'unread', 'left_out']},
    'DiskPreview': {'type': 'object', 'properties': {
        'state': {'type': 'string', 'enum': ['ready', 'running', 'removing']},
        'preview_id': {'type': 'string', 'nullable': True},
        'accounts': {'type': 'array', 'items': {'ref': 'DiskAccount'}},
        'caches': {'ref': 'DiskTotal'}, 'conversations': {'ref': 'DiskTotal'},
        # the outcome of a removal nobody was given yet
        'removal': {'ref': 'DiskResult', 'nullable': True}},
        'required': ['state', 'preview_id', 'accounts', 'caches', 'conversations', 'removal']},
    'DiskSkipped': {'type': 'object', 'properties': {
        'account': {'type': 'string'}, 'why': {'type': 'string'}},
        'required': ['account', 'why']},
    'DiskResult': {'type': 'object', 'properties': {
        'state': {'type': 'string', 'enum': ['done', 'running']},
        'removed': {'type': 'integer'}, 'bytes': {'type': 'integer'},
        'kept': {'type': 'integer'}, 'failed': {'type': 'integer'},
        'stopped': {'type': 'boolean'},
        'skipped': {'type': 'array', 'items': {'ref': 'DiskSkipped'}}},
        'required': ['state', 'removed', 'bytes', 'kept', 'failed', 'stopped', 'skipped']},
    # ADR-0036 §7: catalogue rows and offers, never mixed
    'ModelTool': {'type': 'object', 'properties': {
        'harness_id': {'type': 'string'}, 'name': {'type': 'string'},
        'installed': {'type': 'boolean'},
        'notes': {'type': 'array', 'items': {'type': 'string'}}},
        'required': ['harness_id', 'name', 'installed', 'notes']},
    'CatalogueModel': {'type': 'object', 'properties': {
        'harness_id': {'type': 'string'}, 'id': {'type': 'string'}, 'name': {'type': 'string'},
        'family': {'type': 'string', 'nullable': True},
        'provider': {'type': 'string', 'nullable': True},
        'context_window': {'type': 'integer', 'nullable': True},
        'efforts': {'type': 'array', 'items': {'type': 'string'}},
        'source': {'type': 'string', 'enum': ['bundled', 'cache', 'pi_package']},
        'observed_at': {'type': 'string', 'nullable': True}},
        'required': ['harness_id', 'id', 'name', 'family', 'provider', 'context_window',
                     'efforts', 'source', 'observed_at']},
    'ModelOffer': {'type': 'object', 'properties': {
        'harness_id': {'type': 'string'}, 'account_id': {'type': 'string'},
        'account_label': {'type': 'string'}, 'model_id': {'type': 'string'},
        'name': {'type': 'string'}, 'context_window': {'type': 'integer', 'nullable': True},
        'state': {'type': 'string', 'enum': ['AVAILABLE', 'NOT_CONFIGURED', 'DISABLED',
                                            'HARNESS_UNSUPPORTED', 'AUTH_REQUIRED',
                                            'HEALTH_CHECK_FAILED', 'UNAVAILABLE']},
        'reason': {'type': 'string', 'nullable': True},
        'until': {'type': 'string', 'nullable': True},
        'served_at': {'type': 'string', 'nullable': True}},
        'required': ['harness_id', 'account_id', 'account_label', 'model_id', 'name',
                     'context_window', 'state', 'reason', 'until', 'served_at']},
    'ModelList': {'type': 'object', 'properties': {
        'tools': {'type': 'array', 'items': {'ref': 'ModelTool'}},
        'catalogue': {'type': 'array', 'items': {'ref': 'CatalogueModel'}},
        'offers': {'type': 'array', 'items': {'ref': 'ModelOffer'}}},
        'required': ['tools', 'catalogue', 'offers']},
    # ── executions (P11, p11-design-gate §21) ──
    'Execution': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'task_id': {'type': 'string'},
        'mission_id': {'type': 'string'}, 'attempt': {'type': 'integer'},
        'state': {'type': 'string', 'enum': sorted(states.states('execution'))},
        'harness_id': {'type': 'string', 'nullable': True},
        'account_id': {'type': 'string', 'nullable': True},
        'pid': {'type': 'integer', 'nullable': True},
        'process_seq': {'type': 'integer'}, 'stream_offset': {'type': 'integer'},
        'usage': {'type': 'object', 'nullable': True},
        'stop_reason': {'type': 'string', 'nullable': True},
        'exit_reason': {'type': 'string', 'nullable': True},
        'charged': {'type': 'boolean', 'nullable': True}, 'version': {'type': 'integer'},
        'end_state_digest': {'type': 'string', 'nullable': True},
        'served_model': {'type': 'string', 'nullable': True},
        'served_level': {'type': 'string', 'nullable': True,
                         'enum': list(entities.PROVENANCE_LEVELS)},
        'model_revision': {'type': 'string', 'nullable': True},
        'current_action': {'ref': 'CurrentAction', 'nullable': True},
        'artifacts': {'type': 'array', 'items': {'type': 'object'}},
        'context': {'ref': 'ContextState'}, 'handoff': {'ref': 'Handoff'},
        'why': {'type': 'string'}, 'inventory': {'ref': 'Inventory', 'nullable': True}},
        'required': ['id', 'task_id', 'mission_id', 'attempt', 'state', 'process_seq',
                     'stream_offset', 'version', 'context']},
    'CurrentAction': {'type': 'object', 'description': (
        'The last action Core judged for this execution (P21 D6): kept after the run ends, so an '
        'ended run still shows what it did last. Its label names a host, a tool and a verb, or a '
        'fixed phrase, never an argument.'), 'properties': {
        'action_class': {'type': 'string', 'enum': list(entities.RULE_CLASSES)},
        'label': {'type': 'string'},
        'decision': {'type': 'string', 'enum': ['allow', 'deny', 'halt']},
        'seq': {'type': 'integer'}},
        'required': ['action_class', 'label', 'decision', 'seq']},
    'ExecutionList': {'type': 'object', 'properties': {
        'executions': {'type': 'array', 'items': {'ref': 'Execution'}}},
        'required': ['executions']},
    'ExecutionStopped': {'type': 'object', 'open': True, 'properties': {
        'execution_id': {'type': 'string'}, 'state': {'type': 'string'}},
        'required': ['execution_id', 'state']},
    'MissionStopped': {'type': 'object', 'properties': {
        'mission_id': {'type': 'string'},
        'stopped': {'type': 'array', 'items': {'type': 'string'}}},
        'required': ['mission_id', 'stopped']},
    'Estopped': {'type': 'object', 'properties': {
        'stopped': {'type': 'array', 'items': {'type': 'string'}},
        'armed': {'type': 'boolean'}}, 'required': ['stopped', 'armed']},
    'Rearmed': {'type': 'object', 'properties': {'armed': {'type': 'boolean'}},
                'required': ['armed']},
    'ProviderTermsDecided': {'type': 'object', 'properties': {
        'provider_terms': {'ref': 'ProviderTerms'}}, 'required': ['provider_terms']},
    # ── sessions and checkpoints (P12, p12-design-gate §19) ──
    'Session': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'harness_id': {'type': 'string'},
        'mode': {'type': 'string', 'enum': list(entities.SESSION_MODES)},
        'state': {'type': 'string', 'enum': sorted(states.states('session'))},
        'workspace_id': {'type': 'string'}, 'cwd': {'type': 'string'},
        'account_id': {'type': 'string', 'nullable': True},
        'project_id': {'type': 'string', 'nullable': True},
        'mission_id': {'type': 'string', 'nullable': True},
        'model': {'type': 'string', 'nullable': True},
        'effort': {'type': 'string', 'nullable': True},
        'permission_mode': {'type': 'string', 'nullable': True},
        'handoff_from_session_id': {'type': 'string', 'nullable': True},
        'last_seen_seq': {'type': 'integer'}, 'launch_seq': {'type': 'integer'},
        'launched_seq': {'type': 'integer'},
        'title': {'type': 'string', 'nullable': True},
        'archived_at': {'type': 'string', 'nullable': True},
        'deleting_at': {'type': 'string', 'nullable': True},
        'deleted_at': {'type': 'string', 'nullable': True},
        'delete_error': {'type': 'string', 'nullable': True},
        'shared_conversation': {'type': 'boolean'}, 'only_entry': {'type': 'boolean'},
        'version': {'type': 'integer'}},
        'required': ['id', 'harness_id', 'mode', 'state', 'workspace_id', 'cwd',
                     'last_seen_seq']},
    'SessionList': {'type': 'object', 'properties': {
        'sessions': {'type': 'array', 'items': {'ref': 'Session'}}},
        'required': ['sessions']},
    'OutsideConversations': {'type': 'object', 'properties': {
        'status': {'type': 'string', 'enum': ['ok', 'unsupported', 'no_folder', 'unreadable']},
        'conversations': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'ref': {'type': 'string'}, 'title': {'type': 'string'},
            'folder': {'type': 'string'}, 'last_used': {'type': 'string'},
            'folder_gone': {'type': 'boolean'},
            'folder_unchecked': {'type': 'boolean'},
            'held_by': {'type': 'string', 'nullable': True},
            'project_id': {'type': 'string', 'nullable': True},
            'project': {'type': 'string', 'nullable': True}},
            'required': ['ref', 'title', 'folder', 'last_used', 'folder_gone',
                         'folder_unchecked', 'held_by', 'project_id', 'project']}},
        'next_offset': {'type': 'integer', 'nullable': True}, 'cut': {'type': 'boolean'},
        'deleted': {'type': 'integer'}, 'links': {'type': 'integer'}},
        'required': ['status', 'conversations', 'next_offset', 'cut', 'deleted', 'links']},
    'SessionTranscript': {'type': 'object', 'properties': {
        'status': {'type': 'string', 'enum': ['ok', 'none', 'gone', 'unreadable', 'too_large']},
        'messages': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'role': {'type': 'string', 'enum': ['user', 'assistant']},
            'text': {'type': 'string'}, 'cut': {'type': 'boolean'}},
            'required': ['role', 'text', 'cut']}},
        'offset': {'type': 'integer'}, 'next_offset': {'type': 'integer', 'nullable': True},
        'total': {'type': 'integer'}, 'omitted': {'type': 'integer'}},
        'required': ['status', 'messages', 'offset', 'next_offset', 'total', 'omitted']},
    'SessionFileVersions': {'type': 'object', 'properties': {
        'status': {'type': 'string', 'enum': ['ok', 'unsupported', 'none', 'no_folder', 'gone',
                                              'unreadable', 'too_large']},
        'recognised': {'type': 'boolean'}, 'orphans': {'type': 'integer'},
        'files': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'id': {'type': 'string'}, 'name': {'type': 'string'},
            'versions': {'type': 'array', 'items': {'type': 'object', 'properties': {
                'v': {'type': 'integer'}, 'mtime': {'type': 'integer'},
                'size': {'type': 'integer'}}, 'required': ['v', 'mtime', 'size']}}},
            'required': ['id', 'name', 'versions']}}},
        'required': ['status', 'recognised', 'orphans', 'files']},
    'SessionFileDiff': {'type': 'object', 'properties': {
        'status': {'type': 'string', 'enum': ['ok', 'binary', 'gone', 'unreadable', 'too_large']},
        'lines': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'kind': {'type': 'string', 'enum': ['hunk', 'context', 'add', 'del', 'note']},
            'text': {'type': 'string'}}, 'required': ['kind', 'text']}},
        'omitted': {'type': 'integer'}, 'cut_lines': {'type': 'integer'},
        'masked_only': {'type': 'boolean'}, 'line_endings_changed': {'type': 'boolean'}},
        'required': ['status', 'lines', 'omitted', 'cut_lines', 'masked_only',
                     'line_endings_changed']},
    'WorktreeList': {'type': 'object', 'properties': {
        'status': {'type': 'string', 'enum': ['ok', 'missing', 'network', 'link', 'unreadable',
                                              'alternates', 'too_large']},
        'trees': {'type': 'array', 'items': {'ref': 'Worktree'}},
        'overlaps': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'a': {'type': 'string'}, 'b': {'type': 'string'}, 'count': {'type': 'integer'},
            'files': {'type': 'array', 'items': {'type': 'string'}}},
            'required': ['a', 'b', 'count', 'files']}},
        'overlaps_unknown': {'type': 'array', 'items': {'type': 'string'}},
        'trees_cut': {'type': 'boolean'}, 'time_cut': {'type': 'boolean'},
        'new_files_counted': {'type': 'boolean'},
        'bounds': {'type': 'object', 'properties': {
            'trees': {'type': 'integer'}, 'files': {'type': 'integer'},
            'seconds': {'type': 'integer'}}, 'required': ['trees', 'files', 'seconds']}},
        'required': ['status', 'trees', 'overlaps', 'overlaps_unknown', 'trees_cut', 'time_cut',
                     'new_files_counted', 'bounds']},
    'Worktree': {'type': 'object', 'properties': {
        'id': {'type': 'string'}, 'name': {'type': 'string'}, 'path': {'type': 'string'},
        'branch': {'type': 'string'}, 'head': {'type': 'string'}, 'main': {'type': 'boolean'},
        'state': {'type': 'string', 'enum': ['ok', 'bare', 'gone', 'network', 'link',
                                             'unreadable', 'timed_out', 'windows_only',
                                             'too_large']},
        'behind_links': {'type': 'array', 'items': {'type': 'string'}},
        'detached': {'type': 'boolean'}, 'unborn': {'type': 'boolean'},
        'locked': {'type': 'boolean'}, 'changed': {'type': 'integer', 'nullable': True},
        'changed_cut': {'type': 'boolean'}, 'ahead': {'type': 'integer', 'nullable': True},
        'behind': {'type': 'integer', 'nullable': True},
        'against': {'type': 'string', 'nullable': True},
        'executions': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'id': {'type': 'string'}, 'mission_id': {'type': 'string'},
            'state': {'type': 'string'}}, 'required': ['id', 'mission_id', 'state']}},
        'sessions': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'id': {'type': 'string'}, 'state': {'type': 'string'}, 'title': {'type': 'string'}},
            'required': ['id', 'state', 'title']}}},
        'required': ['id', 'name', 'path', 'branch', 'head', 'main', 'state', 'detached',
                     'unborn', 'locked', 'changed', 'changed_cut', 'ahead', 'behind', 'against',
                     'executions', 'sessions', 'behind_links']},
    'WorktreeReviewRequested': {'type': 'object', 'properties': {
        'repository_id': {'type': 'string'}, 'tree': {'type': 'string'},
        'of': {'type': 'string', 'enum': ['working', 'staged', 'branch']},
        'seq': {'type': 'integer'}}, 'required': ['repository_id', 'tree', 'of', 'seq']},
    'WorktreeMergePreview': {'type': 'object', 'properties': {
        'status': {'type': 'string', 'enum': ['ok', 'conflict', 'refused']},
        'why': {'type': 'string'}, 'branch': {'type': 'string'}, 'head': {'type': 'string'},
        'into': {'type': 'string'}, 'into_head': {'type': 'string'},
        'commits': {'type': 'integer'}, 'files': {'type': 'integer'},
        'left_behind': {'type': 'integer'},
        'conflicts': {'type': 'array', 'items': {'type': 'string'}},
        'confirm': {'type': 'string'}},
        'required': ['status', 'why', 'branch', 'head', 'into', 'into_head', 'commits', 'files',
                     'left_behind', 'conflicts', 'confirm']},
    'WorktreeMerged': {'type': 'object', 'properties': {
        'outcome': {'type': 'string', 'enum': ['merged', 'conflict', 'unconfirmed']},
        'commit': {'type': 'string', 'nullable': True}, 'says': {'type': 'string'},
        'files': {'type': 'array', 'items': {'type': 'string'}}},
        'required': ['outcome', 'commit', 'says', 'files']},
    'ReviewFinding': {'type': 'object', 'properties': {
        'file': {'type': 'string'}, 'line': {'type': 'integer', 'nullable': True},
        'severity': {'type': 'string', 'enum': ['critical', 'high', 'medium', 'low']},
        'category': {'type': 'string'}, 'confidence': {'type': 'integer'},
        'summary': {'type': 'string'}, 'detail': {'type': 'string'}},
        'required': ['file', 'line', 'severity', 'category', 'confidence', 'summary', 'detail']},
    'ReviewDone': {'type': 'object', 'properties': {
        'at': {'type': 'string'}, 'head': {'type': 'string'}, 'summary': {'type': 'string'},
        'moved': {'type': 'boolean', 'nullable': True},
        'findings': {'type': 'array', 'items': {'ref': 'ReviewFinding'}},
        'notes': {'type': 'array', 'items': {'type': 'string'}}},
        'required': ['at', 'head', 'summary', 'moved', 'findings', 'notes']},
    'WorktreeReview': {'type': 'object', 'properties': {
        'state': {'type': 'string', 'enum': ['pending', 'ok', 'capped', 'stopped', 'gated',
                                             'unavailable', 'failed', 'invalid', 'nothing',
                                             'unreadable']},
        'says': {'type': 'string'}, 'at': {'type': 'string'},
        'review': {'ref': 'ReviewDone', 'nullable': True},
        'withheld': {'type': 'object', 'nullable': True, 'properties': {
            'at': {'type': 'string'}, 'says': {'type': 'string'}},
            'required': ['at', 'says']}},
        'required': ['state', 'says', 'at', 'review', 'withheld']},
    'WorktreeDiff': {'type': 'object', 'properties': {
        'status': {'type': 'string', 'enum': ['ok', 'bare', 'gone', 'network', 'link',
                                              'unreadable', 'timed_out', 'unborn', 'main',
                                              'missing', 'alternates', 'windows_only',
                                              'too_large']},
        'of': {'type': 'string', 'enum': ['working', 'staged', 'branch']},
        'lines': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'kind': {'type': 'string', 'enum': ['hunk', 'context', 'add', 'del', 'note']},
            'text': {'type': 'string'}}, 'required': ['kind', 'text']}},
        'omitted': {'type': 'integer'}, 'cut_lines': {'type': 'integer'},
        'files_omitted': {'type': 'integer'}, 'cut': {'type': 'boolean'},
        'head': {'type': 'string'},
        'review': {'ref': 'WorktreeReview', 'nullable': True},
        'files': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'name': {'type': 'string'}, 'shown': {'type': 'boolean'},
            'kind': {'type': 'string', 'enum': [
                'changed', 'new', 'deleted', 'untracked', 'conflicted', 'submodule', 'mode',
                'not_text', 'behind_link', 'not_compared']}}, 'required': ['name', 'kind', 'shown']}}},
        'required': ['status', 'of', 'lines', 'omitted', 'cut_lines', 'files_omitted', 'cut',
                     'head', 'files']},
    'SessionBrief': {'type': 'object', 'open': True, 'properties': {
        'as_of_seq': {'type': 'integer'}, 'session': {'type': 'object'},
        'mission': {'type': 'object', 'nullable': True}, 'changes': {'type': 'object'},
        'context': {'type': 'object'}},
        'required': ['as_of_seq', 'session', 'changes', 'context']},
    'SessionOutcome': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'state': {'type': 'string'},
        'duplicate': {'type': 'boolean'}, 'launch': {'type': 'object', 'nullable': True}},
        'required': ['id', 'state']},
    'Checkpoint': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'execution_id': {'type': 'string'},
        'mission_id': {'type': 'string'},
        'trigger': {'type': 'string', 'enum': list(entities.CHECKPOINT_TRIGGERS)},
        'next_action': {'type': 'string'}, 'as_of_seq': {'type': 'integer'}},
        'required': ['id', 'execution_id', 'mission_id', 'trigger']},
    'CheckpointList': {'type': 'object', 'properties': {
        'checkpoints': {'type': 'array', 'items': {'ref': 'Checkpoint'}}},
        'required': ['checkpoints']},
    # ── conversation and intent (P7, p7-design-gate §9) ──
    'Card': {'type': 'object', 'open': True, 'properties': {
        'type': {'type': 'string', 'enum': list(entities.CARD_TYPES)},
        'ref': {'ref': 'Subject'}}, 'required': ['type', 'ref']},
    'Message': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'conversation_id': {'type': 'string'},
        'author': {'type': 'string', 'enum': ['user', 'archeus', 'system']},
        'text': {'type': 'string'}, 'in_reply_to': {'type': 'string', 'nullable': True},
        'cards': {'type': 'array', 'items': {'ref': 'Card'}},
        'links': {'type': 'array', 'items': {'type': 'object'}},
        'intent_id': {'type': 'string', 'nullable': True}},
        'required': ['id', 'conversation_id', 'author', 'text', 'in_reply_to', 'cards',
                     'links']},
    'MessageList': {'type': 'object', 'properties': {
        'messages': {'type': 'array', 'items': {'ref': 'Message'}}}, 'required': ['messages']},
    'MessagePosted': {'type': 'object', 'properties': {
        'message_id': {'type': 'string'}, 'conversation_id': {'type': 'string'},
        'seq': {'type': 'integer'}}, 'required': ['message_id', 'conversation_id', 'seq']},
    # T-153 / P28 S2: a READ slash command's answer, in place of MessagePosted
    'ReadAnswer': {'type': 'object', 'properties': {
        'kind': {'type': 'string', 'enum': ['read']}, 'command': {'type': 'string'},
        'result': {'type': 'object', 'open': True, 'properties': {}}},
        'required': ['kind', 'command', 'result']},
    'Intent': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'message_id': {'type': 'string'},
        'kind': {'type': 'string', 'enum': list(entities.INTENT_KINDS)},
        'via': {'type': 'string', 'enum': ['grammar', 'brain']},
        'resolution': {'type': 'string', 'nullable': True,
                       'enum': list(entities.RESOLUTIONS)}},
        'required': ['id', 'message_id', 'kind', 'via', 'resolution']},
    'Replied': {'type': 'object', 'open': True, 'properties': {
        'reply_id': {'type': 'string', 'nullable': True},
        'intent_id': {'type': 'string', 'nullable': True},
        'resolution': {'type': 'string', 'nullable': True}}, 'required': []},
    'Idea': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'state': {'type': 'string',
                                            'enum': sorted(states.states('idea'))},
        'text': {'type': 'string'}, 'title': {'type': 'string'},
        'promoted_mission_id': {'type': 'string', 'nullable': True}},
        'required': ['id', 'state', 'text']},
    'IdeaList': {'type': 'object', 'properties': {
        'ideas': {'type': 'array', 'items': {'ref': 'Idea'}}}, 'required': ['ideas']},
    'Task': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'key': {'type': 'string'}, 'title': {'type': 'string'},
        'kind': {'type': 'string', 'enum': list(entities.TASK_KINDS)},
        'state': {'type': 'string', 'enum': sorted(states.states('task'))},
        'depends_on': {'type': 'array', 'items': {'type': 'string'}},
        'acceptance': {'type': 'array', 'items': {'type': 'object'}},
        'version': {'type': 'integer'},
        'integration_state': {'type': 'string', 'nullable': True,
                              'enum': sorted(states.states('integration'))}},
        'required': ['id', 'key', 'title', 'kind', 'state', 'depends_on', 'acceptance']},
    # P14 (p14-design-gate §17)
    'Automation': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'name': {'type': 'string'},
        'state': {'type': 'string', 'enum': sorted(states.states('automation'))},
        'trigger': {'type': 'object'}, 'template': {'type': 'object'},
        'project_id': {'type': 'string', 'nullable': True},
        'max_depth': {'type': 'integer'}, 'rate_limit': {'type': 'integer'},
        'armed_seq': {'type': 'integer'}, 'version': {'type': 'integer'},
        # P21 slice H (D9): a schedule trigger's next due time
        'next_run_at': {'type': 'string', 'nullable': True},
        # why a due schedule is held: its project gone or archived, or Core disarmed
        'waiting': {'type': 'string', 'nullable': True},
        'runs': {'type': 'array', 'items': {'ref': 'AutomationRun'}}},
        'required': ['id', 'name', 'state', 'trigger', 'template', 'version']},
    'AutomationRun': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'automation_id': {'type': 'string'},
        'state': {'type': 'string', 'enum': sorted(states.states('automation_run'))},
        'triggering_event_seq': {'type': 'integer'}, 'depth': {'type': 'integer'},
        'rationale': {'type': 'object', 'nullable': True},
        'reason_code': {'type': 'string', 'nullable': True},
        'reason': {'type': 'string', 'nullable': True},
        'mission_id': {'type': 'string', 'nullable': True}},
        'required': ['id', 'automation_id', 'state', 'triggering_event_seq', 'depth']},
    'AutomationList': {'type': 'object', 'properties': {
        'automations': {'type': 'array', 'items': {'ref': 'Automation'}},
        'quarantined': {'type': 'array', 'items': {'type': 'object'}}},
        'required': ['automations', 'quarantined']},
    'AutomationWritten': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'state': {'type': 'string'}, 'version': {'type': 'integer'}},
        'required': ['id', 'state', 'version']},
    'AutomationSimulation': {'type': 'object', 'properties': {
        'automation_id': {'type': 'string'}, 'days': {'type': 'integer'},
        'examined': {'type': 'integer'},
        'matched': {'type': 'array', 'items': {'type': 'object', 'open': True, 'properties': {
            'denied': {'type': 'boolean'}}}},
        # a schedule: how many times it would have come due in the window
        'scheduled': {'type': 'integer'},
        # why it could not be tried at all
        'refused': {'type': 'string'}},
        'required': ['automation_id', 'days', 'examined', 'matched']},
    'AutomationExplanation': {'type': 'object', 'properties': {
        'run': {'ref': 'AutomationRun'}, 'automation': {'type': 'object'},
        'event': {'type': 'object', 'nullable': True}, 'why': {'type': 'object'},
        'mission': {'type': 'object', 'nullable': True}},
        'required': ['run', 'automation', 'event', 'why', 'mission']},
    # P13 (p13-design-gate §21)
    'Check': {'type': 'object', 'open': True, 'properties': {
        'name': {'type': 'string'}, 'kind': {'type': 'string', 'enum': list(entities.CHECK_KINDS)},
        'result': {'type': 'string', 'enum': list(entities.CHECK_RESULTS)},
        'exit_code': {'type': 'integer', 'nullable': True},
        'output_sha256': {'type': 'string', 'nullable': True},
        'detail': {'type': 'string', 'nullable': True}},
        'required': ['name', 'kind', 'result']},
    'Verification': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'},
        'state': {'type': 'string', 'enum': sorted(states.states('verification'))},
        'subject': {'type': 'object'}, 'verifier': {'type': 'string'},
        'plan_id': {'type': 'string'}, 'criterion': {'type': 'integer', 'nullable': True},
        'execution_id': {'type': 'string', 'nullable': True},
        'revision': {'type': 'string', 'nullable': True},
        'checks': {'type': 'array', 'items': {'ref': 'Check'}},
        'criteria': {'type': 'array', 'items': {'type': 'object'}},
        'performed_by': {'type': 'object', 'nullable': True},
        'decided_by': {'type': 'string', 'nullable': True}},
        'required': ['id', 'state', 'subject', 'verifier', 'checks', 'criteria']},
    'VerificationList': {'type': 'object', 'properties': {
        'mission_id': {'type': 'string'},
        'verifications': {'type': 'array', 'items': {'ref': 'Verification'}}},
        'required': ['mission_id', 'verifications']},
    'VerificationDecided': {'type': 'object', 'properties': {
        'verification_id': {'type': 'string'}, 'state': {'type': 'string'},
        'resumed': {'type': 'boolean'}}, 'required': ['verification_id', 'state', 'resumed']},
    'Review': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'mission_id': {'type': 'string'},
        'state': {'type': 'string', 'enum': sorted(states.states('review'))},
        'reviewer': {'type': 'string'}, 'independent': {'type': 'boolean'},
        'verdict': {'type': 'string', 'nullable': True}, 'plan_id': {'type': 'string'},
        'dropped': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'list': {'type': 'string'}, 'objection': {'type': 'string'},
            'reason': {'type': 'string'}}, 'required': ['list', 'objection', 'reason']}}},
        'required': ['id', 'mission_id', 'state', 'reviewer', 'independent']},
    'ReviewList': {'type': 'object', 'properties': {
        'mission_id': {'type': 'string'},
        'reviews': {'type': 'array', 'items': {'ref': 'Review'}}},
        'required': ['mission_id', 'reviews']},
    'ReviewRecorded': {'type': 'object', 'open': True, 'properties': {
        'review_id': {'type': 'string'}, 'verdict': {'type': 'string'},
        'independent': {'type': 'boolean'}},
        'required': ['review_id', 'verdict', 'independent']},
    'HandbackWaived': {'type': 'object', 'open': True, 'properties': {
        'execution_id': {'type': 'string'}, 'report_status': {'type': 'string'}},
        'required': ['execution_id', 'report_status']},
    'TaskCancelled': {'type': 'object', 'properties': {
        'task_id': {'type': 'string'}, 'state': {'type': 'string'}},
        'required': ['task_id', 'state']},
    'IntegrationAbandoned': {'type': 'object', 'properties': {
        'task_id': {'type': 'string'}, 'integration_state': {'type': 'string'}},
        'required': ['task_id', 'integration_state']},
    'Plan': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'mission_id': {'type': 'string'},
        'plan_version': {'type': 'integer'},
        'state': {'type': 'string', 'enum': sorted(states.states('plan'))},
        'estimated_cost': {'type': 'string', 'nullable': True,
                           'enum': list(entities.COST_BANDS)},
        'supersedes_plan_id': {'type': 'string', 'nullable': True},
        'digest': {'type': 'string', 'nullable': True},
        'tasks': {'type': 'array', 'items': {'ref': 'Task'}},
        'waves': {'type': 'array', 'items': {'type': 'array', 'items': {'type': 'string'}}},
        'serialised': {'type': 'array', 'items': {'type': 'object'}},
        'current': {'type': 'boolean'}, 'current_why': {'type': 'string'},
        # P19 S2: the principal whose edit this version is (None: the planner's)
        'edited_by': {'type': 'string', 'nullable': True}, 'version': {'type': 'integer'}},
        'required': ['id', 'mission_id', 'plan_version', 'state', 'tasks', 'waves',
                     'current', 'current_why']},
    #: a task as the planner hands it to Core (planner.resolve), labelled by its editor
    'PlanTaskSpec': {'type': 'object', 'properties': {
        'key': {'type': 'string'}, 'title': {'type': 'string'},
        'kind': {'type': 'string', 'enum': list(entities.TASK_KINDS)},
        'objective': {'type': 'string', 'nullable': True},
        'expected_output': {'type': 'string', 'nullable': True},
        'boundaries': {'type': 'array', 'items': {'type': 'string'}},
        'depends_on': {'type': 'array', 'items': {'type': 'string'}},
        'action_classes': {'type': 'array', 'items': {
            'type': 'string', 'enum': list(entities.ACTION_CLASSES)}},
        'capabilities_required': {'type': 'array', 'items': {
            'type': 'string', 'enum': list(entities.CAPABILITIES)}},
        'min_model_tier': {'type': 'string', 'nullable': True,
                           'enum': list(entities.MODEL_TIERS)},
        'effort': {'type': 'string', 'nullable': True, 'enum': list(entities.EFFORTS)},
        'workspace_mode': {'type': 'string', 'nullable': True,
                           'enum': list(entities.WORKSPACE_MODES)},
        'touches': {'type': 'array', 'items': {'type': 'string'}},
        'refs': {'type': 'array', 'items': {'type': 'object'}},
        'serves': {'type': 'array', 'items': {'type': 'string'}},
        'inputs': {'type': 'array', 'items': {'type': 'object'}},
        'acceptance': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'text': {'type': 'string'},
            'check': {'type': 'string', 'enum': list(entities.CRITERION_CHECKS)}},
            'required': ['text', 'check']}},
        'estimate': {'type': 'integer'}},
        'required': ['key', 'title', 'kind']},
    'PlanEdited': {'type': 'object', 'open': True, 'properties': {
        'plan_id': {'type': 'string'}, 'plan_version': {'type': 'integer'},
        'digest': {'type': 'string'}, 'mission': {'type': 'object'},
        'changed': {'type': 'boolean'}},
        'required': ['plan_id', 'plan_version', 'digest', 'changed']},
    'PlanVersionRef': {'type': 'object', 'properties': {
        'id': {'type': 'string'}, 'plan_version': {'type': 'integer'},
        'state': {'type': 'string', 'enum': sorted(states.states('plan'))},
        'supersedes_plan_id': {'type': 'string', 'nullable': True},
        'digest': {'type': 'string', 'nullable': True}},
        'required': ['id', 'plan_version', 'state', 'supersedes_plan_id', 'digest']},
    'MissionPlan': {'type': 'object', 'properties': {
        'mission_id': {'type': 'string'}, 'plan': {'ref': 'Plan', 'nullable': True},
        'versions': {'type': 'array', 'items': {'ref': 'PlanVersionRef'}}},
        'required': ['mission_id', 'plan', 'versions']},
    # ── policy and approvals (P9, p9-design-gate §18) ──
    'Policies': {'type': 'object', 'open': True, 'properties': {
        'builtin': {'type': 'array', 'items': {'type': 'object'}},
        'profiles': {'type': 'object'}, 'profiles_version': {'type': 'integer'},
        'rules': {'type': 'array', 'items': {'ref': 'PolicyRule'}},
        'user_profile': {'type': 'string', 'enum': list(entities.AUTONOMY_PROFILES)},
        'policy_version': {'type': 'string'}},
        'required': ['builtin', 'profiles', 'rules', 'user_profile', 'policy_version']},
    'PolicyRule': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'scope_level': {'type': 'string'},
        'action_class': {'type': 'string'}, 'decision': {'type': 'string'},
        'revision': {'type': 'integer'}, 'retired_at': {'type': 'string', 'nullable': True},
        # a live user ALLOW rule only (Q430); null: never used
        'last_used_at': {'type': 'string', 'nullable': True}, 'unused': {'type': 'boolean'}},
        'required': ['id', 'scope_level', 'action_class', 'decision', 'revision']},
    'RuleWritten': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'version': {'type': 'integer'}},
        'required': ['id', 'version']},
    'RulesRetired': {'type': 'object', 'open': True, 'properties': {
        'retired': {'type': 'array', 'items': {'type': 'string'}},
        'skipped': {'type': 'array', 'items': {'type': 'object'}}},
        'required': ['retired', 'skipped']},
    'ProfileSet': {'type': 'object', 'open': True, 'properties': {
        'scope': {'type': 'string'}, 'profile': {'type': 'string', 'nullable': True}},
        'required': ['scope', 'profile']},
    'Simulation': {'type': 'object', 'open': True, 'properties': {
        'decision': {'type': 'string'}, 'reason': {'type': 'string'},
        'simulated': {'type': 'boolean'}}, 'required': ['decision', 'reason', 'simulated']},
    'PolicyDecision': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'stage': {'type': 'string'}, 'decision': {'type': 'string'},
        'outcome': {'type': 'string', 'nullable': True}, 'reason': {'type': 'string'},
        'items': {'type': 'array', 'items': {'type': 'object'}},
        'policy_version': {'type': 'string', 'nullable': True}},
        'required': ['id', 'stage', 'decision', 'reason', 'items']},
    'PolicyDecisionList': {'type': 'object', 'properties': {
        'policy_decisions': {'type': 'array', 'items': {'ref': 'PolicyDecision'}}},
        'required': ['policy_decisions']},
    'Approval': {'type': 'object', 'open': True, 'properties': {
        'id': {'type': 'string'}, 'kind': {'type': 'string'},
        'state': {'type': 'string', 'enum': sorted(states.states('approval'))},
        'action_hash': {'type': 'string'}, 'mission_id': {'type': 'string'},
        'plan_id': {'type': 'string'}, 'presented': {'type': 'object'},
        'expires_at': {'type': 'string'}, 'step_up': {'type': 'boolean'},
        'eligible': {'type': 'boolean'}, 'eligible_why': {'type': 'string', 'nullable': True},
        'refuse_eligible': {'type': 'boolean'},
        'version': {'type': 'integer'}},
        'required': ['id', 'kind', 'state', 'action_hash', 'mission_id', 'plan_id',
                     'presented', 'expires_at', 'eligible', 'version']},
    'ApprovalList': {'type': 'object', 'properties': {
        'approvals': {'type': 'array', 'items': {'ref': 'Approval'}}},
        'required': ['approvals']},
    'Decided': {'type': 'object', 'open': True, 'properties': {
        'approval_id': {'type': 'string'}, 'state': {'type': 'string'},
        'decision': {'type': 'string', 'nullable': True}, 'changed': {'type': 'boolean'},
        'version': {'type': 'integer'}},
        'required': ['approval_id', 'state', 'changed', 'version']},
    'ApiError': {'type': 'object', 'properties': {'error': {'type': 'string'},
                                               'detail': {'type': 'object'}},
              'required': ['error', 'detail']},
}

CREATE_MISSION = {'type': 'object', 'properties': {
    'title': {'type': 'string', 'maxLength': TITLE_MAX},
    'objective': {'type': 'string', 'maxLength': TEXT_MAX},
    'project_id': ID_NULL,
    'success_criteria': {'type': 'array', 'maxItems': CRITERIA_MAX,
                          'items': {'ref': 'Criterion'}},
    'from_session': ID_NULL,
    'idempotency_key': KEY}, 'required': ['title', 'objective', 'idempotency_key']}
KEYED = {'type': 'object', 'properties': {'idempotency_key': KEY},
         'required': ['idempotency_key']}
#: Q518: a paired client's PIN, where the command may ask for it
_PROOF = {'type': 'string', 'nullable': True}
RETIRE_RULE = {'type': 'object', 'properties': {'step_up': _PROOF, 'idempotency_key': KEY},
               'required': ['idempotency_key']}
#: P20 D10: a paired client's re-arm carries its PIN as the step-up proof
REARM = {'type': 'object', 'properties': {'step_up': {'type': 'string', 'nullable': True},
                                          'idempotency_key': KEY},
         'required': ['idempotency_key']}
EMPTY = {'type': 'object', 'properties': {}, 'required': []}
#: P16 (p16-design-gate D2): a launch code's grant, bounded by the minter's scopes
LAUNCH_CODE = {'type': 'object', 'properties': {
    'scopes': {'type': 'array', 'nullable': True,
               'items': {'type': 'string', 'enum': ['observe', 'control', 'approve', 'admin']}},
    # P20 D1: the redeemed client takes this slot alone (only the desktop shell)
    'supersede': {'type': 'string', 'nullable': True, 'enum': list(entities.SUPERSEDE_SLOTS)}},
    'required': []}
CREATE_PROJECT = {'type': 'object', 'properties': {
    'name': {'type': 'string', 'maxLength': TITLE_MAX},
    'root_paths': {'type': 'array', 'maxItems': MAX_ROOTS,
                   'items': {'type': 'string'}},
    'idempotency_key': KEY}, 'required': ['name', 'root_paths', 'idempotency_key']}
FOLDER = {'type': 'object', 'properties': {
    'path': {'type': 'string', 'maxLength': 4096}, 'expected_version': {'type': 'integer'},
    'idempotency_key': KEY}, 'required': ['path', 'expected_version', 'idempotency_key']}
ADD_FOLDER = dict(FOLDER, properties=dict(FOLDER['properties'], step_up=_PROOF))
DECLARE_CONSTRAINT = {'type': 'object', 'properties': {
    'statement': {'type': 'string', 'maxLength': TEXT_MAX},
    'kind': {'type': 'string', 'nullable': True, 'enum': sorted(entities.CONSTRAINT_SPECS)},
    'spec': {'type': 'object', 'nullable': True}, 'idempotency_key': KEY},
    'required': ['statement', 'idempotency_key']}
ACK = {'type': 'object', 'properties': {'up_to_seq': {'type': 'integer'}},
       'required': ['up_to_seq']}
CONTEXT_PREVIEW = {'type': 'object', 'properties': {
    'subject': {'type': 'object', 'properties': {
        'kind': {'type': 'string', 'enum': list(entities.CONTEXT_SUBJECTS)},
        'id': ID}, 'required': ['kind', 'id']},
    'query': {'type': 'string', 'nullable': True},
    'levels': {'type': 'array', 'nullable': True,
               'items': {'type': 'string', 'enum': list(LEVELS)}},
    'limit_tokens': {'type': 'integer', 'nullable': True}},
    'required': ['subject']}
KNOWLEDGE_MOVE = {'type': 'object', 'properties': {
    'reason': {'type': 'string', 'nullable': True, 'maxLength': TEXT_MAX},
    'expected_version': {'type': 'integer', 'nullable': True}, 'idempotency_key': KEY},
    'required': ['idempotency_key']}
SUPERSEDE = {'type': 'object', 'properties': {
    'title': {'type': 'string', 'maxLength': TITLE_MAX},
    'text': {'type': 'string', 'nullable': True, 'maxLength': TEXT_MAX},
    'idempotency_key': KEY}, 'required': ['title', 'idempotency_key']}
FORGET = {'type': 'object', 'properties': {
    'selector': {'type': 'object'},
    'mode': {'type': 'string', 'nullable': True, 'enum': ['retract', 'purge']},
    'dry_run': {'type': 'boolean', 'nullable': True}, 'idempotency_key': KEY},
    'required': ['selector', 'idempotency_key']}
WORKTREE_REVIEW = {'type': 'object', 'properties': {
    'tree': ID, 'of': {'type': 'string', 'enum': ['working', 'staged', 'branch']},
    'idempotency_key': KEY}, 'required': ['tree', 'of', 'idempotency_key']}
#: `head` is the source's commit as the list showed it (short or whole), the rest the target's
WORKTREE_MERGE = {'type': 'object', 'properties': {
    'tree': ID, 'head': {'type': 'string', 'maxLength': 64},
    'into': {'type': 'string', 'maxLength': 512}, 'into_head': {'type': 'string', 'maxLength': 64},
    'idempotency_key': KEY}, 'required': ['tree', 'head', 'into', 'into_head', 'idempotency_key']}
CONSOLIDATE = {'type': 'object', 'properties': {
    'project_id': ID,
    'max_items': {'type': 'integer', 'nullable': True, 'maximum': CONSOLIDATE_MAX},
    'idempotency_key': KEY},
    'required': ['project_id', 'idempotency_key']}
FEEDBACK = {'type': 'object', 'properties': {
    'subject': {'type': 'object', 'properties': {'kind': {'type': 'string'},
                                                 'id': ID},
                'required': ['kind', 'id']},
    'signal': {'type': 'string', 'enum': ['positive', 'negative', 'correction']},
    'text': {'type': 'string', 'nullable': True, 'maxLength': TEXT_MAX},
    'promote': {'type': 'object', 'nullable': True, 'properties': {
        'type': {'type': 'string', 'enum': ['PREFERENCE', 'LESSON']},
        'title': {'type': 'string', 'maxLength': TITLE_MAX},
        'text': {'type': 'string', 'nullable': True, 'maxLength': TEXT_MAX},
        'supersedes_id': ID_NULL}, 'required': ['type', 'title']},
    'idempotency_key': KEY}, 'required': ['subject', 'signal', 'idempotency_key']}
IMPORT_MEETING = {'type': 'object', 'properties': {
    'path': {'type': 'string'}, 'project_id': ID_NULL,
    'held_at': {'type': 'string', 'nullable': True},
    'allow_undated': {'type': 'boolean', 'nullable': True}, 'idempotency_key': KEY},
    'required': ['path', 'idempotency_key']}
POST_MESSAGE = {'type': 'object', 'properties': {
    'text': {'type': 'string', 'maxLength': TEXT_MAX},
    'in_reply_to': ID_NULL,
    # T-153 / P28 S1: the command the composer sent, as a hint; Core re-parses the text
    'command': {'type': 'object', 'nullable': True, 'properties': {
        'name': {'type': 'string'}, 'command_id': ID},
        'required': ['name']},
    # P19 S3 (p19-design-gate B5): the approval card the user is looking at; a
    # message carrying it needs the `approve` scope and the approval's step-up
    'decision': {'type': 'object', 'nullable': True, 'properties': {
        'approval_id': ID, 'action_hash': {'type': 'string'},
        'expected_version': {'type': 'integer', 'nullable': True}},
        'required': ['approval_id', 'action_hash']},
    # P19 B10: the `stop`, `pause`, `resume` or `cancel` card the user confirms (C-33): stop
    # pauses then cancels; a `cancel` confirmation also needs `step_up` (fyq1601, Q139)
    'confirm': {'type': 'object', 'nullable': True, 'properties': {
        'message_id': ID}, 'required': ['message_id']},
    'step_up': {'type': 'string', 'nullable': True},
    'idempotency_key': KEY}, 'required': ['text', 'idempotency_key']}
CLARIFY = {'type': 'object', 'properties': {
    'choice': {'type': 'string', 'nullable': True, 'enum': ['proceed', 'drop']},
    'text': {'type': 'string', 'nullable': True, 'maxLength': TEXT_MAX},
    'idempotency_key': KEY},
    'required': ['idempotency_key']}
PROVIDER_TERMS = {'type': 'object', 'properties': {
    'headless': {'type': 'string', 'enum': list(entities.TERMS)},
    'rotation': {'type': 'string', 'nullable': True, 'enum': list(entities.TERMS)},
    'note': {'type': 'string', 'nullable': True, 'maxLength': TEXT_MAX},
    'expected_version': {'type': 'integer', 'nullable': True}, 'idempotency_key': KEY},
    'required': ['headless', 'idempotency_key']}
_OBJ = {'type': 'object', 'nullable': True}
CREATE_RULE = {'type': 'object', 'properties': {
    'step_up': _PROOF,
    'scope_level': {'type': 'string', 'enum': list(entities.SCOPE_LEVELS[1:])},
    'scope_ref': {'type': 'string', 'nullable': True},
    'action_class': {'type': 'string', 'enum': list(entities.RULE_CLASSES)},
    'decision': {'type': 'string', 'enum': list(entities.DECISIONS)},
    'locked': {'type': 'boolean', 'nullable': True}, 'match': _OBJ, 'boundary': _OBJ,
    'outside': {'type': 'string', 'nullable': True, 'enum': ['ASK', 'DENY']},
    'expires_at': {'type': 'string', 'nullable': True},
    'note': {'type': 'string', 'nullable': True, 'maxLength': TEXT_MAX},
    'supersedes_rule_id': ID_NULL, 'idempotency_key': KEY},
    'required': ['scope_level', 'action_class', 'decision', 'idempotency_key']}
RETIRE_UNUSED = {'type': 'object', 'properties': {
    'rule_ids': {'type': 'array', 'maxItems': 1000, 'items': ID}, 'idempotency_key': KEY},
    'required': ['rule_ids', 'idempotency_key']}
SET_PROFILE = {'type': 'object', 'properties': {
    'step_up': _PROOF,
    'scope': {'type': 'string', 'enum': ['user', 'mission']},
    'mission_id': ID_NULL,
    'profile': {'type': 'string', 'nullable': True,
                'enum': list(entities.AUTONOMY_PROFILES)}, 'idempotency_key': KEY},
    'required': ['scope', 'profile', 'idempotency_key']}
SIMULATE = {'type': 'object', 'properties': {
    'action': {'type': 'object'}, 'mission_id': ID_NULL,
    'task_id': ID_NULL,
    'stage': {'type': 'string', 'nullable': True, 'enum': list(entities.POLICY_STAGES)},
    'extra_rules': {'type': 'array', 'nullable': True, 'maxItems': REQUEST_LIST_MAX,
                    'items': {'type': 'object'}}},
    'required': ['action']}
DECIDE = {'type': 'object', 'properties': {
    'decision': {'type': 'string', 'enum': ['approve', 'reject', 'request_changes']},
    'action_hash': {'type': 'string'},
    'note': {'type': 'string', 'nullable': True, 'maxLength': TEXT_MAX},
    'step_up': {'type': 'string', 'nullable': True},
    'expected_version': {'type': 'integer', 'nullable': True}, 'idempotency_key': KEY},
    'required': ['decision', 'action_hash', 'idempotency_key']}
_IDS = {'type': 'array', 'nullable': True, 'maxItems': IDS_MAX, 'items': ID}
#: P19 S2 (p19-design-gate B4): the whole task list; the plan's version as read
EDIT_PLAN = {'type': 'object', 'properties': {
    'tasks': {'type': 'array', 'maxItems': MAX_TASKS,
              'items': {'ref': 'PlanTaskSpec'}},
    'expected_version': {'type': 'integer', 'nullable': True}, 'idempotency_key': KEY},
    'required': ['tasks', 'idempotency_key']}
# P14 (p14-design-gate §17)
CREATE_AUTOMATION = {'type': 'object', 'properties': {
    'step_up': _PROOF,
    'name': {'type': 'string', 'maxLength': TITLE_MAX}, 'trigger': {'type': 'object'},
    'template': {'type': 'object'},
    'project_id': ID_NULL,
    'max_depth': {'type': 'integer', 'nullable': True},
    'rate_limit': {'type': 'integer', 'nullable': True, 'maximum': RATE_LIMIT_MAX},
    'idempotency_key': KEY},
    'required': ['name', 'trigger', 'template', 'idempotency_key']}
AUTOMATION_STATE = {'type': 'object', 'properties': {
    'step_up': _PROOF,
    'action': {'type': 'string', 'enum': ['enable', 'disable', 'archive']},
    'expected_version': {'type': 'integer', 'nullable': True}, 'idempotency_key': KEY},
    'required': ['action', 'idempotency_key']}
# P13 (p13-design-gate §21)
DECIDE_VERIFICATION = {'type': 'object', 'properties': {
    'decision': {'type': 'string', 'enum': ['accept', 'reject']},
    'note': {'type': 'string', 'nullable': True, 'maxLength': TEXT_MAX},
    'idempotency_key': KEY},
    'required': ['decision', 'idempotency_key']}
_TEXTS = {'type': 'array', 'nullable': True, 'maxItems': REQUEST_LIST_MAX,
          'items': {'type': 'string', 'maxLength': TITLE_MAX}}
USER_REVIEW = {'type': 'object', 'properties': {
    'verdict': {'type': 'string', 'enum': ['accept', 'changes_requested', 'reject']},
    'note': {'type': 'string', 'nullable': True, 'maxLength': TEXT_MAX},
    'requirements_met': _TEXTS,
    'requirements_missing': _TEXTS, 'idempotency_key': KEY},
    'required': ['verdict', 'idempotency_key']}
ABANDON_INTEGRATION = {'type': 'object', 'properties': {
    'reason': {'type': 'string', 'nullable': True, 'maxLength': TEXT_MAX},
    'idempotency_key': KEY},
    'required': ['idempotency_key']}
#: owner Q444: one task's cancel, with the step-up PIN of a paired client (Q139)
CANCEL_TASK = {'type': 'object', 'properties': {
    'reason': {'type': 'string', 'nullable': True, 'maxLength': TEXT_MAX},
    'expected_version': {'type': 'integer', 'nullable': True},
    'step_up': {'type': 'string', 'nullable': True},
    'idempotency_key': KEY},
    'required': ['idempotency_key']}
#: fyq1594 (Q321 waiver): a coordinator's waiver of an incomplete hand-back, with its reason
HANDBACK_WAIVER = {'type': 'object', 'properties': {
    'reason': {'type': 'string', 'maxLength': TEXT_MAX},
    'idempotency_key': KEY},
    'required': ['reason', 'idempotency_key']}
REGISTER_ACCOUNT = {'type': 'object', 'properties': {
    'harness_id': ID, 'label': {'type': 'string', 'maxLength': TITLE_MAX},
    'auth_kind': {'type': 'string', 'enum': list(entities.AUTH_KINDS)},
    'home_ref': dict(ABS_PATH, nullable=True), 'idempotency_key': KEY},
    'required': ['harness_id', 'label', 'auth_kind', 'idempotency_key']}
ACCOUNT_STATE = {'type': 'object', 'properties': {
    'enabled': {'type': 'boolean'},
    'expected_version': {'type': 'integer', 'nullable': True}, 'idempotency_key': KEY},
    'required': ['enabled', 'idempotency_key']}
_INT = {'type': 'integer', 'nullable': True}
RESOURCE_POLICY = {'type': 'object', 'properties': {
    'step_up': _PROOF,
    'priority': _INT, 'allocation_pct': _INT, 'reserve_pct': _INT, 'brain_reserve_pct': _INT,
    'fallback': {'type': 'string', 'nullable': True, 'enum': ['allow', 'ask', 'deny']},
    'budgets': {'type': 'object', 'nullable': True}, 'project_allow': _IDS,
    'project_deny': _IDS,
    'consumption': {'type': 'string', 'nullable': True, 'enum': list(entities.CONSUMPTION)},
    'expected_version': _INT, 'idempotency_key': KEY},
    'required': ['idempotency_key']}
#: P20 D6: `owner_id` is an account or a project id; `opted_in` false opts out
SAVE_CLAUDE_MD = {'type': 'object', 'properties': {
    'base_hash': ID, 'text': {'type': 'string', 'maxLength': 256 * 1024},
    'idempotency_key': KEY}, 'required': ['base_hash', 'text', 'idempotency_key']}
RESTORE_CLAUDE_MD = {'type': 'object', 'properties': {
    'base_hash': ID, 'version': ID, 'idempotency_key': KEY},
    'required': ['base_hash', 'version', 'idempotency_key']}
SET_OPT_IN = {'type': 'object', 'properties': {
    'owner_id': ID,
    'kind': {'type': 'string', 'enum': list(entities.OPT_IN_KINDS)},
    'name': {'type': 'string', 'maxLength': TITLE_MAX}, 'opted_in': {'type': 'boolean'},
    'expected_version': _INT, 'digest': {'type': 'string'}, 'shown_digest': {'type': 'string'},
    'opt_in_id': ID, 'idempotency_key': KEY},
    'required': ['owner_id', 'kind', 'name', 'opted_in', 'idempotency_key']}
MISSION_RESOURCES = {'type': 'object', 'properties': {
    'step_up': _PROOF,
    'preferred_accounts': _IDS, 'preferred_harnesses': _IDS, 'forbidden_accounts': _IDS,
    'forbidden_harnesses': _IDS,
    'max_cost_band': {'type': 'string', 'nullable': True, 'enum': list(entities.COST_BANDS)},
    'max_parallel': {'type': 'integer', 'nullable': True, 'minimum': 1,
                     'maximum': entities.PARALLEL_MAX},
    'session_policy': {'type': 'string', 'nullable': True,
                       'enum': list(entities.SESSION_POLICIES)},
    'from_session': ID_NULL,
    'expected_version': _INT, 'idempotency_key': KEY},
    'required': ['idempotency_key']}
_S ={'type': 'string', 'nullable': True}
CREATE_SESSION = {'type': 'object', 'properties': {
    'harness_id': ID, 'cwd': {'type': 'string'},
    'launch': {'type': 'boolean', 'nullable': True},
    'provider_session_ref': _S, 'account_id': ID_NULL, 'project_id': ID_NULL,
    'mission_id': ID_NULL,
    'model': _S, 'effort': _S, 'permission_mode': _S, 'idempotency_key': KEY},
    # cwd may be left out only with a provider_session_ref: Core reads it from the account
    'required': ['harness_id', 'idempotency_key']}
RESUME_SESSION = {'type': 'object', 'properties': {
    'request_id': ID, 'model': _S, 'effort': _S, 'permission_mode': _S,
    'deliver_brief': {'type': 'boolean', 'nullable': True}, 'idempotency_key': KEY},
    'required': ['request_id', 'idempotency_key']}
HANDOFF_SESSION = {'type': 'object', 'properties': {
    'request_id': ID, 'harness_id': ID, 'account_id': ID_NULL,
    'model': _S, 'effort': _S, 'permission_mode': _S, 'reason': _S, 'idempotency_key': KEY},
    'required': ['request_id', 'harness_id', 'idempotency_key']}
LINK_SESSION = {'type': 'object', 'properties': {
    'mission_id': ID_NULL, 'idempotency_key': KEY}, 'required': ['idempotency_key']}
RENAME_SESSION = {'type': 'object', 'properties': {
    'title': {'type': 'string', 'maxLength': 200, 'nullable': True}, 'idempotency_key': KEY},
    'required': ['title', 'idempotency_key']}
ARCHIVE_SESSION = {'type': 'object', 'properties': {
    'archived': {'type': 'boolean'}, 'idempotency_key': KEY},
    'required': ['archived', 'idempotency_key']}
HIDE_PROJECT = {'type': 'object', 'properties': {
    'hidden': {'type': 'boolean'}, 'idempotency_key': KEY},
    'required': ['hidden', 'idempotency_key']}
PROJECT_DEFAULTS = {'type': 'object', 'properties': {
    'step_up': _PROOF,
    'resource_preferences': {'type': 'object', 'nullable': True, 'properties': {
        k: MISSION_RESOURCES['properties'][k] if k != 'session_policy'
        # 'from_session' names one session of one mission
        else {'type': 'string', 'nullable': True, 'enum': ['auto', 'new']}
        for k in entities.PROJECT_PREFERENCE_KEYS}},
    'session_defaults': {'type': 'object', 'nullable': True, 'properties': {
        'harness_id': ID_NULL, 'account_id': ID_NULL, 'model': _S, 'effort': _S,
        'permission_mode': _S}},
    'expected_version': _INT, 'idempotency_key': KEY},
    'required': ['expected_version', 'idempotency_key']}
PROJECT_PRIVATE = {'type': 'object', 'properties': {
    'step_up': _PROOF, 'private': {'type': 'boolean'}, 'expected_version': _INT,
    'idempotency_key': KEY}, 'required': ['private', 'expected_version', 'idempotency_key']}
DELETE_SESSION = {'type': 'object', 'properties': {
    'expected_version': {'type': 'integer'}, 'only_entry': {'type': 'boolean'},
    'idempotency_key': KEY},
    'required': ['expected_version', 'idempotency_key']}
IMPORT_RECORDS = {'type': 'object', 'properties': {
    'snapshot': {'type': 'string', 'maxLength': 64}, 'idempotency_key': KEY},
    'required': ['snapshot', 'idempotency_key']}
APPLY_DISK_CLEANUP = {'type': 'object', 'properties': {
    'preview_id': _S,
    'groups': {'type': 'array', 'maxItems': 2,
               'items': {'type': 'string', 'enum': ['caches', 'conversations']}},
    'idempotency_key': KEY}, 'required': ['preview_id', 'groups', 'idempotency_key']}
CLOSE_SESSION = {'type': 'object', 'properties': {
    'reason': _S, 'idempotency_key': KEY}, 'required': ['idempotency_key']}
#: P15: pairing (p15-design-gate §6). Unknown fields are refused, so neither
#: body can carry a model, harness, account or anything else (§15, P32).
PAIR_START = {'type': 'object', 'properties': {
    'name': {'type': 'string', 'nullable': True},
    'host_label': {'type': 'string', 'nullable': True},
    'scopes': {'type': 'array', 'nullable': True,
               'items': {'type': 'string', 'enum': ['observe', 'control', 'approve', 'admin']}}},
    'required': []}
PAIR_REDEEM = {'type': 'object', 'properties': {
    'code': {'type': 'string'},
    'platform': {'type': 'string', 'enum': ['web', 'desktop', 'ios', 'android']},
    'name': {'type': 'string', 'nullable': True}, 'pin': {'type': 'string', 'nullable': True}},
    'required': ['code', 'platform']}
PAIR_WITHDRAW = {'type': 'object', 'properties': {'code': {'type': 'string'}},
                 'required': ['code']}
#: pause/resume (P15 D15): P7's commands already took `expected_version`
KEYED_VERSIONED = {'type': 'object', 'properties': {
    'idempotency_key': KEY, 'expected_version': {'type': 'integer', 'nullable': True}},
    'required': ['idempotency_key']}
REPRIORITIZE = {'type': 'object', 'properties': {
    'idempotency_key': KEY,
    'priority': {'type': 'integer', 'minimum': -entities.PRIORITY_LIMIT,
                 'maximum': entities.PRIORITY_LIMIT},
    'expected_version': {'type': 'integer', 'nullable': True}},
    'required': ['idempotency_key', 'priority']}
#: `name` (P19 B8): the desktop shell names its own credential's row
REDEEM = {'type': 'object', 'properties': {
    'code': {'type': 'string'}, 'platform': {'type': 'string', 'enum': ['web', 'desktop']},
    'name': {'type': 'string', 'nullable': True}},
    'required': ['code', 'platform']}


def validate(value, schema, field=None):
    """Raise Invalid(field, why) when *value* does not have *schema*'s shape;
    a `ref` names one of this module's TYPES."""
    return shapes.validate(value, schema, field, types=TYPES)
