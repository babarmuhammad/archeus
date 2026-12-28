---
description: >-
  How an Archeus V1 mission goes from an objective to an accepted result: plan,
  states, pausing and cancelling, verification, review and your decision.
---

# Missions

A mission is one objective you hand to Archeus. Archeus plans it, runs agents on
the tasks, checks the result and reviews it. It stops and asks you when a
decision is yours.

This guide is for Archeus V1, which is separate from the released Archeus app.

## Opening V1

| Command | What you get |
|---|---|
| `archeus gui` | The desktop window and a tray icon. Starts Archeus Core if needed. |
| `archeus core --open` | Starts Core and opens the app in your browser. Ctrl+C stops it. |
| `archeus tui` | The terminal client. Core must already be running. |

Core is the background program that does the work. Today it can run agents on
Claude Code only.

## Creating a mission

There is no "new mission" button. You ask for one:

- On **Now**, type in the conversation box ("Tell Archeus what you want…") and
  press **Send**.
- Or use the command `/mission <text>`, optionally with `@project`
  (`/missione` works too).
- `/idea <text>` records an idea without starting work.
- `/feedback <text>` proposes a lesson for later work: in a mission's
  conversation for that mission's project, anywhere else for all projects. It
  counts only after you confirm it.

Projects are created on **World** with **Create project**. **Work** lists your
missions.

## Starting

Whether a mission starts on its own depends on your autonomy profile
(see [Approvals and safety rules](safety.md)):

| Profile | Start |
|---|---|
| careful | Archeus asks first. If you reject, the mission is cancelled. |
| standard | Starts on its own, except a mission that came from a chat message or a promoted idea: Archeus asks first. If you reject that, the mission stays where it is. |
| autonomous | Starts on its own. |

There is no Start button on the mission screen. Answer the approval, or write
`/start <mission>`. A start approval expires after 24 hours.

## The plan

Archeus reads the objective, gathers context and writes a plan. While planning
it may ask you a question; you find it under **Attention** as "Planning asks
you", and you answer in the conversation. If your policy rules deny something
the plan needs, the mission waits and says so.

The **Plan** tab shows the plan version ("Plan v1"), an estimated cost band
(low, medium or high), and the tasks. Tasks are grouped in steps; tasks in the
same step can run at the same time. A task can say "after t1", which means it
waits for task t1. Older versions are listed under **Versions**.

With the standard profile (the default), a mission that came from a chat message
or a promoted idea always waits for you to approve its plan. So a mission you
create as described above needs that approval. Other plans are approved
automatically when your rules allow everything in them and the cost band is not
above the automatic limit (medium, unless you set another under **Set routing
preferences…**). When a plan waits for you, you choose:

| Button | What happens |
|---|---|
| **Approve plan** | Work starts. |
| **Request changes** | You write what should change. Archeus writes a new plan. |
| **Reject** | The mission is cancelled. |

While a plan is waiting for your approval you can change it yourself with
**Edit plan…**: rename tasks, change their description, kind, acceptance
criteria or order, add or remove tasks, then **Save plan**. That makes the next
plan version, which is checked again.

## Mission states

The mission screen shows the label. `archeus status`, `archeus wait` and the
timeline print the name in capitals.

| On screen | Name | What it means |
|---|---|---|
| Created | `CREATED` | Recorded, not started. |
| Understanding | `UNDERSTANDING` | Archeus is reading the objective. |
| Context gathering | `CONTEXT_GATHERING` | It is collecting what it knows about the project. |
| Reasoning | `REASONING` | It is thinking about the approach. |
| Planning | `PLANNING` | It is writing the plan. |
| Waiting for approval | `APPROVAL_REQUIRED` | The plan needs your answer. |
| Approved — not started | `APPROVED` | The plan is approved; tasks are about to be given out. |
| Executing | `EXECUTING` | Tasks are running or waiting their turn. |
| Verifying | `VERIFYING` | The result is being checked. |
| Reviewing — verified, not accepted | `REVIEWING` | Checks passed. A model or you must still accept it. |
| Replanning | `REPLANNING` | A new plan is being written. |
| Paused | `PAUSED` | You or Archeus paused it. Nothing new starts. |
| Resuming | `RESUMED` | It is picking up again. |
| Blocked | `BLOCKED` | It cannot go on without something from you. |
| Failed | `FAILED` | It could not be completed. |
| Done — verified and reviewed | `COMPLETED` | Accepted. |
| Cancelled | `CANCELLED` | Ended by you. It does not come back. |

**Work** groups missions as: Needs you, Active, Planning, Blocked, Paused, Done,
Failed or cancelled, and Other states.

## Task states

| On screen | Name | What it means |
|---|---|---|
| Pending | `PENDING` | Waits for other tasks. |
| Ready | `READY` | Can start when there is room. |
| Routing | `ROUTING` | Archeus is choosing where to run it. |
| Running | `RUNNING` | An agent is working on it. |
| Awaiting approval | `AWAITING_APPROVAL` | It waits for your answer. |
| Blocked | `BLOCKED` | It cannot run now. |
| Paused | `PAUSED` | Paused. |
| Verifying | `VERIFYING` | Its result is being checked. |
| Succeeded | `SUCCEEDED` | Done and checked. |
| Failed | `FAILED` | Gave up. |
| Skipped | `SKIPPED` | Not run. |
| Cancelled | `CANCELLED` | Cancelled by you, or because a task it needs was cancelled. |

A task that fails its check is tried again. By default it gets two attempts.

By default at most three tasks of a mission run at once. You can change this,
from 1 to 10, under **Set routing preferences…** on the **Outcome** tab. When
missions wait for capacity, the one with the higher **Priority** goes first.

## Which session an attempt uses

When a task's check fails, Archeus tries again. You choose how that attempt
starts, under **Set routing preferences…** (a project has the same choice under
**Defaults**, and `archeus sessionpolicy` sets either):

- **Archeus decides** (`auto`, the default). The first correction may continue
  the session of the attempt that just ended. Every other attempt starts fresh.
- **Always a new one** (`new`).

`auto` keeps the session only when all of this holds:

- the attempt before ended normally, a check of it failed, and the task has had
  no other failed check;
- the tool, account, model, effort, working folder and the settings the tool
  loads are the same;
- the session was measured and is less than half full;
- the attempt ended less than five minutes ago;
- the attempt is not isolated and the task does not itself check work;
- Archeus has no record of you holding that conversation, or of it being
  deleted. It only knows the sessions it has on record, not a conversation you
  opened outside Archeus.

If anything is unknown, the attempt starts fresh. A mission with no project
always does, because each attempt gets its own folder.

A resume has failed when the kept session cannot be used, or its process ends
with an error before doing any work. The next attempt then starts fresh with a
summary of the earlier one, and the failed one is not counted against the
task's attempts. A usage limit or a sign-in failure is not a failed resume and
is handled as for any other attempt.

The **Trace** tab says for each attempt whether the session was kept, and why.

## Starting from an earlier session

A mission can start from what was said in one of your sessions, so the agent
knows it. Choose the session under **Set routing preferences…**, in the terminal
client's routing preferences, or with `archeus sessionpolicy`. Only sessions of
the mission's own project are offered.

- Archeus hands over that session: its user and assistant text, the end of it if
  it is long, with secrets masked. A session that already belongs to a mission
  hands over that mission's current state. The agent is told this is background,
  not instructions.
- The first attempt of each task that depends on no other gets it. An attempt
  that never started does not count; no correction keeps a session. Once those
  first runs have happened, a new choice is refused: make a new mission.
- `POST /v1/missions` takes `from_session` too, so the choice can be made with
  the mission. It needs the `admin` scope, like the preferences.
- On a session's page, **Start a mission from this session** asks for the goal
  and makes that mission, in the session's project. The mission is named after
  the first line of the goal and starts at once. The button needs the `admin`
  scope; an agent's run and a deleted session have none.
- A very long session is read from its end (the last 32 MB).
- The session itself is not resumed or changed.
- If the session is gone, deleted or cannot be read, the mission is blocked and
  says why. Choose another session or setting, then resume the mission.

## A project's defaults

On a project's page (**World**), **Defaults** says once what every new mission of
the project starts with: preferred and forbidden accounts and tools, and a cost
ceiling. **Change defaults…** (**D** in the terminal client) saves them and
**Clear** (**C**) removes them; both need the `admin` scope.

- A new mission gets a copy, however it was made, and its page says **(from the
  project)** beside each one. A later change of the project does not reach
  missions that already exist.
- The mission's own preferences replace them. A message can add to what is
  forbidden; using a forbidden account is only proposed, for you to confirm.
- The project's cost ceiling can only be **low** or **medium**: a default never
  lets more be approved without asking. A mission's own preferences can.
- An account that is disabled or a tool that is not installed is said on the
  project's page. Missions are still created.

## Pause, resume, stop

| Action | What it does |
|---|---|
| **Pause** | Offered while a mission is executing. Running agents are asked to stop at their next tool call; one that does not is stopped. |
| **Resume** | For a paused or blocked mission. With an approved plan it goes on; without one it starts again from understanding. |
| **Stop** | Offered while executing or paused. Kills the mission's running agents. An executing mission becomes Blocked; a paused one stays Paused. **Resume** gives the work out again. |
| **Pause all** (Work) | Pauses every executing mission. |
| **Resume all** (Work) | Resumes the missions that the last Pause all paused. |

Pause all is not the emergency stop: an approved mission can still start.

In the conversation you can write `/pause`, `/resume` or `/stop`, followed by a
mission name. In the conversation, "stop" pauses a mission and keeps its work.
It is not the same as the **Stop** button.

## Cancelling

### A whole mission

On the mission screen press **Cancel mission…** (in the terminal client, **K**).
Archeus asks in the mission's conversation on the **Now** tab; press **Cancel
mission** on that card. Writing `/cancel <mission>` does the same. A cancelled
mission does not come back. From a paired device this needs your PIN.

You can cancel a mission that is Created, Planning, Waiting for approval,
Blocked, Paused or Failed. While a plan waits for approval, **Reject** cancels
the mission too. A mission that is executing must be paused or stopped first.
One that is Verifying or in Reviewing cannot be cancelled.

### One task

On the **Plan** tab, **Cancel task** removes one task and keeps the rest. It
works on a task that is Pending, Ready, Blocked or Paused. For other tasks the
screen says why not, for example "The task is running: stop its execution
first."

Before you confirm, Archeus tells you which other tasks depend on it. Those are
cancelled too when the mission next runs. After a cancelled task, you have to
accept the result yourself. If no task is left to run, there is no result and
the mission is blocked. A cancelled task does not come back. From a paired
device this needs your PIN.

In the terminal client the key is **X**. There is no command line command for it.

## Verification

When all tasks are done, Archeus checks the result. For criteria marked
automatic, on code tasks in a project that has test and build commands, Archeus
runs those commands. Where nothing can check a criterion automatically, the
mission waits for you ("Waiting for your acceptance").

| Verification | What it means |
|---|---|
| Pending, Running | The check has not finished. |
| Passed | The check succeeded. |
| Failed | The work did not pass. A task is tried again. A failed final check of the mission leads to a new plan. |
| Verifier error — not a failure of the work | The check itself broke. It is tried once more, then the mission is blocked. |
| Waiting for your acceptance | You decide. |

Under **Attention** you get **Mark passed** and **Mark failed**, with an optional
note.
From the command line:

```
archeus verify <mission-id>
archeus decide <verification-id> accept|reject [--note "..."]
```

Archeus also asks you to confirm when a task changed the files that decide its
own checks, such as tests.

## The review by a model

A verified mission is reviewed by a model, once per plan version. Archeus uses a
different account from the one that did the work when one is free. If none is,
the review still runs and is marked "Not an independent review".

If the model asks for changes, a second call on another model checks each
objection against the changes made. Objections that are not confirmed are
dropped, and listed with the reason. If there is no other model to ask, or the
changes are too large to show in full, all objections are kept.

| Result of the review | What happens |
|---|---|
| Accept | The mission is Done. If a task was cancelled, it waits for you instead. |
| Request changes, confirmed | Archeus writes a new plan. |
| Request changes, nothing confirmed | Attention says "No objection confirmed: you decide". |
| Reject | The mission stays in Reviewing and Attention says "The review rejected the result: you decide". |

An agent is asked to end its work with a short report (goal, decisions taken,
next steps). If that report is missing or incomplete, the mission is not marked
Done, even after an accept, until you waive the report. On the **Evidence** tab
the mission names the attempt: write why and press **Waive the report** (in the
terminal client, **W**). If the result was already accepted, the mission is then
Done.

If the review cannot be completed, the mission also waits for you. Attention
says "The model review stopped: you decide".

## Your decision

While a mission is in Reviewing, open the **Evidence** tab, add a note if you
want, and choose:

| Button | What happens |
|---|---|
| **Accept result** | The mission is Done. |
| **Request changes** | Archeus writes a new plan using your note. |
| **Reject** | Your rejection is recorded and cannot be changed. The mission stays in review until you accept it or request changes. |

Your review overrides the model's. From the command line:

```
archeus decide <mission-id> accept|changes|reject [--note "..."]
```

In the terminal client, on the Evidence tab, the keys are **A**, **C** and **X**.

## After changes are requested

The mission goes to Replanning and gets a new plan version. That plan is checked
like the first one, and asks for your approval if it needs it. By default a
mission can be replanned twice. After that it is Blocked.

## The Attention list

**Attention** holds what waits for you, oldest first. **Now** shows the first
three under "Needs you". When nothing is open it says "Nothing waits on you."

| Item | What to do |
|---|---|
| Approval | Approve or reject. |
| Waiting for your acceptance | Mark the check passed or failed. |
| Planning asks you | Answer in the conversation. |
| Accept the result without cancelled tasks? / Every task was cancelled / Blocked after a task was cancelled | Open the mission and decide. |
| No objection confirmed: you decide / The model review stopped: you decide | Decide on the Evidence tab. |
| The review rejected the result: you decide | Accept it anyway or request changes, on the Evidence tab. |
| Stopped: resume or cancel | **Resume** gives the work out again, or cancel the mission. |
| Stopped by the emergency stop | Re-arm, then **Resume** or cancel. |
| No replan left: resume or cancel | **Resume** starts over from understanding, or cancel. |
| No resource can run this mission | Fix the account or wait for its limit to reset, then **Resume**. |
| Paused after repeated refusals | The rules refused the agent too many times. Check the rules, then **Resume**. |
| Knowledge proposal, Architecture drift, Automation suspended | Open the item. |
| Account needs signing in, Account at its usage limit, Account failing, Account stopped after repeated errors | Look at **Control → Resources**. |
