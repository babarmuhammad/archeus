# P24 security review map

Read-only map of which independent security review exists for each V1 surface, at which commit, what it left open, and how far the code has moved since. Built from the review files in `.collab/reviews/`, the threat model drafts, the design gates and `git log`. No code was changed and nothing was run.

## How to read the table

- Base commit: the commit the last review covers. Where a review cites no hash (the Codex design reviews), the base is the last commit before the review file date, and the table says so.
- Commits since: `git log --oneline <base>..HEAD -- <files> | wc -l`, run in the worktree at 382b17fc. Bases used: `f7f109f3` (T-128), `0ba50bea` (Qwen round-52, covers `ad231f79..0ba50bea`), `3d7b8a74` (Codex design reviews of 2026-12-04 to 12-06, base as of 2026-12-06).
- Qwen findings are graded HIGH, MEDIUM, LOW. HIGH and MEDIUM count as Required and Should. Several Qwen findings were written against an older checkout and are marked "needs verification"; line numbers have drifted.
- Codex design reviews review ADRs and design docs, not the code, unless the item cites a `.py` file.

## Table

| Surface | Main files | Last independent review (file, base, verdict) | Required / Should still OPEN | Commits since review | Risk note | Recommendation |
|---|---|---|---|---|---|---|
| API and auth | `archeus/api/auth.py`, `routes.py`, `server.py`, `sse.py`, `presence.py`, `schemas.py` | `.collab/reviews/QWEN-REVIEW-T-2534-qwen.md`, base `0ba50bea`, findings only (no verdict line). Codex `CODEX-REVIEW-design-api2.md` (2026-12-04, base about `c51c9cf4`), CHANGES, design only | 2 open against the code: T-2534 #1 HIGH "5th wrong PIN can 500, `record_step_up_lockout` not in tree" (the function now exists at `archeus/core/application/commands.py:203`, so it needs re-check); T-2534 #5 MEDIUM `_step_up_failed` runs its side effect before its guard (`routes.py:1055`). Plus the design item ADR-0053 MXC vs AppContainer (Required, shared with isolation) | 6 (since `0ba50bea`); 0 since `f7f109f3` | Remote-facing entry point, origin gate, tokens, step-up, CSRF and Host checks. The only code review is a Qwen read of one round. No Claude or Codex code review of the auth path exists | Fresh review. Largest exposure, and the HIGH item is unverified |
| Old app loopback server (`gui_api`, `gui`) | `claude_sessions/gui_api.py` (job_cancel at line 284), `claude_sessions/gui.py`, `claude_sessions/gui_html.py`, `gui_qt.py` | Qwen `QWEN-REVIEW-T-2516-qwen.md` and `QWEN-REVIEW-T-2533-qwen.md`, base `0ba50bea`, findings only | 3 at HIGH or MEDIUM: T-2516 #1 HIGH "job_cancel finished path: cancel_event not set when procs empty, billed loop continues"; T-2516 #2 MEDIUM "job_cancel returns 404 for an already finished job"; T-2533 #7 MEDIUM "write side invents True for one class". Plus T-2522 #5 LOW | 5 on `gui_api.py` (since `0ba50bea`); 0 on `gui.py` | Still a shipped listener beside V1. Not covered by any review of its own. The HIGH item is a billing-loop leak, not a remote hole | Fresh review, or retire the listener before P24 closes. Review first because it still listens |
| Isolation and broker | `archeus/node/` (`local.py`, `isolation.py`, `staging.py`), `archeus/core/pv20.py` | Codex `CODEX-REVIEW-design-isolation4.md` (2026-12-04, base about `c51c9cf4`) and `CODEX-REVIEW-design-execution5.md` (2026-12-06, base `3d7b8a74`), both CHANGES, design plus one code item | Required: ADR-0053 §1 and `pv20-execution-isolation-design.md:105` still select MXC/PSEC, against the owner ruling for native AppContainer and a named-pipe broker. `core/pv20.py:163` selects the loopback broker, and the named-pipe backend always refuses. Should: `node/local.py:1294` existing directory bypasses base and ownership checks (P2). The Codex line `archeus/node/broker.py:296` no longer exists, so that reference has drifted | 19 on `archeus/node/` since `3d7b8a74` (26 since `c51c9cf4`) | Boundary that is supposed to contain execution. Its design is in conflict with the owner decision, and the code it would protect is not finished. A code review now would test the wrong design | Fresh review of the ADR decision first (design, not code), then a code review once the decision is settled |
| Execution and command allow-list (also covers the hook entry point `serve_hook`) | `archeus/core/execution/canonical.py`, `command_allowlist.py`, `manager.py`; `claude_sessions/hooks.py` path | `.collab/reviews/T-128-f7f109f3.claude.md` (the model review), base `f7f109f3`, verdict CHANGES | Required N1: `Monitor` and `Workflow` allowed with command-shaped input under an allow-everything policy (`needs_command_cap`). Should S-a: unknown tool with `code` or `args` field allowed. Should S-b: non-Bash shells lack the destructive floor. Carried OPEN from the older review: Claude S2 (program identity not carried), N1 (`canonicalise_hook` rescans), N3 (bare string `tool_input` read as command), Codex R2 (both-baseline proof), Codex N1 (gate line references) | 0 since `f7f109f3` on `archeus/core/execution` | Strongest and newest review in the tree. Reachability of `Monitor` and `Workflow` is limited by `allowed()`, which is why N1 is Required and not Critical | Delta review: close N1, S-a and S-b, then the carry-overs. Keep the hook surface in the same pass |
| Secrets and redaction | `archeus/core/redact.py`, `archeus/core/application/public.py` (`scrub_outcome`), `claude_sessions/failover.py` (key handling) | Codex `CODEX-REVIEW-design-redaction2.md` (2026-12-06, base `3d7b8a74`), CHANGES. Qwen `QWEN-REVIEW-T-2516-qwen.md` (base `0ba50bea`) for `scrub_outcome`. The DPAPI secrets review (P20 slice I, 2026-10-15) predates the current redaction code | Required: `redact.py:277` High. `redact()` folds Unicode markers, but `last_mark()` (line 240) scans the original text, so a fullwidth BEGIN PRIVATE KEY marker can slip past. Should: T-2516 #3 LOW-MEDIUM `scrub_outcome` no-op on dict values | 3 on `redact.py` since `3d7b8a74`; 1 on `failover.py` since `0ba50bea` | Credentials and keys in stderr and outcomes reach logs and the UI. The High item has a concrete, testable cause | Delta review of `redact.py` and `public.py`; add the fullwidth-marker pin |
| Approvals and policies | `archeus/core/policy/` (`worker.py`), `archeus/core/application/authorization.py` | Codex `CODEX-REVIEW-design-approvals6.md` (2026-12-06, base `3d7b8a74`), CHANGES. Qwen `QWEN-REVIEW-T-2534-qwen.md` for the authorization items | Should: `policy/worker.py:27` an unreadable APPROVED approval blocks discovery and expiry of unrelated approvals (P2). HIGH, needs verification: T-2534 #2 "`authorization._expirable` not found", but `_expirable` now exists at `authorization.py:980`. MEDIUM: T-2533 #4, only `usable()` handles "no expiry" and its four siblings crash | 7 on `archeus/core/policy` since `3d7b8a74` | Approval gate fails closed on some paths and crashes on others. Owns the "no expiry means never" contract | Delta review, plus a pin for each sibling of `usable()` |
| Accounts and usage | `claude_sessions/usage.py` (`_forget_departed` at line 216), `archeus/core/routing/`, `claude_sessions/failover.py` | Qwen `QWEN-REVIEW-T-2533-qwen.md`, base `0ba50bea`, findings only. `archeus/core/routing` has no review | HIGH: T-2533 #1 `_forget_departed`, the spend gate can be switched off by the settings file. Needs a re-check: the function moved (was line 250) | 1 on `usage.py` since `0ba50bea`; 0 on `routing/` | Spend control. A switched-off spend gate costs money, it does not leak data | Delta review of `usage.py` and the settings read path |
| CLI and TUI | `archeus/cli/` (`main.py`, `gui.py`, `tui/app.py`, `tui/client.py`) | Qwen `QWEN-REVIEW-T-2533-qwen.md` (base `0ba50bea`), findings only | HIGH: T-2533 #3 `tui/app.py` `_pending[correlation_id]` placeholder never woken on shutdown. LOW: T-2533 #9 frame-size cap only on the side we control (`tui/client.py`) | 3 since `0ba50bea` | Local operator surface. The HIGH is a hang, not a data exposure | Delta review |
| SPA (`clients/app/src`: untrusted text, announce, CSP) | `clients/app/src/` (`api/`, `components/`, `surfaces/`), CSP header in `archeus/api/auth.py:42` | Qwen `QWEN-REVIEW-T-2533-qwen.md` for the optimistic-lock item only. No review of the CSP or untrusted-text rendering | LOW-MEDIUM: T-2533 #8 optimistic lock is SPA-only, the TUI can still overwrite the same field. LOW: T-2534 #12 `not_found` echoes server `why` verbatim in a toast (needs confirmation of the surface) | 16 since `0ba50bea` | Renders server text and talks to the API. The CSP is set in one place, but no review has checked the rendering path. Large delta | Fresh review: 16 commits since the last read, and no review of rendering or CSP |
| Knowledge and memory | `archeus/core/knowledge/` (`ingest.py`, `passes.py`, `worker.py`), `claude_sessions/memrules.py` | Codex `CODEX-REVIEW-design-memory5.md` (design, base about `3d7b8a74`), CHANGES, two INFERRED P2 items. `archeus/core/knowledge` has no code review | Should: `memrules.py:221` syncing an empty graph deletes a user-authored `archeus-mem-x.md` lacking the ownership marker. Should: `execution/manager.py:339` replanning reads superseded knowledge | 0 on `archeus/core/knowledge` since `0ba50bea` (`memrules.py` not counted) | Deletes user files. Not a classic security hole, but a data-loss path with user content | Fresh review, scoped to file deletion and the ownership marker |
| Plugins and MCP | `plugin/` (commands, skills), `claude_sessions/mcp.py`, `docs/mcp.md` | None. Only incidental mentions in other reviews | none | 0 on `plugin/` since `f7f109f3` | Third-party-facing tool surface with no review at all | Fresh review |
| Statusline, shipped hooks, other hooks | `claude_sessions/statusline.py`, `statusline_cli.py`, `guard_hook.py`, `limit_hook.py`, `hookrules.py`, `logbash_hook.py` and the other `*_hook.py` files | Only the allow-list path, through T-128 (`serve_hook`). The other hooks have no review | none recorded | 0 on `statusline.py` and `hooks.py` since `0ba50bea` | Hooks run on every tool call. Only one path is covered | Fresh review, or fold into the execution delta |

## Surfaces with NO review at all

1. Plugins and MCP (`plugin/`, `claude_sessions/mcp.py`).
2. Statusline (`statusline.py`, `statusline_cli.py`).
3. Hooks other than the allow-list path (`guard_hook.py`, `limit_hook.py`, `logbash_hook.py`, `memdirty_hook.py`, `recall_hook.py`, and the rest).
4. The Qt and HTML old GUI (`gui_qt.py`, `gui_html.py`, `gui.py`), except for the Qwen read of `gui_api.py`.
5. Knowledge and memory code, apart from the Codex design item.
6. Failover key handling in `claude_sessions/failover.py`. The DPAPI secrets review (P20 slice I) predates it.
7. The threat model. `.collab/PV20-threat-model-draft.md` (2026-10-21) is a slice G draft for a phase that is paused. It is not tracked in git and predates the owner's AppContainer ruling. ADR-0051 §3 still asks for a threat model document. No current threat model exists in the repo.

## Proposed order for P24 (most exposed first)

1. API and auth (remote-facing, step-up, CSRF, Host).
2. Old app loopback server (`gui_api`, a live listener with an open HIGH).
3. Isolation and broker: settle the ADR-0053 design conflict before any code review.
4. Execution, allow-list and hook entry point (close N1, S-a, S-b).
5. Secrets and redaction (fullwidth marker, `scrub_outcome`).
6. Approvals and policies (unreadable approval, `usable()` siblings).
7. Accounts and usage (spend gate).
8. Plugins and MCP, statusline and other hooks (no review at all).
9. SPA (rendering and CSP, 16 commits since last read).
10. Knowledge and memory (file deletion).
11. CLI and TUI.
12. Threat model document (ADR-0051 §3) as the closing step.

## Estimate

Raw inputs: six fresh reviews at 1.5 / 3 / 6 h (low / likely / high), five delta reviews at 0.5 / 1 / 2 h, the threat model is not counted. Raw totals: 11.5 / 23 / 46 h.

Calibration uses the review-card median in `D:\Archeus\.collab\roadmap\time-stats.md`: `haiku review`, x0.41 on the likely estimate (55 records; only 42 percent landed in the low..high range, so treat the spread as rough). Calibrated: low 4.7 h, likely 9.4 h, high 18.9 h.

## Notes

- No code changed. Qwen HIGH items marked "needs verification" were not re-run.
- Line references in older reviews have drifted (`usage.py`, `authorization.py`, `broker.py`). Re-check before acting on any of them.
