"""The API cannot mutate the domain, the route table is pinned, and there is
one engine (p3.5b design gate §10 L1–L3, §11 invariants 1–4, 7)."""

import ast
import os
import re

from archeus.api import auth, routes

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))


def _py(*parts):
    base = os.path.join(ROOT, *parts)
    for d, subdirs, files in os.walk(base):
        subdirs[:] = [s for s in subdirs if s not in ('__pycache__', 'static', 'node_modules')]
        for f in files:
            if f.endswith('.py'):
                path = os.path.join(d, f)
                yield os.path.relpath(path, ROOT).replace(os.sep, '/'), \
                    ast.parse(open(path, encoding='utf-8').read())


def _imports(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ''
            for a in node.names:
                yield '%s.%s' % (mod, a.name) if mod else a.name


FORBIDDEN = re.compile(r'(^|\.)(lifecycle|engine|rows|writer|runtime|connection|migrate|'
                       r'sqlite3|Tx|Database)($|\.)')


def test_the_api_and_the_cli_import_no_mutation_path():
    """L1: no lifecycle, no engine, no rows, no writer module, no database —
    what they may change, they change through an application command."""
    bad = []
    for top in (('archeus', 'api'), ('archeus', 'cli')):
        for path, tree in _py(*top):
            bad += ['%s: %s' % (path, n) for n in _imports(tree) if FORBIDDEN.search(n)
                    and not (top[1] == 'cli' and n in ('core.runtime', '..core.runtime'))]
    # the one allowed crossing: `archeus core` IS the Core, and starts the runtime
    assert all('runtime' in b and b.startswith('archeus/cli/') for b in bad), bad


def test_the_only_mutation_is_one_writer_submit_of_an_application_command():
    calls, sql = [], []
    for path, tree in _py('archeus', 'api'):
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in ('submit', 'execute') and 'writer' in ast.unparse(
                        node.func.value):
                    calls.append(path)
                receiver = ast.unparse(node.func.value)
                if node.func.attr in ('fire', '_fire', 'transition') or (
                        node.func.attr in ('insert', 'append') and receiver == 'tx'):
                    sql.append('%s: %s.%s(' % (path, receiver, node.func.attr))
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and re.search(
                    r'\b(INSERT|UPDATE|DELETE|REPLACE)\b', node.value):
                sql.append('%s: SQL %r' % (path, node.value[:40]))
    assert calls == ['archeus/api/server.py'], calls        # Handler.run, and nothing else
    assert not sql, sql
    handlers = [n for _p, t in _py('archeus', 'api') for n in ast.walk(t)
                if isinstance(n, ast.Call) and ast.unparse(n.func) == 'req.run']
    targets = sorted({ast.unparse(n.args[0]) for n in handlers})
    # `command` is import_records', pinned by the test of that name below
    assert targets == ['automations.create', 'automations.set_state', 'command',
                       'commands.create_mission', 'commands.record_connection',
                       'commands.record_step_up_lockout', 'commands.register_device',
                       'commands.revoke_device', 'conversation.post_message',
                       'executions.handoff_execution',
                       'instructions.restore', 'instructions.save',
                       'knowledge.confirm', 'knowledge.forget',
                       'knowledge.import_meeting', 'knowledge.record_feedback',
                       'knowledge.reject', 'knowledge.request_consolidation', 'knowledge.retract',
                       'knowledge.supersede',
                       'loadable.switch', 'loadable.switch_off',
                       'optins.set_opt_in', 'own_calls.decide_provider_terms',
                       'req.api.authorization.create_rule', 'req.api.authorization.decide',
                       'req.api.authorization.decide_by_message',
                       'req.api.authorization.request_start',
                       'req.api.authorization.retire_rule',
                       'req.api.authorization.retire_unused_rules',
                       'req.api.authorization.set_profile',
                       'req.api.conversations.choose',
                       'req.api.conversations.confirm_by_message',
                       'req.api.decisions.decide', 'req.api.decisions.review',
                       'req.api.executions.estop',
                       'req.api.executions.rearm', 'req.api.executions.stop_execution',
                       'req.api.executions.stop_mission', 'req.api.executions.waive_handback',
                       'req.api.missions.pause',
                       'req.api.missions.pause_all', 'req.api.missions.reprioritise',
                       'req.api.missions.resume', 'req.api.missions.resume_all',
                       'req.api.work.cancel_task', 'req.api.work.edit_plan', 'resources.register_account', 'resources.set_account_enabled',
                       'resources.set_mission_resources', 'resources.set_resource_policy',
                       'reviews.request_review',
                       'sessions.archive', 'sessions.close', 'sessions.link', 'sessions.rename',
                       'verification.abandon_integration',
                       'worktree_merge.record',
                       'world.ack_digest', 'world.add_folder',
                       'world.create_project', 'world.declare_constraint',
                       'world.remove_folder', 'world.set_first_folder',
                       'world.set_hidden', 'world.set_private',
                       'world.set_project_defaults'], targets


def test_the_api_never_decides_policy_or_branches_on_an_actors_kind():
    """§11 invariant 4: that is P9's, inside the application layer."""
    bad = []
    for path, tree in _py('archeus', 'api'):
        for n in ast.walk(tree):
            if isinstance(n, ast.Attribute) and n.attr in ('policy', 'evaluate', 'snapshot'):
                bad.append('%s: .%s' % (path, n.attr))
            if isinstance(n, (ast.Name, ast.Attribute)):
                name = n.id if isinstance(n, ast.Name) else n.attr
                if 'Policy' in name and name != 'PolicyDenied':
                    bad.append('%s: %s' % (path, name))
            if isinstance(n, ast.Compare) and any(
                    isinstance(x, ast.Attribute) and x.attr == 'kind'
                    for x in [n.left] + n.comparators):
                bad.append('%s: compares a .kind' % path)
    assert not bad, bad


#: §5.1, the whole table: (method, path, scope, idempotency).
EXPECTED = {
    ('GET', '/', None, None), ('GET', '/assets/*', None, None),
    ('GET', '/v1/health', 'observe', None), ('GET', '/v1/version', 'observe', None),
    ('GET', '/v1/missions', 'observe', None), ('GET', '/v1/missions/{id}', 'observe', None),
    ('POST', '/v1/missions', 'control', 'required'),
    ('POST', '/v1/missions/{id}/pause', 'control', 'required'),
    ('POST', '/v1/missions/{id}/resume', 'control', 'required'),
    ('GET', '/v1/events', 'observe', None), ('GET', '/v1/events/stream', 'observe', None),
    ('POST', '/v1/devices/launch/code', 'admin', 'exempt'),
    ('POST', '/v1/devices/launch/redeem', None, 'exempt'),
    ('POST', '/v1/devices/{id}/revoke', 'admin', 'required'),
}

#: P4's rows (p4-design-gate §10). `create_project` is admin (D7: it gives Core
#: filesystem reach); the digest ack is monotone, so it needs no key.
P4 = {
    ('GET', '/v1/status', 'observe', None),
    ('GET', '/v1/projects', 'observe', None), ('GET', '/v1/projects/{id}', 'observe', None),
    ('POST', '/v1/projects', 'admin', 'required'),
    ('POST', '/v1/projects/{id}/constraints', 'control', 'required'),
    ('GET', '/v1/repositories/{id}/inspections', 'observe', None),
    ('GET', '/v1/digest', 'observe', None), ('POST', '/v1/digest/ack', 'control', None),
}

#: P5's rows (p5-design-gate §6): a read and a preview that writes nothing, so
#: both are observe and neither takes an idempotency key.
P5 = {
    ('GET', '/v1/context/{id}', 'observe', None),
    ('POST', '/v1/context/preview', 'observe', None),
}

#: P6's rows (p6-design-gate §9): the knowledge lifecycle is control; meeting
#: import reads a file on the machine and the provider-terms answer is the
#: user's own, so both are admin (P4 D7's reasoning).
P6 = {
    ('GET', '/v1/knowledge', 'observe', None), ('GET', '/v1/knowledge/{id}', 'observe', None),
    ('POST', '/v1/knowledge/{id}/confirm', 'control', 'required'),
    ('POST', '/v1/knowledge/{id}/reject', 'control', 'required'),
    ('POST', '/v1/knowledge/{id}/retract', 'control', 'required'),
    ('POST', '/v1/knowledge/{id}/supersede', 'control', 'required'),
    ('POST', '/v1/knowledge/forget', 'control', 'required'),
    # T-1093: the user's ask for one consolidation pass (CANDIDATEs only)
    ('POST', '/v1/knowledge/consolidate', 'control', 'required'),
    ('POST', '/v1/feedback', 'control', 'required'),
    ('POST', '/v1/meetings/import', 'admin', 'required'),
    ('GET', '/v1/route-decisions', 'observe', None),
    ('GET', '/v1/route-decisions/{id}', 'observe', None),
    ('GET', '/v1/provider-terms', 'observe', None),
    ('POST', '/v1/provider-terms/{id}', 'admin', 'required'),
}


#: P7's rows (p7-design-gate §9): a posted message is a control command whose
#: reply arrives as `message.created`; the challenge choice (or a clarification's
#: answer) is control too; intents and ideas are reads.
P7 = {
    ('GET', '/v1/conversations/{id}/messages', 'observe', None),
    ('POST', '/v1/conversations/{id}/messages', 'control', 'required'),
    ('GET', '/v1/intents/{id}', 'observe', None),
    ('POST', '/v1/intents/{id}/clarify', 'control', 'required'),
    ('GET', '/v1/ideas', 'observe', None),
}
#: P8 reads only: planning is the worker's, and no route edits or runs a plan
P8 = {
    ('GET', '/v1/missions/{id}/plan', 'observe', None),
    ('GET', '/v1/plans/{id}', 'observe', None),
    # P19 S2 (p19-design-gate B4): a person's edit of the plan awaiting approval
    ('POST', '/v1/plans/{id}/edit', 'approve', 'required'),
}


#: P9 (p9-design-gate §18): policy inspection and administration, approvals
P9 = {
    ('GET', '/v1/policies', 'observe', None),
    ('POST', '/v1/policies/rules', 'admin', 'required'),
    ('POST', '/v1/policies/rules/{id}/retire', 'admin', 'required'),
    ('POST', '/v1/policies/rules/retire-unused', 'admin', 'required'),
    ('POST', '/v1/policies/profile', 'admin', 'required'),
    ('POST', '/v1/policies/simulate', 'observe', None),
    ('GET', '/v1/policy-decisions', 'observe', None),
    ('GET', '/v1/policy-decisions/{id}', 'observe', None),
    ('GET', '/v1/approvals', 'observe', None),
    ('GET', '/v1/approvals/{id}', 'observe', None),
    ('POST', '/v1/approvals/{id}/decide', 'approve', 'required'),
}
#: P10 (p10-design-gate §10): harnesses and accounts read, every resource
#: change admin-only; no route runs, previews or overrides a routing decision
P10 = {
    ('GET', '/v1/harnesses', 'observe', None),
    ('GET', '/v1/accounts', 'observe', None),
    ('POST', '/v1/accounts', 'admin', 'required'),
    ('POST', '/v1/accounts/{id}/state', 'admin', 'required'),
    ('POST', '/v1/resource-policies/{id}', 'admin', 'required'),
    ('POST', '/v1/missions/{id}/resources', 'admin', 'required'),
}


#: P11 (p11-design-gate §21): executions read, stopped, and the e-stop; no hook
#: route (the hook's channel is the mailbox, D12), no execution stream (P16)
P11 = {
    ('GET', '/v1/executions/{id}', 'observe', None),
    ('GET', '/v1/tasks/{id}/executions', 'observe', None),
    ('POST', '/v1/executions/{id}/stop', 'control', 'required'),
    ('POST', '/v1/missions/{id}/stop', 'control', 'required'),
    ('POST', '/v1/estop', 'control', 'required'),
    ('POST', '/v1/rearm', 'control', 'required'),
}
#: P12 (p12-design-gate §19): sessions, checkpoints, an execution's hand-off
P12 = {
    ('GET', '/v1/sessions', 'observe', None),
    ('GET', '/v1/sessions/{id}', 'observe', None),
    ('GET', '/v1/sessions/{id}/brief', 'observe', None),
    ('POST', '/v1/sessions', 'control', 'required'),
    ('POST', '/v1/sessions/{id}/resume', 'control', 'required'),
    ('POST', '/v1/sessions/{id}/handoff', 'control', 'required'),
    ('POST', '/v1/sessions/{id}/link', 'control', 'required'),
    ('POST', '/v1/sessions/{id}/close', 'control', 'required'),
    ('GET', '/v1/executions/{id}/checkpoints', 'observe', None),
    ('POST', '/v1/executions/{id}/handoff', 'control', 'required'),
}
#: P22: a session's own curation, and its stored transcript
P22 = {
    ('POST', '/v1/sessions/{id}/rename', 'control', 'required'),
    ('POST', '/v1/sessions/{id}/archive', 'control', 'required'),
    ('POST', '/v1/sessions/{id}/delete', 'admin', 'required'),
    ('GET', '/v1/accounts/{id}/conversations', 'control', None),
    ('GET', '/v1/sessions/{id}/transcript', 'control', None),
    ('GET', '/v1/sessions/{id}/file-versions', 'control', None),
    ('GET', '/v1/sessions/{id}/file-versions/diff', 'control', None),
    ('GET', '/v1/updates', 'observe', None),     # P22-42
    ('POST', '/v1/updates/check', 'control', None),
    ('POST', '/v1/disk-cleanup/preview', 'control', None),     # P22-43
    ('POST', '/v1/disk-cleanup/apply', 'admin', 'required'),
}
#: P13 (p13-design-gate §21): reads, the two human decisions, one abandon; no
#: route takes checks, a revision or a verdict
P13 = {
    ('GET', '/v1/missions/{id}/verifications', 'observe', None),
    ('GET', '/v1/verifications/{id}', 'observe', None),
    ('POST', '/v1/verifications/{id}/decide', 'approve', 'required'),
    ('GET', '/v1/missions/{id}/reviews', 'observe', None),
    ('POST', '/v1/missions/{id}/review', 'approve', 'required'),
    ('POST', '/v1/tasks/{id}/integration/abandon', 'control', 'required'),
}
#: P14 (p14-design-gate §17): automations read, simulated and explained; writing
#: and enabling one is admin; nothing appends an event or runs one now
P14 = {
    ('GET', '/v1/automations', 'observe', None),
    ('GET', '/v1/automations/{id}', 'observe', None),
    ('GET', '/v1/automations/{id}/simulate', 'observe', None),
    ('GET', '/v1/automation-runs/{id}', 'observe', None),
    ('POST', '/v1/automations', 'admin', 'required'),
    ('POST', '/v1/automations/{id}/state', 'admin', 'required'),
}


#: P15 (p15-design-gate §18): pairing (start is local admin; redemption is
#: public and spends its code; neither response may be stored, so both are
#: exempt), the client list and the resync anchor — access, never ownership
P15 = {
    ('POST', '/v1/devices/pair/start', 'admin', 'exempt'),
    ('POST', '/v1/devices/pair/redeem', None, 'exempt'),
    ('POST', '/v1/devices/pair/withdraw', 'admin', 'exempt'),
    ('GET', '/v1/devices', 'observe', None),
    ('GET', '/v1/sync', 'observe', None),
}


#: P16 (p16-design-gate §3.2): presentation reads and the PWA's root files —
#: no decision, no state, no event; the launch code's grant is D2 (same row)
P16 = {
    ('GET', '/sw.js', None, None),
    ('GET', '/manifest.webmanifest', None, None),
    ('GET', '/v1/attention', 'observe', None),
    ('GET', '/v1/missions/{id}/timeline', 'observe', None),
    ('GET', '/v1/executions/{id}/stream', 'observe', None),
}

#: P18 (p18-design-gate A5, A6, A14): the two graph reads — GET, observe, nothing else
P18 = {
    ('GET', '/v1/world/graph', 'observe', None),
    ('GET', '/v1/repositories/{id}/graph', 'observe', None),
}

#: P19.5 Core slice (ADR-0030, ADR-0042 §1): Pause all, Resume all and a mission's
#: priority — `control` and idempotent, exactly as one mission's pause
P195 = {
    ('POST', '/v1/missions/pause-all', 'control', 'required'),
    ('POST', '/v1/missions/resume-all', 'control', 'required'),
    ('POST', '/v1/missions/{id}/reprioritize', 'control', 'required'),
}
#: P20 D6 (ADR-0049): the opt-ins read by anyone who observes, written only
#: by `admin` (the command also requires a user device); no route edits an
#: inventory, which only the spawn records
P20 = {
    ('GET', '/v1/opt-ins', 'observe', None),
    ('POST', '/v1/opt-ins', 'admin', 'required'),
}
#: T-150 (a): a waiting mission asks to start again, by request: `control`, idempotent
T150 = {
    ('POST', '/v1/missions/{id}/start', 'control', 'required'),
}
#: P28 S1 (T-153): the chat's command list, a read under `observe`
P28 = {
    ('GET', '/v1/chat/commands', 'observe', None),
}
#: fyq1594 (owner Q321): the coordinator's waiver of an incomplete hand-back, `approve`
#: because the accept it unlocks is `approve`
FYQ1594 = {
    ('POST', '/v1/executions/{id}/handback/waive', 'approve', 'required'),
}
#: owner Q444: a person cancels one task, `control` as a mission's cancel card
FYQ1740 = {
    ('POST', '/v1/tasks/{id}/cancel', 'control', 'required'),
}
#: P22 row 19: the model catalogue and each account's offers, a read
FYQ1769 = {
    ('GET', '/v1/models', 'observe', None),
}
#: P21 slice F (p21-design-gate D7): the command bar's search, a read under the
#: same `observe` as the three lists it cuts; slice C (D3, D14): a mission's trace,
#: a read like its timeline; slice D Health (D2, D12): metrics_daily's rows,
#: read like /v1/health
P21 = {
    ('GET', '/v1/search', 'observe', None),
    ('GET', '/v1/missions/{id}/trace', 'observe', None),
    ('GET', '/v1/missions/{id}/replay', 'observe', None),
    ('GET', '/v1/metrics', 'observe', None),
    ('GET', '/v1/usage', 'observe', None),
}

#: fyq1768 (p22 rows 29 and 26): an account's global CLAUDE.md, `admin` for read and write
FYQ1768 = {
    ('GET', '/v1/accounts/{id}/claude-md', 'admin', None),
    ('POST', '/v1/accounts/{id}/claude-md', 'admin', 'required'),
    ('POST', '/v1/accounts/{id}/claude-md/restore', 'admin', 'required'),
}

#: fyq1773 (p22 row 25): a project's CLAUDE.md, the same scope
FYQ1773 = {
    ('GET', '/v1/projects/{id}/claude-md', 'admin', None),
    ('POST', '/v1/projects/{id}/claude-md', 'admin', 'required'),
    ('POST', '/v1/projects/{id}/claude-md/restore', 'admin', 'required'),
}

#: rows 33-35 (Q469): what is installed for an account or a project; names and
#: counts read from its settings files, so `control`; the switch is POST /v1/opt-ins
FYQ1776 = {
    ('GET', '/v1/opt-ins/available', 'control', None),
}

#: row 37, list only (fyq1800): a command line can say a lot about this computer, so `admin`
FYQ1800 = {('GET', '/v1/opt-ins/hooks', 'admin', None)}


#: row 14 (fyq1804, Q500): a terminal window with a tool's own sign-in; nothing is stored
FYQ1804 = {('POST', '/v1/accounts/{id}/sign-in', 'admin', None)}


#: row 20 (fyq1811): a terminal window with a tool's own updater; nothing is stored
FYQ1811 = {('POST', '/v1/updates/{id}/run', 'admin', None)}


#: P22 row 32 (fyq1782): hiding a project, and folder names for adding one
FYQ1782 = {
    ('POST', '/v1/projects/{id}/hide', 'control', 'required'),
    ('GET', '/v1/folders', 'admin', None),
}
FYQ1788 = {('POST', '/v1/projects/{id}/defaults', 'admin', 'required')}   # ADR-0041 §4
FYQ1837 = {('POST', '/v1/projects/{id}/private', 'admin', 'required')}

FYQ1803 = {('POST', '/v1/projects/{id}/folders', 'admin', 'required')}    # P22 row 31
FYQ1810 = {('POST', '/v1/projects/{id}/folders/remove', 'admin', 'required'),
           ('POST', '/v1/projects/{id}/folders/first', 'admin', 'required')}


#: fyq1796 (p22 row 22): which CLAUDE.md files a session loads, scoped as the file itself
FYQ1796 = {('GET', '/v1/projects/{id}/claude-md/loaded', 'admin', None)}


FYQ1791 = {('GET', '/v1/repositories/{id}/worktrees', 'control', None),
           ('GET', '/v1/repositories/{id}/worktrees/diff', 'control', None)}

#: P22 row 48 (fyq1795): the user's ask for a review of a worktree's changes
FYQ1795 = {('POST', '/v1/repositories/{id}/worktrees/review', 'control', 'required')}

#: P22 row 47 (fyq1807): a worktree's merge into the main one, and what it would do
FYQ1807 = {('GET', '/v1/repositories/{id}/worktrees/merge', 'admin', None),
           ('POST', '/v1/repositories/{id}/worktrees/merge', 'admin', 'required')}


#: fyq1840 (P22-H step H3): record a snapshot's sources, and read the run
FYQ1840 = {('POST', '/v1/migrations', 'admin', 'required'),
           ('GET', '/v1/migrations/{id}', 'admin', None)}


def test_the_route_table_is_exactly_the_p35b_to_p18_tables():
    """L2, and P9's E4 / P10's / P11's / P12's / P13's / P14's / P15's boundary:
    no `retry` (P12 did not build it, p12-design-gate D17), no event append or
    `run-now` (P14), nothing from P16 (/v1/now, the execution stream), and no
    hook route — a later phase adds its rows with its own tests. P18's graph
    reads are the only paths that may name a graph."""
    got = {(r.method, r.path, r.scope, r.idempotent) for r in routes.ROUTES}
    tables = (EXPECTED | P4 | P5 | P6 | P7 | P8 | P9 | P10 | P11 | P12 | P13 | P14 | P15 | P16
              | P18 | P195 | P20 | P21 | P22 | T150 | P28 | FYQ1594 | FYQ1740 | FYQ1768 | FYQ1769 | FYQ1776 | FYQ1773 | FYQ1782
              | FYQ1788 | FYQ1791 | FYQ1795 | FYQ1796 | FYQ1800 | FYQ1803 | FYQ1804 | FYQ1807 | FYQ1810 | FYQ1811
              | FYQ1837 | FYQ1840)
    assert got == tables
    assert len(routes.ROUTES) == len(tables)
    # P15: the only pairing paths are start, redeem and withdraw (fyq1509); no route pairs a node
    assert {r.path for r in routes.ROUTES if 'pair' in r.path} == {
        '/v1/devices/pair/start', '/v1/devices/pair/redeem', '/v1/devices/pair/withdraw'}
    # P14: an automation's only write routes are admin; no route takes an event
    assert {r.scope for r in routes.ROUTES if 'automation' in r.path
            and r.method == 'POST'} == {'admin'}
    assert not [r.path for r in routes.ROUTES if r.method == 'POST'
                and ('event' in r.path or 'run-now' in r.path)]
    # P13: nothing records evidence or a verdict over HTTP
    for r in routes.ROUTES:
        if 'verification' in r.path and r.method == 'POST':
            assert r.path.endswith('/decide'), r.path
    # E7: no plan route takes a command (no execution control from P8), but P19
    # S2's edit of the plan awaiting approval (p19-design-gate B4)
    assert [r.path for r in routes.ROUTES if 'plan' in r.path and r.method != 'GET'] == [
        '/v1/plans/{id}/edit']
    for word in ('route/', '/now', 'dispatch', 'stream?', '/retry',
                 'accept', 'run-now'):
        assert not [r.path for r in routes.ROUTES if word in r.path], word
    # row 37: the one hook route is the read-only list; nothing edits or receives a hook
    assert [(r.method, r.path, r.scope) for r in routes.ROUTES if 'hook' in r.path] == [
        ('GET', '/v1/opt-ins/hooks', 'admin')]
    # Q444: the one cancel route is a task's; a mission's cancel stays a confirmed card
    assert [r.path for r in routes.ROUTES if 'cancel' in r.path] == ['/v1/tasks/{id}/cancel']
    # P18: the word `graph` is allowed on exactly its two reads, both GET and observe
    assert {(r.method, r.path, r.scope) for r in routes.ROUTES if 'graph' in r.path} == {
        (m, p, s) for m, p, s, _i in P18}
    # P12: the only hand-off paths are a session's and an execution's
    assert {r.path for r in routes.ROUTES if 'handoff' in r.path} == {
        '/v1/sessions/{id}/handoff', '/v1/executions/{id}/handoff'}
    # P11 + P12 + P16: P11's six, P12's two and P16's read-only output tail
    assert {r.path for r in routes.ROUTES if 'execution' in r.path or 'stop' in r.path
            or 'rearm' in r.path} == {p for _m, p, _s, _i in P11} | {
        '/v1/executions/{id}/checkpoints', '/v1/executions/{id}/handoff',
        '/v1/executions/{id}/stream', '/v1/executions/{id}/handback/waive'}
    # P10: every resource change is admin; reading them is observe
    assert {r.scope for r in routes.ROUTES if ('account' in r.path or 'resource' in r.path)
            and r.method == 'POST'} == {'admin'}
    # the only `route` paths read decisions: none routes, previews or overrides
    assert {r.path for r in routes.ROUTES if 'route' in r.path} == {
        '/v1/route-decisions', '/v1/route-decisions/{id}'}
    assert not [r.path for r in routes.ROUTES if r.path.endswith('/inspect')]


def test_every_scope_is_a_coarse_credential_scope_and_approve_is_only_deciding():
    assert {r.scope for r in routes.ROUTES} <= set(auth.SCOPES) | {None}
    # P9: the approve scope reaches only decisions — an approval's, and P13's two
    # human decisions (a verification waiting on you, your own review); P19 S2's
    # plan edit is a decision on the plan awaiting approval (p19-design-gate B4)
    assert [r.path for r in routes.ROUTES if r.scope == 'approve'] == [
        '/v1/plans/{id}/edit', '/v1/approvals/{id}/decide', '/v1/verifications/{id}/decide',
        '/v1/missions/{id}/review', '/v1/executions/{id}/handback/waive']
    assert auth.LAUNCH_SCOPES == ('observe',)
    public = {r.path for r in routes.ROUTES if r.scope is None}
    assert public == {'/', '/assets/*', '/sw.js', '/manifest.webmanifest',
                      '/v1/devices/launch/redeem', '/v1/devices/pair/redeem'}
    assert auth.PAIR_SCOPES == ('observe', 'control', 'approve')       # admin opt-in (§6.5)


def test_the_one_route_that_runs_a_command_it_is_given_runs_only_the_imports():
    """The import is several commands, shared with the dry run (P22-H H4), so the route
    runs what the application function names."""
    handed = [ast.unparse(n) for _p, t in _py('archeus', 'api') for n in ast.walk(t)
              if isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Lambda)
              and 'req.run(' in ast.unparse(n.args[0])]
    assert handed == ['legacy_history.record(lambda command, kwargs, keyed: req.run(command, '
                      'kwargs, keyed=keyed), run, batches)']

    def unnamed(tree):
        return [n for n in ast.walk(tree) if isinstance(n, ast.Call) and n.args
                and ast.unparse(n.func) == 'req.run' and not isinstance(n.args[0], ast.Attribute)]

    # one command that is not named where it runs, in the one function that may
    assert sum(len(unnamed(t)) for _p, t in _py('archeus', 'api')) == 1
    assert [f.name for _p, t in _py('archeus', 'api') for f in ast.walk(t)
            if isinstance(f, ast.FunctionDef) and unnamed(f)] == ['import_records']
    (record,) = [n for p, t in _py('archeus', 'core') if p.endswith('application/legacy.py')
                 for n in ast.walk(t) if isinstance(n, ast.FunctionDef) and n.name == 'record']
    assert sorted(ast.unparse(n.args[0]) for n in ast.walk(record) if isinstance(n, ast.Call)
                  and ast.unparse(n.func) == 'run_command') == [
        'finish_run', 'record_sources', 'start_run']


def test_every_command_route_declares_its_request_and_response_shape():
    for r in routes.ROUTES:
        if r.method == 'POST':
            assert r.request_schema is not None and r.response_schema, r.path
            if r.idempotent == 'required':
                assert 'idempotency_key' in r.request_schema['required'], r.path


def _calls(name, *tops):
    out = []
    for top in tops:
        for path, tree in _py(*top):
            for n in ast.walk(tree):
                if isinstance(n, ast.Call):
                    f = ast.unparse(n.func)
                    if f == name or f.endswith('.' + name):
                        out.append(path)
    return sorted(set(out))


def test_one_engine_host_and_one_database_opener_outside_the_tests():
    """L3: Engine(...) is built by the Core runtime and the in-process judge
    binding; Database.open(...) likewise. Both take core.lock first. The dry run of the
    old history (P22-H H4) opens a database of its own, always by a path it made."""
    places = (('archeus',), ('claude_sessions',), ('tools',), ('tests', 'v1', 'judge'))
    assert _calls('Engine', *places) == ['archeus/core/runtime.py', 'tests/v1/judge/client.py']
    assert _calls('Database.open', *places) == ['archeus/core/runtime.py',
                                                'archeus/legacy/dryrun.py',
                                                'tests/v1/judge/client.py']
    (opened,) = [ast.unparse(n) for _p, t in _py('archeus', 'legacy') for n in ast.walk(t)
                 if isinstance(n, ast.Call) and ast.unparse(n.func) == 'Database.open']
    assert opened == 'Database.open(path)'
    for path in ('archeus/core/runtime.py', 'tests/v1/judge/client.py'):
        src = open(os.path.join(ROOT, path), encoding='utf-8').read()
        assert src.index('discovery.acquire(') < src.index('Database.open('), path


def test_nothing_in_p35b_writes_a_process_registry():
    """P11 owns run/processes.jsonl; nothing here may even name it."""
    docs = set()
    for top in (('archeus', 'api'), ('archeus', 'cli'), ('archeus', 'core')):
        for path, tree in _py(*top):
            for n in ast.walk(tree):
                body = getattr(n, 'body', None)
                if (isinstance(body, list) and body and isinstance(body[0], ast.Expr)
                        and isinstance(body[0].value, ast.Constant)):
                    docs.add(id(body[0].value))
            for n in ast.walk(tree):
                if isinstance(n, ast.Constant) and id(n) not in docs and isinstance(
                        n.value, str):
                    assert 'processes.jsonl' not in n.value, path
                if isinstance(n, (ast.Name, ast.Attribute)):
                    assert 'processes_registry' not in ast.unparse(n), path
