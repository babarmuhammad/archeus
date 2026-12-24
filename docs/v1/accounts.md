---
description: >-
  Accounts and usage in Archeus V1: add an account, read its state, see which
  account a task gets, what happens at a limit, and what the usage figures mean.
---

# Accounts and usage

An account is one AI login that Archeus may use. It is a login that Claude Code
(or pi) already has on this computer. Archeus never asks for your password.

This guide is for Archeus V1, which is separate from the released Archeus app.
For the released app, see [Multiple accounts](../accounts.md).

## Where to find it

- **In the app:** open **Control**, then **Resources**.
- **In the terminal app:** press `4`, then `Tab` to **Resources**.

## Can Archeus use a tool?

**Can Archeus use it?**, on **Control → Resources** (**Resources** in the
terminal app), gives one answer for each tool: Claude Code,
Codex and pi.

| Answer | Meaning |
|---|---|
| Ready | Archeus can use it now. |
| Usable with limits | Part of it works, for example it opens sessions but gets no mission. |
| Not usable | Something is missing. |
| Not known | Something could not be read, so Archeus does not say it works. |

Under the answer are the reason, one next step, the program names Archeus looks
for, what it can do with the tool and the tool's accounts. The version and update
state are the ones **Control → About** lists. Nothing is checked on the internet
until you press **Check for updates** there, and until then it says **not checked
yet**. The answer does not ask your provider whether a sign-in still works, and
limits and budgets are applied when work is given out, not here. Archeus installs
and signs in to nothing from this list.

## Update a tool

When a newer version of Claude Code is known, the list offers **Update** (in the
terminal app, `U` on the tool's line) on the computer running Archeus. Archeus has
no release list for Codex or pi, so for an installed one it offers **Run its
updater** instead, and says that the tool's own updater tells you whether there
is a newer version (`codex update`, `pi update`). It asks
first and says the command. When missions are running on that tool, it also says
how many sessions of how many missions: they may be interrupted, or keep the old
version until they are started again. Sessions you opened in a terminal are not
counted, because Archeus cannot see whether they still run. Then one terminal
window opens there and runs that command, for you to read and answer:
`claude update`, or `npm install -g @anthropic-ai/claude-code@latest` (or
`@stable`) when npm installed Claude Code.
Archeus does not read or answer what the window says. Close the window when it is
done, then press **Check for updates**, which reads the installed version again.

The window gets only what **Sign in** (below) hands a window of Core's
environment, and no account folder. A second press while it is likely open opens
no second one.

Archeus does not install a missing tool; the list names the programs it looks
for. It does not update itself this way either.

## Add an account

You can add an account only on the computer running Core.

- **In the app:** under **Accounts**, choose the **Harness** (the CLI the account
  belongs to), give a **Name for this account**, choose **How it logs in**, and
  press **Add account**. When you already have one, open **Add another
  account…** first.
- **In the terminal app:** press `A`.

**Login folder** is the full path of the folder that holds the login. For Claude
Code, leave it empty to use the login Claude Code already has. A second account
needs its own folder. pi always needs its folder.

For Claude Code, Archeus can only check a subscription sign-in.

Mission work runs on Claude Code. A pi account is used only for Archeus's own
AI calls, such as reading your messages.

There is no command that adds an account.

## Sign in

On the computer running Core, press **Sign in** beside an account (in the
terminal app, `G`). Archeus opens a terminal window there with the tool's own
sign-in for that account's folder, or for the tool's default login when the
account has no folder of its own. If no window appears, your system did not let
Archeus open one. In Claude Code, type `/login`, sign in, then exit. Codex runs
`codex login`, and pi asks when it starts. When you are done, press **Check
login again** where the account shows it.

Archeus never sees, reads or stores your password, code or token. Of Core's
environment the window gets only what a terminal and a browser sign-in need
(such as `PATH`, your home and temporary folders, the display, and your choice
of browser or of Git Bash), the account's folder variable, and your proxy and
certificate settings (`HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY`, `ALL_PROXY`,
`NODE_EXTRA_CA_CERTS`, `SSL_CERT_FILE`, `SSL_CERT_DIR`, `CODEX_CA_CERTIFICATE`).
A proxy address that holds a password goes along with them. Nothing else of it
is handed over.

On macOS, Terminal starts your own shell, so the window has what your shell
profile sets, not what Core was started with. Archeus removes only the tools' own
key variables there (such as `ANTHROPIC_API_KEY` and `OPENAI_API_KEY`).

A second press while the window is likely open opens no second one: close the
window, wait a few seconds, then press again.

The button is for subscription sign-ins. It is not offered for an API key or a
provider account, or on another device. It needs the tool installed and the
account's folder present on that computer, not on a network drive.

## Check the login

Archeus checks the login when you add the account. For Claude Code it looks for
the saved sign-in in the login folder. For pi it only checks that the folder
exists. It does not ask the provider.

If it finds no login, it shows what to run to sign in. Do that, then press
**Check login again** on the account (in the terminal app, `C`). The button
shows only on an account that is **Unauthenticated**.

## Account states

| State | Meaning | Gets work |
|---|---|---|
| Unverified | Archeus could not check the login. | No |
| Unauthenticated | No login was found. | No |
| Available | Ready. | Yes |
| Near its ceiling | Usage is within 15 points of the ceiling for tasks, or above it. When that ceiling is under 30 %, "near" starts at half of it. It becomes Available again when usage drops or the window resets. | Yes, while it is under the ceiling |
| Limited | The provider refused for a usage limit. It becomes Available again at the reset time, or after an hour if the provider gave none. | No |
| Degraded | 5 runs failed for login or resource reasons within 10 minutes. A run that succeeds makes it Available again. | Only as a fallback |
| Circuit open | It kept failing while Degraded. After 5 minutes it goes back to Degraded. | No |
| Disabled | Switched off. | No |

**Attention** tells you when an account needs signing in, is at its usage limit,
is failing, or was stopped after repeated errors.

On an account that is near its ceiling, tasks and Archeus's own calls run on a model
one size smaller.

## Allow automated calls

Until you answer, Archeus sends no work to your accounts. Check that your
provider's terms allow automated use, then:

```
archeus terms claude_code permit
```

With more than one Claude Code subscription account, only the one with the
lowest priority number is used until you also allow rotation:

```
archeus terms claude_code permit --rotation permit
```

`archeus terms` shows your answers.

## Which account a task gets

Archeus first drops the accounts that cannot take the work: not logged in,
limited, over their ceiling or a budget, without a model that fits, or ruled out
by your settings. Of those left it takes, in this order:

1. the account the mission already ran on;
2. an account the mission prefers;
3. the lowest priority number;
4. the one with the smallest model that fits;
5. one that is not close to its ceiling.

To steer one mission, open it and use **Set routing preferences…** (in the
terminal app, `F`). You can prefer or forbid accounts and harnesses. The app
shows an account's id under **Details** on the account.

To see why an account was chosen:

```
archeus route why <mission, task or decision id>
```

**Control → Resources** also lists **Recent routing decisions**.

## Limits you set

Open **Change this account's policy…** on an account. There is no form for this
in the terminal app.

| Field | Meaning | New account |
|---|---|---|
| Priority | A lower number is tried first. | In the order added |
| Allocation ceiling | The share of the provider window Archeus may use, reserves included. Running work is stopped when usage reaches it. | 80% |
| Reserve | Kept free for you. | 10% |
| Own-call reserve | Kept for Archeus's own calls. | 10% |
| Fallback | Whether work may run here past the ceiling when nothing else can: **yes**, **ask me first** or **never**. | ask me first |
| Budgets | **Tokens per day**, **Cost per day**, **Attempts at once**. Blank for none. | none |
| Projects | **Only these projects** and **Never these projects**. | any |

With the values above, a mission task starts only while usage is under 60%, and
Archeus's own calls under 70%. Archeus also allows for the size of the task, and
adds 5 points when the reading is more than 2 minutes old.

Claude Code accounts report tokens, not cost, so **Cost per day** cannot be set
on them.

An account with no readable usage figure is used only as a fallback: with **ask
me first** you are asked before each task, and Archeus's own calls do not run on
it. A new Claude Code account usually has its first figure within a minute.

Press **Save policy** to keep your changes.

## When an account is out of quota

- **Before a task starts,** Archeus uses another account that can take it. A
  second Claude Code subscription counts only if you
  [allowed rotation](#allow-automated-calls).
- **While a task runs,** if the provider refuses for a limit, or usage reaches
  the allocation ceiling, Archeus stops that run and hands the work over to be
  continued.
- **If the only choice is an account past its ceiling or budget, or a Degraded
  one,** its **Fallback** setting decides. With **ask me first** you get an
  approval.
- **If nothing can run it,** the mission is blocked and **Attention** shows **No
  resource can run this mission**. When an account is free again, or you have
  changed a limit, open the mission and press **Resume**.

## Usage and what the numbers mean

Each account shows these lines.

| Line | What it says |
|---|---|
| Latest usage | How full the provider's 5-hour (`5h`) and 7-day (`7d`) windows are, when they reset, and when this was observed. It counts all use of the account, not only Archeus. **not observed** means Archeus has no current reading. |
| Running now | The tasks and Archeus's own calls now running on the account. |
| Today (UTC) | Tokens and cost of the work Archeus ran on the account today. **at least** means some figures are missing or work is still running. **unknown** means nothing was reported. Unknown is not zero. |

The command line has one table of recorded tokens and cost, per account,
mission or learning pass:

```
archeus top --once
archeus top --once --by mission
```

It covers all recorded work, not only today. `-` means nobody reported the
figure. `complete` is `no` when a total is only partial.

## Not available yet

- Disabling, renaming or removing an account on screen or by command. The
  programming interface can disable one and enable it again.
- The usage table by account, mission or pass in the app and the terminal app.
- Setting an account to be used only when you name it, or only as a last resort.
  This works through the programming interface only.
