# PV-12 evidence: own-call retry and stream errors

Correction 2026-12-08 (fyq1195), on base `5a498a8c`: the Path 3 clean-EOF claim above is stale for a body that carries data but no finish_reason. `iter_sse` (`claude_sessions/gateway.py:320`) now raises `ConnectionError('upstream stream ended before [DONE]')` at `:345` in that case, and `_stream` (`:652`, except at `:658`) then writes the `error` event and `message_stop`; `tests/test_fyq1150_gateway_stream_eof.py` pins it. Still true: an EOF after a chunk with a finish_reason and no [DONE] ends as a normal reply (`:320-345`, by design per the docstring), and a body with no data lines at all also ends as a normal reply (`seen` stays False). The Path 3 BREAKS entry narrows to these cases; the retry verdict is unchanged.

Re-anchored 2026-12-08 (fyq1193), on base `5e88cd74`. Old text kept below. Lines marked MOVED or CHANGED give the new anchor on that base; each was opened at the cited line and at the new line, and its identifier grepped:
- CHANGED: `claude_sessions/gateway.py:391-428` (cited as Path 3, the clean-EOF path): that span now holds tool-call accumulation and `StreamTranslator.finish()`. The EOF path is `iter_sse` at `claude_sessions/gateway.py:320`; at this base it raises `ConnectionError('upstream stream ended before [DONE]')` (`:345`) when the body has no finish_reason. The Path 3 claim needs a check against this base before a card is written; this paragraph does not change the claim.

**Date:** 2026-12-07 · **Card:** fyq1146 · **Base:** 67b9a875 · **Phase:** A0 (docs only, no code run, no network)

**Rule under test (PV-12, F-45):** retry only before the first byte; mid-stream errors raised, never truncated.
**Scope:** Archeus's own model calls (ADR-0022): headless calls, the failover proxy, the gateway. UI polling, health GETs and test helpers are excluded.

## Method

Grep of `stream|iter_lines|readline|retry|retries|backoff|attempt|read1|communicate` over `archeus/core`, `archeus/harnesses`, `claude_sessions`. Kept only calls Archeus makes for itself, then read each path end to end.

## Table

| # | Path (file:line) | How it reads the reply | Error before any byte | Error after bytes | Side effect of a retry | Verdict |
|---|---|---|---|---|---|---|
| 1 | Failover candidate loop: `claude_sessions/failover.py:480-566` (`_failover`), headers read in `_open` at `failover.py:336-366` | Status and headers only; body untouched until commit | Connect error, header timeout (`_FIRST_BYTE_TIMEOUT` 45 s, line 47) or HTTP 4xx (not 401/403/429 or last) → next candidate, same request body with another model | n/a (no retry after commit) | Request re-sent to another model after a 45 s header timeout: the first upstream may already have accepted and billed it. Byte rule holds; double-charge risk remains | FOLLOWS (side-effect risk noted, Q65) |
| 2 | Failover relay: `claude_sessions/failover.py:378-420` (`_relay`), `_passthrough` at `failover.py:422-435` | Streams with `read1(_CHUNK)` (line 407) and writes through | Not applicable: this is the commit point | `TimeoutError` (idle past `_IDLE_TIMEOUT`) at lines 414-416, and reset or broken pipe at 412-413, are swallowed; the connection closes with no error event. Other exceptions (for example `IncompleteRead`) propagate and the socket closes | None (no retry) | BREAKS: `failover.py:414-416` closes a stream that failed mid-reply with no error, so the client gets a silently truncated reply (Q64) |
| 3 | Gateway stream: `claude_sessions/gateway.py:584-652` (`_stream`), `iter_sse` at `gateway.py:320-335`, `StreamTranslator.finish` at `gateway.py:391-428` | Line by line over the upstream SSE body (`iter_sse`, loop at line 640) | Upstream error before headers → HTTP 502 JSON (lines 587-589). No retry | Exception in the loop → `error` SSE event then `message_stop` (lines 646-652). Clean EOF without `[DONE]` is not an error: `iter_sse` returns, `finish()` emits a normal `message_delta` and `message_stop` | None (no retry) | BREAKS (narrow): a clean upstream EOF before `[DONE]` is turned into a normal finished reply at `gateway.py:391-428`; the error path works (line 646). Narrowed 2026-12-08 (fyq1248), see the Path 3 bullet below. |
| 4 | Gateway non-stream: `claude_sessions/gateway.py:574-582` (`_once`) | Whole body (`r.read()`, line 577) | 502 JSON, no retry | n/a | None | NOT-STREAMED |
| 5 | `claude_sessions/llmcall.py:97-171` (`run_headless`), callers `archeus/harnesses/calls.py:127` and `:187`, `claude_sessions/gui_api.py:80` | Whole stdout via `communicate` (line 138) | Non-zero exit or spawn failure → `Result` with error, no retry in this function | Not applicable (no incremental read) | None in this function | NOT-STREAMED |
| 6 | Core call loop: `archeus/core/calls.py:141-161` (`ATTEMPTS = 2`, line 44) | Whole reply per attempt (via adapter `call`) | Adapter error → `Called` with error, no retry | Not applicable | Retry only when the parsed reply fails the schema (`_problems`); a second full paid call, usage summed (`_add`). No write tools (read-only calls), so no duplicated write | NOT-STREAMED (repeat-charge risk noted, same class as ADR-0022 "retry-once-then-ask") |
| 7 | Omniroute probe: `claude_sessions/omniroute.py:491-570` (`probe_models`, retry at line 560), `test_live` at `omniroute.py:654-675` | Whole body (`urlopen` then headers only; error body `read()` at 675) | Timeout → one retry with doubled timeout, only for status timeout or skipped | Not applicable | Second probe request (`max_tokens` 8); small, cost only | NOT-STREAMED |

Dropped as not own-call replies: `claude_sessions/proxy_base.py:238-243` (daemon health read), `claude_sessions/omniroute.py:170-176` (model catalog GET), `claude_sessions/gui_api.py` UI polling.

## BREAKS cases

- Path 2, `claude_sessions/failover.py:414-416`: an upstream idle timeout or reset after bytes is swallowed and the client gets a truncated stream with no error event. Rule says raised. Owner question Q64.
- Path 3, `claude_sessions/gateway.py:391-428` with `iter_sse` at `gateway.py:320-335`: a clean EOF before `[DONE]` finishes as a normal reply. Rule says raised. Fix is cheap (no owner choice needed if a missing terminal event becomes an error event); recommend a code card, not a question. Updated 2026-12-08 (fyq1248): narrowed to the two cases of the fyq1195 correction at the top of this note, per that correction: a body with data but no finish_reason now raises at `iter_sse` `gateway.py:345` (pinned by `tests/test_fyq1150_gateway_stream_eof.py`); the clean EOF after a finish_reason chunk and the body with no data lines still end as a normal reply.

## Side-effect notes (not BREAKS of the byte rule)

- Path 1: a 45 s header timeout re-sends the full request to the next model. Owner question Q65.
- Path 6: a schema-invalid reply runs the whole model call again. Expected by ADR-0006; no change proposed.

## Verdict summary

FOLLOWS: 1 (side-effect risk), 3 (retry half). BREAKS: 2, 3 (clean-EOF half). NOT-STREAMED: 4, 5, 6, 7.
