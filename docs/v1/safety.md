---
description: >-
  Approvals, policy rules, the emergency stop and the PIN in Archeus V1, and
  what these do not protect against.
---

# Approvals and safety rules

Rules decide what an agent may do without asking you. Where the rules say ask,
you get an approval. Read [what this does not protect
against](#what-this-does-not-protect-against) before you rely on them.

This guide is for Archeus V1, which is separate from the released Archeus app.

## Approvals

| Asked about | When |
|---|---|
| Start | Before a mission starts, where your profile or its origin needs it. |
| Plan | When the plan contains something that is not allowed outright or costs more than the automatic limit. With the standard profile, always for a mission from a chat message or a promoted idea. |
| Task | Again when a task is about to run, if it is no longer covered. |
| One action | While an agent is working. |
| A fallback account | When work can only run on an account that is past its ceiling and set to "ask me first". |

The card shows the task, the action class, the target and what the policy
decided. Under the target it shows the exact command, branch, environment, diff
hash and paths where there are any. It also shows why it asks, what happens if
you approve or reject, when it expires and what it covers.

Your answer is tied to exactly what the card shows. If the plan or the rules
change first, the approval is replaced and you are asked again. Something the
rules deny cannot be approved.

| It covers | Meaning |
|---|---|
| single-use | This one action, once. |
| this exact command, for this mission | A shell command Archeus cannot vet. See below. |
| task-lifetime | This task of this plan version. |
| plan-lifetime | This plan version. |

Buttons are **Approve** (or **Approve plan**), **Reject** and, for a plan,
**Request changes**. A decided approval cannot be changed.

| If you reject | What happens |
|---|---|
| A plan | The mission is cancelled. |
| A task | The task stays blocked until you cancel it. |
| One action | The action is refused. |
| A start | With the careful profile the mission is cancelled. Otherwise it stays unstarted. |
| A fallback account | The task is blocked. |

An unanswered approval expires: 2 hours for one action, 24 hours for the rest.
An approved action must also be used within its 2 hours.

From the command line:

```
archeus approve
archeus approve <id>
archeus approve <id> allow|deny --hash <hash> [--note "..."]
```

Approvals that need a PIN cannot be answered from the command line.

Approving never creates a rule. It answers this one question, and for a plain
shell command the same question again in the same mission (below).

## Shell commands Archeus cannot vet

Archeus cannot yet tell which shell commands are safe to run on their own. So a
shell command that your rules allow is not run silently: you get an approval
that shows the exact command, and the agent waits. Waiting does not count as
one of the task's attempts.

For a plain command, such as a test run, the card says it covers **this exact
command, for this mission**. After you approve it, the same command run from the
same folder is not asked about again in this mission, in any of its tasks. It
is asked again when anything differs: one character of the command, the folder,
the shell, the mission, your rules, or a file the command runs. If you later reject the same command, the
yes ends. A yes never becomes a rule.

The files are those that the command names (`build.py` in `python build.py`) and
the one its program takes its orders from (`package.json` for `npm`, the Makefile
for `make`). Files that those files load in turn are not checked: after a change
to one of them the same command still runs without a question.

These are asked every time, and the card says **single-use**: commands that
delete, push, commit, deploy, publish or install; commands for another machine,
a cloud service or a database (such as `gh`, `docker` or `psql`) and network
tools and package runners (such as `nc` or `npx`); PowerShell commands;
commands that name a URL or somewhere outside the folder, or use a wildcard such
as `*`; commands that only
read or copy files; commands that chain or
redirect, or pass code to a shell or an interpreter; commands one of your rules
asks about by itself (with the **careful** profile, every command); and any call
that changes how the command runs, such as running it in the background.

## Profiles

Choose your default under **Control → Autonomy**: **Use careful**, **Use
standard** or **Use autonomous**. The default is standard.

| Action class | careful | standard | autonomous |
|---|---|---|---|
| `read`, `web` | allow | allow | allow |
| `mission.start` | ask | allow | allow |
| `write_repo`, `exec` | ask | allow inside the task's folder | allow inside the task's folder |
| `git_commit` | ask | allow on `archeus/*` branches | allow on `archeus/*` branches |
| `git_push` | ask | ask | allow on `archeus/*` branches |
| `deploy`, `external_comm`, `destructive`, `spend`, `personal_data`, `install`, `credential` | ask | ask | ask |

Outside the stated folder or branch, the answer is ask. Two rules are always
there, whatever you choose: a destructive action in `prod` is denied, and a
deploy to `prod` asks. A recursive or forced delete counts as destructive.

## When several rules match

A decision is one of **allow**, **allow within a boundary**, **ask** and
**deny**, from most to least permissive.

1. If the emergency stop is on, everything is denied.
2. If no rule covers the action, it is denied.
3. The most specific level wins. From least to most specific: global, user,
   workspace, project, mission, task. At the same level your own rule beats the
   profile's.
4. If several rules tie at that level, the strictest wins.
5. A locked rule always counts, whatever its level, and the strictest answer is
   taken. Every deny rule is locked.
6. Outside the boundary of an "allow within a boundary" rule, the answer is ask,
   or deny if the rule says so.

While an agent is working, a kind of action its task did not declare asks.

If the rules refuse an agent 3 times in a row, or 20 times in one run, the
mission is paused and shows under Attention.

## Your rules

**Control → Autonomy** lists your rules with their level, action class and
decision, and **Retire** removes one. A rule is never edited.

To add one, use **Add a rule** in the same place (in the terminal client, **N**
and then **V**). Choose what it applies to (everything you run, one project or
one mission), the action class and the decision: ask, deny, allow, or allow
within a limit on branches, files, hosts or environments. It can have an expiry
date. Press **Simulate** to see what the policy would answer with the rule, then
**Save rule**. A deny is locked: a more specific rule cannot undo it. An allow
lets agents act without asking you. A rule for a project that has no mission yet
cannot be tried; the screen says so before you save it. A rule for a single task
cannot be added from the screen. There is no command line command.

### Trying a question before you rely on a rule

Under **What would happen if…** pick an **Action class**, type a **Target** if
you want, and press **Simulate**. You see "The policy would decide …" with the
reason. Nothing is done.

This tests the rules you have now; **Add a rule** tests one before it is saved.
In the terminal client, **W** is Simulate.

### Rules not used for 30 days

**Not used for 30 days** lists your own allow rules that matched nothing in 30
days, with the date each was last used. A rule that was never used counts from
the day it was made. **Retire all** removes the ones shown; one used in the
meantime is skipped. In the terminal client, **T** retires one and **R** retires
all.

## Emergency stop

The emergency stop kills every running agent and refuses new work until you
re-arm.

| Where | How |
|---|---|
| Command line | `archeus estop` |
| App | **Control → About → Emergency stop** |
| Tray icon | **Emergency stop** |
| Terminal client | **E** on the About screen |

`archeus estop` also works when Core is not running: it kills the agents Core
had recorded and does not start Core. Core then starts disarmed.

Missions that had running work become Blocked, and each is listed under
**Attention** as "Stopped by the emergency stop".

To go on:

1. Press **Re-arm** under **Control → About** (or **R** in the terminal client).
   There is no command to re-arm.
2. Open each blocked mission and press **Resume**.

## Pairing a device and the PIN

Start pairing with `archeus pair`, or **Control → Clients → Pair a client →
Start pairing**. The code works once, for 120 seconds. Reaching the computer
from another device needs Core to be started with `--remote-host`.

On the new device you can set a PIN of 6 to 12 digits. A code that gives admin
rights requires one. Otherwise it is optional, but without it the device cannot
do what needs a PIN:

- approve a deploy or a destructive action,
- cancel a mission or a task,
- re-arm after an emergency stop,
- with admin rights, anything that loosens protection: see
  [Phones and other computers](devices.md#the-pin).

The computer running Archeus needs no PIN. After 5 wrong PINs in a row, that
device cannot use its PIN for 15 minutes, and the wait doubles each time it
happens again. To change a PIN, revoke the device and pair it again.

See your devices with `archeus devices`, and remove one with
`archeus devices revoke <id>` or **Revoke** under **Control → Clients**.

## What this does not protect against

Archeus V1 does **not** confine agents at the operating system level. The
isolation work is not switched on.

- An agent runs as your user. A program it runs can read what you can read,
  including SSH keys, git credentials, provider logins and other projects.
- It can also reach Archeus's own data and local access token.
- Network access is not blocked.
- Your project's test and build commands run as your user, on code an agent
  wrote. So does the git that Archeus runs on that repository.
- A program running as you that reads the local access token can act as you:
  approve, re-arm and change rules.
- Rules are checked when the agent asks to use a tool. What an approved command
  then does is not checked step by step.
- Rules apply to the agents Archeus V1 runs for a mission. They do not govern
  sessions you start yourself, or the terminal that **Resume** or **Hand off**
  opens.
- Hiding secrets in logs and output is best effort.

Do not give a mission work you would not run yourself on this computer. For
untrusted code, use a separate machine or virtual machine that holds nothing
you care about.
