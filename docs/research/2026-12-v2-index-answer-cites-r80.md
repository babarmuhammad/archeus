# V2 owner decisions index: owner-answer cite check (r80)

Scope: every cite to the owner answer files in `2026-12-v2-owner-decisions-index.md`
(`owner-answers-rNN.md:LINE`, and the bare form `rNN:LINE` used in the same index).
Checked against the files `.collab/runs/owner-answers-r51.md`, `r52.md`, `r59.md`,
`r60.md` (read only). Base: HEAD 6cd35498.

## Method

1. Read form. Both forms are read as a file line number. Evidence: the cited line
   holds the answer the row names for every row checked (for example `r59:43` is
   the "V2 first ten" line that holds XR-4 "placement A" and XR-9 "uniform gate
   (a)"; `r59:66` holds the PV-26 / PV-27 acceptances). The item-number reading
   was checked too: the files number their items, and for the one cite where the
   two readings differ (`r52:183`) the item-number reading also fails (see MOVED).
2. Per cite: the cited line was opened and compared with the answer the row claims.
   Status HOLDS (the line has the answer), MOVED (the answer is at another line;
   fixed in the index with "(was :N)"), GONE (no line has the answer, or the file
   is absent; left unchanged, listed here).
3. Rows whose own note says the cite does not cover the claim were marked GONE.
4. Lines were checked once each (25 distinct file:line pairs); per-row claims were
   read for every row that cites a line whose topic was not obviously the same.

## Counts

- Cite tokens in the index (HEAD): 263 (explicit form 84, bare form 179).
- Distinct file:line pairs: 25 (r59: 16, r52: 6, r51: 1, r60: 1, r64: 1).
- HOLDS: 258 tokens.
- MOVED: 2 tokens (2 rows).
- GONE: 3 tokens (3 rows).

## MOVED (fixed in the index)

| Row | Claim | Cited | Right line | Note |
|---|---|---|---|---|
| Consistency list item 6 (index line 894, CONFLICT on origin enforcement) | origin enforcement: do not turn it on now | `owner-answers-r52.md:183` (bare `r52:183`) | `owner-answers-r52.md:80` (item 200a) | Line 183 is item 234 (`_limits` timeout). Item 183 (origin-attestation saturation) is at line 99. Neither reading gives the enforcement answer. Fixed: `r52:80` (later) ... (was :183). |
| PV17R-Q5 (2.30) | origin enforcement, "do not turn it on now" | `r52:80` and `r52:183` | `r52:80` | Duplicate cite removed; `r52:80` already held. Fixed as "r52:80 (..., was :183)". |

## GONE (left unchanged)

| Row | Claim | Cited | Why |
|---|---|---|---|
| V2-XR2 (2.1) | browser word (row status "open") | `r52:413` | Line 413 is the Windows backend answer. The row's own note says it does not cover the browser word. No answer found. |
| PV20-ID (2.10) | identity of PV-20 | `r52:413` | Line 413 is the Windows backend answer, not identity. The row's own note says so. No answer found. |
| PV21R-Q1 (ADR-0050 amendment) | index gap source | `r64:44` | `owner-answers-r64.md` does not exist in `.collab/runs`. The row's source line also cites an index gap, not an answer. |

## Notes (cite holds, but the row needs attention; not changed)

- PV14R-Q1 to Q7 (2.30) cites `r59:53`, which holds the answers for Q2, Q3, Q4, Q6
  and Q7 only. Q1 and Q5 have no answer on that line.
- SEAM-Q7 (2.8) cites `r59:6`; the row says UNCLEAR "same as ADR53-Q3". The cite
  holds (defer, probe P6 first) but the answer does not settle the row.
- The brief's example form `owner-answers-r52.md:183` does not occur in the index;
  the index uses the bare form `r52:183` (two rows).
- Explicit `owner-answers-r59.md:45` item 8 (PyQt6) is cited by row PV16R-Q3 and
  the `45 item 8` row; both hold. The `r52:430` cites for PySide6 install hold.

## Files changed

- `docs/research/2026-12-v2-owner-decisions-index.md`: two rows, MOVED fixes only.
- `docs/research/2026-12-v2-index-answer-cites-r80.md`: this note.
