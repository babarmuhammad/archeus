# Working with agents: what Archeus does, and what it still has to do

22 December 2026, second round added on 26 December. Sources of the first round: *Rethinking Claude Code best practices* (16 December 2026) and *Getting the most out of Opus 5.6* (21 December 2026), both on claude.dev/blog, read in full. The gaps were found in the code on commit `77dd6a91a`; "Built" means the change is in the code next to this note.

## The idea

A person used to steer an agent, approve its commands and check its work. In sessions that run for hours nobody is there to do it, so something else has to: the model, the harness or the environment. Archeus is the harness and part of the environment for the agents it starts, so each of these jobs needs an owner in Archeus.

| Phase | What replaces the person | Owner in Archeus |
| --- | --- | --- |
| Steering | The whole problem, a way to score it, limits. No steps, no capitals. | Planner, dispatch contract, worker brief |
| Approving | Fixed rules first, then a judgement, then the person | Policy engine, hook, step-up, attention |
| Checking | Checks the author cannot change, a fresh reviewer, rules that decide the merge | Verification, review, integration |
| Orchestrating | One coordinator, isolated tasks, a "done when" per task | Mission engine, execution manager, automations |

## Steering

**Built: the worker gets the whole contract.** Dispatch used to send the mission objective, the task title and the hand-back format, so the agent could not see how it would be judged and a retry did not say which check had failed. It now gets the expected output, boundaries, acceptance criteria, checks and the last failure (fyq1678).

**In order.** No prompt Archeus writes uses capitals for emphasis beyond the word "ONLY". The worker is asked for a result and not given a script.

**Built: the project system prompt is added, not swapped in.** It used to replace the agent's own instructions, which are tuned for each model (owner Q428, fyq1681). The context audit flags two outdated habits in every file it counts: three or more words in capitals, and "think hard" (fyq1693). Folder tours and rules without a reason need a reader and are not detected.

## Approving

**In order.** Deny wins and is evaluated first. An emergency stop comes before everything. An unclassified action gets the strictest answer. The hook fails closed. Archeus uses fixed rules and a person, with no model as a judge; that is a deliberate difference from Claude Code's auto mode, and it stays.

**Built: repeated refusals reach the person.** A denied agent could keep trying until its budget was gone. After three refusals in a row, or twenty in one execution, it stops and appears in Attention (fyq1680).

**Built: old approvals can be cleared.** An ALLOW rule never expires by default, and each one skips every later question. Archeus lists the rules unused for 30 days and retires them in one action; nothing is retired by itself (owner Q430, fyq1691).

**Not there yet: a wall around the process.** Rules read the text of a command, not what it does once it runs. That needs the operating system, and is PV-20; all its switches are off. Until then nothing in the product may call an execution sandboxed. Claude Code has no sandbox on native Windows either, so PV-20 is worth more here than on other platforms.

## Checking

**In order.** Archeus runs the project's checks after the agent ends, and does not take the agent's word. A check that could not run is separate from one that failed. Attempts are limited. The reviewer works on a different resource from the author when one is free, and the author's statements are labelled as claims.

**A Stop hook is not needed for V1.** The guide uses one to send an agent back when its checks fail. Archeus does the same from outside, by verifying after the end and starting a new attempt that is told what failed. The agent cannot skip or edit that. PV-35 can stay parked until there is evidence that a check inside the session is cheaper.

**Built: a person confirms edits to the judge.** A worker could change the tests or the CI configuration that decide whether it passed. A task whose checks pass now waits for a person when it edited or deleted an existing test, or changed CI or check configuration; new test files do not count. This holds in a worktree and in place, and a change that cannot be read asks too (owner Q429, fyq1688, PV-34). Not seen: a new `conftest.py` that git ignores, in a task that works in place.

**Built: the reviewer sees the code.** Review is where the meaning of an acceptance criterion is judged (`docs/architecture/p13-design-gate.md` §8.4), but the prompt held only file names, line counts and check results. It now carries a bounded diff of the revision under review (fyq1685). A review is no longer dropped or skipped when the mission changes under it (fyq1694).

**Built: a new plan learns why the last one failed.** It gets the details of the failed check and the missing requirements that §14.4 promises (fyq1687). A reviewer's objection is passed on as a claim and never as a rule (fyq1686).

**Built: a reviewer's objection is checked before it sends work back.** A second call reads the same change and the objections; one that it does not confirm is dropped and recorded with the reason, and one it did not answer is kept (owner Q433 and Q449, `archeus/core/verification/reviewer.py`). An earlier version of this note called this missing; that was out of date. How often reviewer and check are right has not been measured.

## Orchestrating

**In order.** The plan is proposed and waits for approval, unless a rule the person set already covers it. Tasks that touch the same files run one after the other. Each has its own branch and its own acceptance criteria. Work can start from a schedule or an event, with a loop guard. The model is chosen per role.

**In order: three workers per mission.** The default is 3 and each mission can set its own, from 1 to 10 (owner Q431, card fyq1692). An earlier version of this note said there was no limit; that was wrong.

**Built: a task waits for the work it depends on.** A dependency counted as done once verified, while the next task forks from the mission branch. It now waits for the merge (fyq1684).

**For the V2 assistant.** It should be the coordinator and nothing else: it takes a goal and its "done when", proposes the split, and reports what came back with the output of the checks. It should send back a report without evidence once, and never relay one agent's objection to another as a rule. Rules live in the project, not in messages.

## Order of work

None of the built changes needed a new database schema.

| # | Change | Card | State |
| --- | --- | --- | --- |
| 1 | The full contract and the last failure in the worker brief | fyq1678 | built |
| 2 | Refusal limit that reaches Attention | fyq1680 | built |
| 3 | A task waits for the merge of what it depends on | fyq1684 | built |
| 4 | Append the project system prompt | fyq1681 | built |
| 5 | Failure details and missing requirements in a new plan | fyq1687 | built |
| 6 | The reviewer sees the diff | fyq1685 | built |
| 7 | Edits to existing tests and check configuration need a person | fyq1688, PV-34 | built |
| 8 | List and retire unused ALLOW rules | fyq1691 | built |
| 9 | The limit of three workers as a setting | fyq1692 | built |
| 10 | One verification of review findings | Q433, Q449 | built |
| 11 | Isolation of the process | PV-20 | own plan |

## Second round, 26 December 2026

Six areas were compared with vendor documentation, engineering posts and papers from 2025 and 2026, then the claims about our code were looked up. Vendor pages mostly carry no date, so they show what was published on the day they were read.

**In line with current practice.** Written hand-overs into a fresh session. Few workers, one coordinator, no two tasks on the same files at once. A limited number of attempts. A fresh reviewer whose objections are checked. Memory that is off by default and holds only confirmed items. Rules with "deny" first, approvals bound to the exact action, and a hook that answers before the harness's own time limit, because a timed-out hook does not block. One configuration folder per account.

**Different on purpose.** No model decides what is allowed: Anthropic reports that its own classifier misses 17 % of overeager actions. No vector store: a 2026 comparison found word search level with it on code once the query is expanded, and we have no count of our own misses. No scheduled cloud tasks for work that needs local files.

**Out of date or wrong here.**

| Finding | State |
| --- | --- |
| Claude Code's models declared no context window, so the hand-off at 0.75 never started for them; only the signal before compaction did | fixed with this note |
| A mission's executions did not switch off the harness's own automatic memory, which Archeus neither shows nor reviews; Archeus's own model calls did | fixed with this note |
| A limit is recognised by the text of the error. Claude Code now also reports it as a field with the time it ends | open, small |
| `AGENTS.md` is not listed among the instruction files, although Claude Code reads it when a project has no `CLAUDE.md` | open, small |
| The adapter offers effort levels up to `high`; newer models also accept `xhigh` and `max` | open, small |

**Missing.**

- A choice between an existing session, a new one and an automatic decision: ADR-0055, decided, not built.
- A lesson confirms itself when two missions report it, with no person involved. Both reports are a model's words, and 2026 papers on poisoned memory describe how such an item reaches later work. The owner keeps it automatic (Q516); lessons reach agents only in projects that switched memory on.
- No measure of how often a person approves without reading. Anthropic saw 93 % of requests accepted.
- No rule against one task that reads untrusted content, holds private data and can send data out. The isolation work removes the network by default and covers much of it.
- No measure of the reviewer against defects planted on purpose.
- A test that the policy hook still runs with each new version of the harness. A mode announced as the future default for `claude -p` ignores hooks passed the way Archeus passes them.

**Terms of the providers.** The answer ADR-0021 asks for belongs to each installation: the person who runs Archeus gives it, per harness. Anthropic's page allows a person to sign in to the unmodified program with their own subscription and documents one folder per account; it says that plan limits assume ordinary, individual use. No page that was read covers a local program that starts it unattended, or moving to another account when a limit is reached. OpenAI's terms forbid getting around rate limits and its documentation recommends an API key for automation. Archeus treats an unanswered question as a refusal.

## How this repository is worked on

The same rules apply to the agents that build Archeus.

- Each card states the goal, the reason, the limits and one command that decides: `py tools/check.py --base <commit>`. A run without a verdict is not a pass.
- CI had never run on the integration branch. Its first run failed in lint and in both web builds. A draft pull request now runs it on every push.
- The agent that writes the code runs on a stronger model than the ones that read and sort. A different one reviews.

## Not checked

Claims in the two articles about model quality were not tested here. The unattended cloud session described in the first one was not tried. The numbers 3 and 20 are Claude Code's; Archeus has no measurements of its own yet.
