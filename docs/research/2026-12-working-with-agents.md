# Working with agents: what Archeus does, and what it still has to do

22 December 2026. Sources: *Rethinking Claude Code best practices* (16 December 2026) and *Getting the most out of Opus 5.6* (21 December 2026), both on claude.dev/blog, read in full. The states below were checked in the code on commit `77dd6a91a`.

## The idea

A person used to steer an agent, approve its commands and check its work. In sessions that run for hours nobody is there to do it, so something else has to: the model, the harness or the environment. Archeus is the harness and part of the environment for the agents it starts, so each of these jobs needs an owner in Archeus.

| Phase | What replaces the person | Owner in Archeus |
| --- | --- | --- |
| Steering | The whole problem, a way to score it, limits. No steps, no capitals. | Planner, dispatch contract, worker brief |
| Approving | Fixed rules first, then a judgement, then the person | Policy engine, hook, step-up, attention |
| Checking | Checks the author cannot change, a fresh reviewer, rules that decide the merge | Verification, review, integration |
| Orchestrating | One coordinator, isolated tasks, a "done when" per task | Mission engine, execution manager, automations |

## Steering

**Broken: the worker does not get the contract.** The planner writes an objective, expected output, boundaries and acceptance criteria for every task (`core/domain/entities.py`, `Task`). Dispatch sends the mission objective, the task title and the hand-back format (`core/execution/manager.py`, the `prompt` built in the start path). The agent cannot see how it will be judged, and a retry does not say which check failed. Card fyq1678 sends the contract, the limits, the checks and the last failure.

**In order.** No prompt Archeus writes uses capitals for emphasis beyond the word "ONLY". The worker is asked for a result and not given a script.

**To change.** A project system prompt is passed with `--system-prompt-file`, which replaces the agent's own instructions, tuned for each model. It will be appended instead (owner Q428). The context audit flags two outdated habits in every file it counts: three or more words in capitals, and "think hard" (fyq1693). Folder tours and rules without a reason need a reader and are not detected.

## Approving

**In order.** Deny wins and is evaluated first. An emergency stop comes before everything. An unclassified action gets the strictest answer. The hook fails closed. Archeus uses fixed rules and a person, with no model as a judge; that is a deliberate difference from Claude Code's auto mode, and it stays.

**Missing: repeated refusals never reach the person.** A denied agent may keep trying until its budget is gone. After three refusals in a row, or twenty in one execution, it should stop and appear in Attention. Card fyq1680.

**Missing: old approvals pile up.** An ALLOW rule never expires by default, and each one skips every later question. Archeus will list the rules unused for 30 days and retire them in one action (owner Q430).

**Not there yet: a wall around the process.** Rules read the text of a command, not what it does once it runs. That needs the operating system, and is PV-20; all its switches are off. Until then nothing in the product may call an execution sandboxed. Claude Code has no sandbox on native Windows either, so PV-20 is worth more here than on other platforms.

## Checking

**In order.** Archeus runs the project's checks after the agent ends, and does not take the agent's word. A check that could not run is separate from one that failed. Attempts are limited. The reviewer works on a different resource from the author when one is free, and the author's statements are labelled as claims.

**A Stop hook is not needed for V1.** The guide uses one to send an agent back when its checks fail. Archeus does the same from outside, by verifying after the end and starting a new attempt, which cannot be skipped or edited by the agent. It only works if the new attempt knows what failed, which is part of fyq1678. PV-35 can stay parked until there is evidence that a check inside the session is cheaper.

**Missing: the author can edit the judge.** A worker may change the tests or the CI configuration that decide whether it passed. An edit to an existing test, CI or check configuration will be listed and confirmed by a person before the merge; new tests do not count (owner Q429, PV-34). A task that works in place is never merged, so it has no such gate: a change to these files there has to be refused or moved to a worktree.

**Broken: the reviewer does not see the code.** Review is where the meaning of an acceptance criterion is judged (`docs/architecture/p13-design-gate.md` §8.4), but the prompt holds file names, line counts and check results, and the reviewer has no tools (`core/verification/reviewer.py`, `prompt`). Passing tests and a plausible summary are enough to be accepted. It needs a bounded diff of the revision under review, and a person when that diff must be withheld.

**Broken: a new plan does not learn why the last one failed.** The replan input holds the name of the failed check and the review's verdict, without the details or the missing requirements that §14.4 promises (`core/planning/worker.py`, `_replan`).

**Missing: nobody checks the reviewer.** A finding sends work back without being verified. One check of each finding against the code, one round by default and a cap on minor remarks keep a review from going round in circles.

## Orchestrating

**In order.** The plan is proposed and waits for approval, unless a rule the person set already covers it. Tasks that touch the same files run one after the other. Each has its own branch and its own acceptance criteria. Work can start from a schedule or an event, with a loop guard. The model is chosen per role.

**In order: three workers per mission.** The default is 3 and each mission can set its own, from 1 to 10 (owner Q431, card fyq1692). An earlier version of this note said there was no limit; that was wrong.

**Broken: a task could start before the work it depends on was merged.** A dependency counted as done once verified, while the next task forks from the mission branch. Card fyq1684 waits for the merge.

**For the V2 assistant.** It should be the coordinator and nothing else: it takes a goal and its "done when", proposes the split, and reports what came back with the output of the checks. It should send back a report without evidence once, and never relay one agent's objection to another as a rule. Rules live in the project, not in messages.

## Order of work

| # | Change | Card | Schema change |
| --- | --- | --- | --- |
| 1 | The full contract and the last failure in the worker brief | fyq1678 | no |
| 2 | Refusal limit that reaches Attention | fyq1680 | no |
| 3 | A task waits for the merge of what it depends on | fyq1684 | no |
| 4 | Append the project system prompt | fyq1681 | no |
| 5 | Failure details and missing requirements in a new plan | fyq1687 | no |
| 6 | The reviewer sees the diff | fyq1685 | no |
| 7 | Edits to existing tests and check configuration need a person | fyq1688, PV-34 | no |
| 8 | List and retire unused ALLOW rules | next | to confirm |
| 9 | The limit of three workers as a setting | fyq1692 | no |
| 10 | One verification of review findings, capped rounds | needs a cost estimate | no |
| 11 | Isolation of the process | PV-20 | own plan |

## How this repository is worked on

The same rules apply to the agents that build Archeus.

- Each card states the goal, the reason, the limits and one command that decides: `py tools/check.py --base <commit>`. A run without a verdict is not a pass.
- CI had never run on the integration branch. Its first run failed in lint and in both web builds. A draft pull request now runs it on every push.
- The agent that writes the code runs on a stronger model than the ones that read and sort. A different one reviews.

## Not checked

Claims in the two articles about model quality were not tested here. The unattended cloud session described in the first one was not tried. The numbers 3 and 20 are Claude Code's; Archeus has no measurements of its own yet.
