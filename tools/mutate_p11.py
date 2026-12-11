"""The P11 mutation suite (p11-design-gate §24.3): break each invariant the
execution orchestrator keeps, run the tests that guard it, and require them to
fail.

    py tools/mutate_p11.py            every mutation
    py tools/mutate_p11.py X05 X12    only these

Each mutation replaces exact snippets (each must occur once in its file; a
mutation of a guard that is checked twice breaks both, so what is measured is
the invariant and not one copy of it), runs its tests, and restores the files
whatever happens. A mutation the tests do not catch ("survived") fails the run.
It edits sources: run it with nothing else running against the tree.
"""

import contextlib
import json
import os
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = 'archeus/core/application/executions.py'
MGR = 'archeus/core/execution/manager.py'
CAN = 'archeus/core/execution/canonical.py'
NODE = 'archeus/node/local.py'
HOOK = 'archeus/harnesses/hook.py'
I = 'tests/v1/integration/test_execution.py'
S = 'tests/v1/integration/test_execution_security.py'
U = 'tests/v1/unit/test_execution_units.py'
VER = 'tests/v1/integration/test_verification.py'
B6 = 'tests/v1/unit/test_fix_batch6.py'
AC = 'tests/v1/contract/test_adapter_contract.py'
def _timeout_from_env(name, default):
    raw = os.environ.get(name, '').strip() or str(default)
    if not (raw.isascii() and raw.isdigit()) or int(raw) <= 0:
        raise SystemExit('%s must be a positive whole number of seconds, got %r' % (name, raw))
    return int(raw)


TIMEOUT_S = _timeout_from_env("MUTATE_TIMEOUT_S", 900)

MUTATIONS = [
    # ── authorisation and the binding (§7, §10.4) ──
    ('X01', 'P9 authorisation skipped at the hook', [(EX,
     "    for a in actions:\n        got = authorization.evaluate_action(",
     "    for a in ():\n        got = authorization.evaluate_action(")],
     [I + '::test_E40_an_allowed_tool_call_runs_and_its_decision_is_recorded']),
    ('X02', 'a stale (superseded) dispatch authorisation accepted', [(EX,
     "    if not latest or latest[-1].id != e.policy_decision_id or latest[-1].outcome != "
     "'covered':",
     "    if not latest or latest[-1].outcome != 'covered':")],
     [I + '::test_E04_a_superseded_authorisation_never_starts']),
    ('X03', 'a superseded plan accepted', [(EX,
     "    if prow is None or prow.entity.id != e.plan_id or prow.entity.state != 'APPROVED':",
     "    if prow is None:")],
     [I + '::test_E05_a_superseded_plan_never_starts']),
    ('X04', 'the plan digest ignored', [(EX,
     "    if plan.digest != e.plan_digest or not authorization.intact(conn, plan):",
     "    if False:")],
     [I + '::test_E06_a_plan_whose_rows_no_longer_match_its_digest_never_starts']),
    ('X05', 'the task binding ignored', [(EX,
     "    if trow is None or trow.entity.plan_id != plan.id or trow.entity.state != 'RUNNING':",
     "    if False:")],
     [I + '::test_E07_the_binding_names_its_exact_task']),
    # ── process identity (§15.1) ──
    ('X06', 'a process identified by its pid alone', [(NODE,
     "                and proc.process_create_time(handle.pid) == handle.create_time)",
     "                and proc.process_create_time(handle.pid) is not None)")],
     [I + '::test_E10_a_pid_now_held_by_another_process_is_never_killed']),
    ('X07', 'a reused pid killed', [(NODE,
     "        if not self.alive(handle):\n            return 'gone'",
     "        if False:\n            return 'gone'")],
     [I + '::test_E10_a_pid_now_held_by_another_process_is_never_killed']),
    # ── the hook's guards (§10) ──
    ('X08', 'the hook token not checked', [(EX,
     "    if not (e.hook_token_hash and isinstance(tok, str) and hmac.compare_digest(",
     "    if False and not (e.hook_token_hash and isinstance(tok, str) and hmac.compare_digest(")],
     [I + '::test_E44_a_request_with_another_executions_token_is_refused']),
    ('X09', 'the hook sequence not checked', [(EX,
     "    if seq <= e.hook_seq:",
     "    if False:")],
     [I + '::test_E45_a_replayed_or_reordered_request_is_refused']),
    ('X10', 'the hook directory not checked', [(HOOK,
     "    if not (home and token and _ID.match(eid)):",
     "    if not (home and token):")],
     [I + '::test_E48_the_hook_refuses_to_run_inside_itself_or_without_an_identity']),
    # ── concrete boundaries (§11) ──
    ('X11', 'the branch check skipped', [(EX,
     "    if not branch_ok:",
     "    if False:")],
     [I + '::test_E46_a_workdir_escape_or_a_branch_mismatch_halts']),
    ('X12', 'the host dropped from the action', [(CAN,
     "        return [Action(action_class='web', target=url, host=host, chip_host=clear_host(url))], False",
     "        return [Action(action_class='web', target=url, chip_host=clear_host(url))], False")],
     [I + '::test_E43_a_host_rule_reaches_the_action']),
    ('X13', 'the workdir check skipped', [(EX,
     "    if not cwd_ok:",
     "    if False:")],
     [I + '::test_E46_a_workdir_escape_or_a_branch_mismatch_halts']),
    ('X14', 'an unclassified command classified permissive', [(CAN,
     "        return ([_unclassified('command', _stored_command(cmd, tool))], True), result",
     "        return ([_unclassified('command', _stored_command(cmd, tool))], False), result")],
     [I + '::test_E42_an_unclassified_command_is_judged_as_the_strictest_class']),
    # ── runtime (§12) ──
    ('X15', 'the ceiling not enforced', [(MGR,
     "        if worst >= allocation and _fresh_reading(got):",
     "        if False:")],
     [I + '::test_E30_crossing_the_allocation_stops_the_execution_uncharged_and_drops_affinity']),
    ('X16', 'the breaker disabled', [(EX,
     "        if a.health in ('AVAILABLE', 'CONSTRAINED') and len(recent) >= STORM:",
     "        if False:")],
     [I + '::test_E32_the_breaker_is_per_account_and_counts_only_resource_failures']),
    # ── the e-stop (§13) ──
    ('X17', 'the e-stop ignored at spawn', [
        (MGR, "        if disarmed:\n            self._do(X.refuse, execution_id=e.id, "
              "reason='emergency stop: nothing starts',",
              "        if False:\n            self._do(X.refuse, execution_id=e.id, "
              "reason='emergency stop: nothing starts',"),
        (MGR, "        if self.node.disarmed():\n            self._revoke_broker(e, brk)\n"
              "            self._do(X.refuse, execution_id=e.id, "
              "reason='emergency stop: nothing starts',",
              "        if False:\n            self._revoke_broker(e, brk)\n"
              "            self._do(X.refuse, execution_id=e.id, "
              "reason='emergency stop: nothing starts',")],
     [I + '::test_E14_nothing_starts_while_disarmed']),
    ('X18', 'an e-stop racing the spawn ignored', [(MGR,
     "        if self.node.disarmed():            # the e-stop raced the spawn: it loses",
     "        if False:")],
     [I + '::test_E25_an_estop_racing_a_spawn_kills_what_started']),
    # ── ends and duplicates (§8) ──
    ('X19', 'a duplicate completion accepted', [(EX,
     "        raise lifecycle.IllegalTrigger('execution', e.state, 'record_end',\n"
     "                                       'the execution has already ended')",
     "        return {'execution_id': e.id, 'state': e.state}")],
     [I + '::test_E27_a_second_report_of_one_end_changes_nothing']),
    ('X20', 'a duplicate stop accepted', [(EX,
     "    e = _fire(tx, e.id, 'stop', actor, reason, {'stop_reason': stop_reason})",
     "    if e.state not in LIVE:\n        return {'execution_id': e.id, 'state': e.state}\n"
     "    e = _fire(tx, e.id, 'stop', actor, reason, {'stop_reason': stop_reason})")],
     [I + '::test_E22_a_user_stop_kills_by_identity_charges_nothing_and_blocks_the_mission']),
    ('X21', 'usage detached from its execution', [(EX,
     "    tx.insert(entities.UsageLedger(id=ids.new_id('usage_ledger'), execution_id=e.id,",
     "    tx.insert(entities.UsageLedger(id=ids.new_id('usage_ledger'), execution_id=None,")],
     [I + '::test_E33_usage_is_the_providers_cumulative_figure_ledgered_once_at_the_end']),
    ('X22', 'ENDED_OK straight to SUCCEEDED', [(EX,
     "                           reason='%s; verifying' % why)[0].entity\n",
     "                           reason='%s; verifying' % why)[0].entity\n"
     "        t = lifecycle.fire(tx, entities.Task, t.id, 'checks_passed', actor=actor,\n"
     "                           reason=why)[0].entity\n")],
     [I + '::test_E01_an_authorised_task_runs_and_a_clean_exit_is_evidence_not_success']),
    ('X23', 'a vanished process recorded as success', [(EX,
     "    ok = exit_code == 0 and not killed and not halted",
     "    ok = not halted")],
     [I + '::test_E13_a_vanished_process_is_never_success']),
    ('X24', 'uncharged ends charged', [(EX,
     "                       charged=e.stop_reason not in UNCHARGED, ended_at=_now_iso(),",
     "                       charged=True, ended_at=_now_iso(),")],
     [I + '::test_E22_a_user_stop_kills_by_identity_charges_nothing_and_blocks_the_mission']),
    ('X25', 'charged ends uncharged', [(EX,
     "                   charged=missing is not None or not (uncharged or stop),\n",
     "                   charged=False,\n")],
     [I + '::test_E26_a_failing_task_retries_with_new_executions_until_its_budget']),
    ('X26', 'progress offset allowed to go backwards', [(EX,
     "    if offset < e.stream_offset:\n        raise ValueError(",
     "    if False:\n        raise ValueError(")],
     [I + '::test_E71_progress_never_goes_backwards']),
    # ── recovery (§15.3) ──
    ('X27', 'an orphan left running on a disarmed boot', [(MGR,
     "        if alive and disarmed:\n            self.node.kill(adapter, handle, reason='disarmed')",
     "        if False:\n            self.node.kill(adapter, handle, reason='disarmed')")],
     [I + '::test_E62_a_disarmed_core_kills_live_orphans_at_boot']),
    ('X28', 'restart reconciliation skipped', [(MGR,
     "            try:\n                self._reconcile_one(e, disarmed)\n",
     "            try:\n")],
     [I + '::test_E60_a_new_core_adopts_a_live_process_and_records_its_end']),
    # ── resume (§14) ──
    ('X29', 'a resume without re-routing', [(EX,
     "            if (rd.result not in ('selected', 'fallback')\n"
     "                    or (rd.harness_id, rd.account_id) != (e.harness_id, e.account_id)):",
     "            if False:")],
     [S + '::test_S05_a_resume_never_routes_around_p10']),
    ('X30', 'a resume without P9', [(EX,
     "            auth = authorization.check_dispatch(tx, actor=actor, policy=policy,\n"
     "                                                missions=missions, mission=m, plan=plan, "
     "task=t)",
     "            auth = {'outcome': 'covered', 'policy_decision_id': e.policy_decision_id}")],
     [S + '::test_S07_a_resume_is_judged_by_p9_again']),
    # ── found by Windows CI after P12 (p12-design-gate §31) ──
    ('X31', 'a process\'s stream offset read after its spawn', [(MGR,
     "        try:\n            offset = self._offset(e)\n        except OSError as err:\n"
     "            # charged like a workspace that cannot be made (P11 note 11): the row is INTENT\n"
     "            # with its process_seq committed, so no later pass calls _spawn again; an\n"
     "            # uncharged end here would re-dispatch the task on every tick\n"
     "            log.error('the stream could not be read at spawn: %s', type(err).__name__)\n"
     "            self._revoke_broker(e, brk)\n"
     "            self._do(X.refuse, execution_id=e.id, stop_reason='workspace',\n"
     "                     reason='the stream could not be read at spawn: %s' % type(err).__name__)\n"
     "            self._release_isolation(e)\n"
     "            return True\n",
     ""), (MGR,
     "self._procs[e.id] = self._fresh(adapter, handle, seq, offset, None)",
     "self._procs[e.id] = self._fresh(adapter, handle, seq, self._offset(e), None)")],
     [I + '::test_E83_output_written_before_the_spawn_returns_is_first_output',
      I + '::test_E84_pressure_written_before_the_spawn_returns_still_hands_off']),
    ('X32', 'independent tasks of a mission serialised', [('archeus/core/engine.py',
     "            if len(mine) >= MISSION_PARALLEL:",
     "            if len(mine) >= 1:")],
     [I + '::test_E50_independent_tasks_run_at_the_same_time']),
    # ── a task's workspace (§28 note 11) ──
    ('X33', 'an existing task branch makes every attempt fail', [(NODE,
     "            flag = '-B'\n",
     "            flag = '-b'\n")],
     [VER + '::test_a_branch_left_by_a_failed_worktree_add_does_not_stop_the_task']),
    ('X34', 'a task branch with unmerged commits moved to its base', [(NODE,
     "            if not LocalNode.git_is_ancestor(root, branch, base):",
     "            if False:")],
     [VER + '::test_a_task_branch_holding_commits_its_base_lacks_is_never_moved']),
    ('X35', 'a workspace failure spends no attempt', [(EX,
     "    fields = {'stop_reason': stop_reason, 'charged': stop_reason not in UNCHARGED,",
     "    fields = {'stop_reason': stop_reason, 'charged': False,")],
     [VER + '::test_a_workspace_that_cannot_be_made_spends_the_tasks_attempts']),
    ('X36', 'a workspace failure reported as a stale binding', [(MGR,
     "reason='no workspace: %s' % err,\n                     stop_reason='workspace')",
     "reason='no workspace: %s' % err,\n                     stop_reason='binding')")],
     [VER + '::test_a_workspace_that_cannot_be_made_spends_the_tasks_attempts']),
    ('X37', 'the hook accepts an answer for a request that was rewritten', [(HOOK,
     "if isinstance(got, dict) and got.get('digest') != digest:", 'if False:')],
     [U + '::test_a_request_the_execution_rewrote_is_not_answered_as_the_hooks_review_r4']),
    ('X38', 'a request of any size is parsed', [(NODE,
     "body = json.loads(data.decode('utf-8')) if len(data) <= MAX_REQUEST_BYTES else None",
     "body = json.loads(data.decode('utf-8'))")],
     [U + '::test_a_request_past_the_size_bound_is_unreadable_and_never_parsed',
      U + '::test_a_response_past_the_size_bound_does_not_answer_a_request']),
    ('X39', 'a request file is read whole', [(NODE,
     'data = f.read(min(size, MAX_REQUEST_BYTES) + 1)', 'data = f.read()')],
     [U + '::test_a_request_past_the_size_bound_is_unreadable_and_never_parsed']),
    # -- a restart's reconciliation never raises (fix batch 6) --
    ('X40', 'a spawned, unrecorded, exited INTENT ended without being recorded started',
     [(MGR,
       "            self._do(X.record_process, execution_id=e.id, pid=handle.pid,\n"
       "                     create_time=handle.create_time, process_seq=e.process_seq)\n"
       "            return self._collect_gone(self._reload(e), adapter, handle)",
       "            return self._collect_gone(e, adapter, handle)")],
     [B6 + '::test_an_intent_spawned_and_never_recorded_that_exited_ends_through_the_state_'
           'machine']),
    ('X41', 'a harness that is not registered raises out of the pass and the boot',
     [(MGR, "        except (KeyError, PolicyStubError) as err:\n"
             "            reason =",
       "        except () as err:\n"
       "            reason =")],
     [B6 + '::test_a_live_row_with_an_unregistered_harness_ends_with_a_reason_and_never_raises',
      B6 + '::test_a_stubbed_policy_refusal_is_treated_as_an_unserved_harness']),
    ('X42', 'the process of an unregistered harness left running',
     [(MGR, "        if handle is not None and self.node.alive(handle):\n"
             "            self.node.kill_identity(handle)",
       "        if False:\n"
       "            self.node.kill_identity(handle)")],
     [B6 + '::test_a_live_row_with_an_unregistered_harness_ends_with_a_reason_and_never_raises']),
    ('X43', 'an empty request answered with an answer that never matches it',
     [(NODE, "'nonce': None if request is None else json.loads(_nonce_text(request.get('nonce'))),",
       "'nonce': request and json.loads(_nonce_text(request.get('nonce'))),")],
     [B6 + '::test_a_falsy_request_is_answered_once_not_on_every_pass']),
    # -- review fixes 1-6 (fix batch 10) --
    ('X44', 'a deeply nested request file raises out of the parse and the exec loop', [(NODE,
     "    except (OSError, ValueError, RecursionError):   # a deep `[[[...` is a file, not a crash",
     "    except (OSError, ValueError):")],
     [U + '::test_a_deeply_nested_request_or_answer_is_unreadable_not_a_crash_of_core']),
    ('X45', 'a deeply nested stream line raises out of read_stream and Core', [(
     'archeus/harnesses/base.py',
     "        except (ValueError, RecursionError):    # `{{{...` 100k deep is a stderr line, not a crash",
     "        except ValueError:")],
     [AC + '::test_a_deeply_nested_stream_line_is_a_stderr_event_not_a_crash_of_core']),
    ('X46', 'every answered pair is read again on every tick', [(NODE,
     "            if None not in stamp and seen.get(head) == stamp:",
     "            if False:")],
     [U + '::test_an_answered_pair_is_not_read_again_on_every_tick']),
    ('X47', 'an answered pair is skipped though its request changed in place', [(NODE,
     "    return st.st_mtime_ns, st.st_size, st.st_ino", "    return st.st_size, st.st_ino")],
     [U + '::test_an_answered_pair_that_changed_on_disk_is_judged_again']),
    ('X48', 'a pair answered within the clock tick is remembered', [(NODE,
     "                if all(x is not None and x[0] < settled for x in stamp):",
     "                if all(x is not None for x in stamp):")],
     [U + '::test_an_answer_to_an_earlier_request_with_the_same_number_does_not_answer_a_new_one']),
    ('X49', 'a file is read for the whole bound, not the bytes it holds', [(NODE,
     "            data = f.read(min(size, MAX_REQUEST_BYTES) + 1)",
     "            data = f.read(MAX_REQUEST_BYTES + 1)")],
     [U + '::test_a_file_is_read_for_the_bytes_it_holds_not_for_the_bound']),
    ('X50', 'a nonce that is not equal to itself keeps a request pending forever', [(NODE,
     "if res is not None and _same(res.get('nonce'), (body or {}).get('nonce')):",
     "if res is not None and res.get('nonce') == (body or {}).get('nonce'):")],
     [U + '::test_a_request_whose_nonce_is_not_equal_to_itself_is_answered_once']),
    ('X51', 'the hook waits out WAIT_S on a request Core cannot read', [(HOOK,
     "    if len(json.dumps(body)) > MAX_REQUEST_BYTES - 64:",
     "    if False:")],
     [U + '::test_a_tool_call_over_the_request_bound_halts_at_once_not_after_the_wait']),
    ('X52', 'the hook halts a tool call that fits the request bound', [(HOOK,
     "    if len(json.dumps(body)) > MAX_REQUEST_BYTES - 64:",
     "    if len(json.dumps(body)) > 0:")],
     [U + '::test_a_tool_call_just_inside_the_request_bound_is_still_asked']),
]


#: Mutant runs write no bytecode, and a restored file's cached bytecode is
#: dropped: a mutant the same size as the original line, restored within the
#: same second, otherwise leaves its compiled code live (a .pyc is checked by
#: source size and whole-second mtime) and every later test runs the mutant.
_ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')


def _drop_pyc(path):
    import importlib.util
    try:
        os.remove(importlib.util.cache_from_source(path))
    except FileNotFoundError:
        pass


LOCK = '.mutation-run.lock'
JOURNAL = '.mutation-run.journal'
EMPTY_LOCK_GRACE_S = 5
TIMED_OUT = 'timed out'


def _pid_alive(pid):
    if os.name != 'nt':
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True
    import ctypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    h = k32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ctypes.get_last_error() == 5           # access denied: the process exists
    try:
        code = ctypes.c_ulong()
        k32.GetExitCodeProcess(h, ctypes.byref(code))
        return code.value == 259                      # STILL_ACTIVE
    finally:
        k32.CloseHandle(h)


def _lock_is_stale(lock):
    """A lock holding a live PID is held; an empty one is held while young (another run has
    just created it and is about to write its PID) and stale once old (a run killed before it
    wrote its PID, or a lock from before PIDs were written); anything else is not ours to remove."""
    try:
        with open(lock, encoding='ascii', errors='replace') as f:
            text = f.read().strip()
        if not text:
            return time.time() - os.path.getmtime(lock) > EMPTY_LOCK_GRACE_S
    except OSError:
        return False
    try:
        pid = int(text)
    except ValueError:
        return False
    return pid <= 0 or not _pid_alive(pid)


@contextlib.contextmanager
def tree_lock():
    """One mutation run per tree: a second one would restore the first one's mutant as the
    original. A lock left by a killed run (its PID is gone) is replaced, not honoured."""
    lock = os.path.join(ROOT, LOCK)
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        if not _lock_is_stale(lock):
            raise SystemExit('another mutation run holds the tree (%s); wait for it, or delete '
                             'the file if no run is alive' % lock)
        os.remove(lock)
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'w', encoding='ascii') as f:
        f.write(str(os.getpid()))
    try:
        _recover()
        yield
    finally:
        with open(lock, encoding='ascii', errors='replace') as f:
            owned = f.read().strip() == str(os.getpid())
        if owned:
            os.remove(lock)


def _recover():
    """Put back the originals a killed run left mutated (its journal), before this run starts."""
    journal = os.path.join(ROOT, JOURNAL)
    if not os.path.exists(journal):
        return
    try:
        with open(journal, encoding='utf-8') as f:
            originals = json.load(f)
    except ValueError:    # killed while _journal was writing it: keep it, name the files, do not die
        print('journal %s is torn: a run was killed mid-write; its files may be mutated' % journal, file=sys.stderr)
        return
    bad = restore({os.path.join(ROOT, rel): (src, None) for rel, src in originals.items()})
    if bad:    # the journal is the only copy of the originals: keep it, and do not run on a mutated tree
        raise SystemExit('could not restore %s, still mutated; the journal %s is kept, fix the '
                         'files and rerun' % (', '.join(sorted(bad)), journal))
    os.remove(journal)
    print('restored %s, left mutated by a killed run' % ', '.join(sorted(originals)), file=sys.stderr)


def _journal(files):
    """The originals of the files a mutant is about to change, on disk before the first write:
    a run killed in between leaves them for _recover."""
    with open(os.path.join(ROOT, JOURNAL), 'w', encoding='utf-8') as f:
        json.dump({os.path.relpath(p, ROOT): src for p, (src, _m) in files.items()}, f)


def _unjournal():
    os.remove(os.path.join(ROOT, JOURNAL))


def restore(files):
    """Each file of *files* back to its original and its bytecode dropped; a failure on one
    does not stop the others. Returns the paths still not restored."""
    unrestored = []
    for path, (src, _mutated) in files.items():
        for step in (lambda: _write(path, src), lambda: _drop_pyc(path)):
            try:
                step()
            except OSError:
                if path not in unrestored:
                    unrestored.append(path)
    return unrestored


def pick(mutations, selected):
    """The mutants named in *selected* (all when none is named). An unknown id stops the
    run before anything runs: a typo must never pass with nothing tested."""
    ids = [m[0] for m in mutations]
    unknown = [s for s in selected if s not in ids]
    if unknown:
        raise SystemExit('no such mutant: %s (this suite runs %s to %s)'
                         % (', '.join(unknown), ids[0], ids[-1]))
    chosen = [m for m in mutations if not selected or m[0] in selected]
    if not chosen:
        raise SystemExit('no mutant selected')
    return chosen


def kill_tree(p):
    if os.name == 'nt':
        subprocess.run(['taskkill', '/F', '/T', '/PID', str(p.pid)], capture_output=True)
    else:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass


def run_guard(cmd, timeout=TIMEOUT_S, **kw):
    """subprocess.run that, on timeout, kills the whole process tree (the servers and
    browsers a mutant's tests start too) and then raises TimeoutExpired."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         start_new_session=os.name != 'nt', **kw)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(p)
        p.communicate(timeout=60)     # a grandchild that outlived the kill holds the pipes open
        raise
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


def pytest_guard(tests, fail_fast=True, timeout=TIMEOUT_S):
    """(returncode, output) of pytest on *tests*; (None, TIMED_OUT) past *timeout* seconds."""
    try:
        r = run_guard([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                       *(['-x'] if fail_fast else []), *sorted(set(tests))], timeout=timeout,
                      cwd=ROOT, env=_ENV, encoding='utf-8', errors='replace')
    except subprocess.TimeoutExpired:
        return None, TIMED_OUT
    return r.returncode, (r.stdout + r.stderr)[-3000:]


def _baseline(tests):
    """A mutant "killed" by a test that already fails proves nothing: every
    guarding test must pass on the unmutated tree first."""
    code, out = pytest_guard(tests, fail_fast=False, timeout=TIMEOUT_S)
    if code is None:
        raise SystemExit("the guarding tests did not finish within %d s on the unmutated tree; "
                         "raise MUTATE_TIMEOUT_S if the suite is legitimately slow" % TIMEOUT_S)
    if code:
        raise SystemExit('the guarding tests fail on the unmutated tree; fix them first:\n%s'
                         % out)


def _write(path, text):
    """Replace *path* with *text* through a temp file, so a failed write never leaves it
    half-written."""
    tmp = path + '.mutant-tmp'
    try:
        with open(tmp, 'w', encoding='utf-8', newline='') as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def run_mutants(chosen, guard):
    """Each (mid, what, edits, tests) of *chosen* in turn: its snippets applied, guard(tests)
    run on the mutant (-> (code, output), code None = hung), the files restored whatever
    happens. Only pytest exit 1 is a kill; a hang is TIMEOUT and any other exit is ERROR
    (the tests did not run), and either one fails the run."""
    for _mid, _what, edits, _tests in chosen:          # every snippet checked before any run
        _apply(edits)
    survived, killed, timeouts, errors = [], [], [], []
    for mid, what, edits, tests in chosen:
        files = _apply(edits)
        _journal(files)
        try:
            for path, (_src, mutated) in files.items():
                _write(path, mutated)
            code, _out = guard(tests)
        finally:
            unrestored = restore(files)
            if unrestored:
                raise SystemExit('NOT RESTORED, the tree still holds a mutant: %s (the next run '
                                 'restores it from %s)'
                                 % (', '.join(os.path.relpath(p, ROOT) for p in unrestored), JOURNAL))
            _unjournal()
        if code is None:
            timeouts.append(mid)
            verdict = 'TIMEOUT'
        elif code == 0:
            survived.append(mid)
            verdict = 'SURVIVED'
        elif code == 1:
            killed.append(mid)
            verdict = 'killed'
        else:
            errors.append(mid)
            verdict = 'ERROR'
        print('%-5s %-8s %s' % (mid, verdict, what), flush=True)
    total = len(killed) + len(survived) + len(timeouts) + len(errors)
    print('\n%d/%d killed' % (len(killed), total))
    if timeouts:
        print('%d timed out: not a kill, the run fails' % len(timeouts))
    if errors:
        print('%d errored (pytest exit other than 0 or 1): not a kill, the run fails'
              % len(errors))
    return 1 if survived or timeouts or errors else 0


_TS_CHECK = os.path.join(ROOT, 'tools', 'mutant_tscheck.cjs')


def ts_errors(items):
    """For [(path, text)] of mutated TypeScript: why each does not parse or, for an
    SPA source, does not type-check as the build would (None when clean). One node
    process for the batch; nothing is written."""
    try:
        r = subprocess.run(['node', _TS_CHECK], capture_output=True, text=True,
                           encoding='utf-8', timeout=TIMEOUT_S,
                           input=json.dumps({'app': os.path.join(ROOT, 'clients', 'app'),
                                             'items': [{'path': os.path.join(ROOT, p), 'text': t}
                                                       for p, t in items]}))
    except subprocess.TimeoutExpired:
        raise SystemExit('TypeScript mutants timed out after %d s (node check)' % TIMEOUT_S)
    if r.returncode:
        raise SystemExit('cannot check TypeScript mutants (node and clients/app/node_modules '
                         'are needed):\n%s' % r.stderr[-1000:])
    return [e or None for e in json.loads(r.stdout)]


def as_file(src, snippet):
    """*snippet*, written with LF, in the line endings of *src*: a CRLF checkout
    (Windows, core.autocrlf) must match and mutate a file exactly as an LF one does,
    without the mutant changing a line ending it does not rewrite."""
    return snippet.replace('\n', '\r\n') if '\r\n' in src else snippet


def parse_error(path, text):
    """Why mutated *text* of *path* does not parse — or, for an SPA source, does not
    type-check — or None. Such a mutant fails every test that loads it, which proves
    nothing about the invariant it was written for: it is a BROKEN mutant, never a
    kill."""
    if path.endswith('.py'):
        try:
            compile(text, path, 'exec')
        except SyntaxError as e:
            return 'line %s: %s' % (e.lineno, e.msg)
    elif path.endswith('.json'):
        try:
            json.loads(text)
        except ValueError as e:
            return str(e)
    elif path.endswith(('.ts', '.tsx')):
        return ts_errors([(path, text)])[0]
    return None


def _apply(edits):
    """{path: (original, mutated)} for *edits*; raises if a snippet is not unique or
    the mutated file does not parse (a broken mutant stops the run, uncounted)."""
    out = {}
    for rel, old, new in edits:
        path = os.path.join(ROOT, rel)
        if path not in out:
            with open(path, encoding='utf-8', newline='') as f:
                src = f.read()
            out[path] = (src, src)
        src, cur = out[path]
        old, new = as_file(src, old), as_file(src, new)
        if cur.count(old) != 1:
            raise SystemExit('the snippet occurs %d times in %s:\n%s' % (cur.count(old), rel,
                                                                        old))
        out[path] = (src, cur.replace(old, new))
    for path, (_src, mutated) in out.items():
        err = parse_error(path, mutated)
        if err:
            raise SystemExit('BROKEN MUTANT: %s does not parse once mutated (%s):\n%s'
                             % (os.path.relpath(path, ROOT), err, edits))
    return out


def run(selected=()):
    with tree_lock():
        chosen = pick(MUTATIONS, selected)
        _baseline([t for m in chosen for t in m[3]])
        return run_mutants(chosen, pytest_guard)


if __name__ == '__main__':
    sys.exit(run(sys.argv[1:]))
