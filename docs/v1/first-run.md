---
description: >-
  Install Archeus V1 from a checkout, start it, add a project and an account, and start a first mission.
---

# Archeus V1: first run

**Archeus V1 is not released yet.** You run it from a copy of the source code (a checkout).
It is a new program beside the released Archeus app, and the two share one command name:

- `archeus core`, `archeus gui`, `archeus tui`, `archeus status` and the other commands in the
  [command reference](cli.md) are V1.
- `archeus` on its own, `archeus --gui` and `archeus --tui` open the **released** app, not V1.

## What you need

- Python 3.10 or newer. Examples use `py` (Windows); on macOS and Linux use `python3`.
- Node 22 or newer, to build the V1 app once.
- The Claude Code CLI, installed and signed in.

## Install from the checkout

In the checkout folder:

```
cd clients/app
npm ci
npm run build
cd ../..
```

Then choose one way to run the commands.

**Without installing.** Stay in the checkout folder and write `py -m claude_sessions` where
these guides write `archeus`, for example `py -m claude_sessions core`.

**Installing the `archeus` command.** In the checkout folder:

```
py -m pip install -e .
```

This replaces an Archeus that pip installed before. If you installed the released Archeus
another way (for example with pipx), your terminal may still find that one first. In that case
use `py -m claude_sessions`.

The desktop window also needs Qt: `py -m pip install -e ".[gui]"`.

## Start Core

Core is the part of Archeus that does the work. The app, the terminal app and the other
commands all talk to it.

```
archeus core --open
```

Core runs in this terminal and prints its address, `http://127.0.0.1:7337`. `--open` also opens
the app in your browser, already signed in. Leave the terminal open and use a second one for
other commands. Without `--open`, only Core starts. If Core is already running,
`archeus core --open` just opens the app.

## The desktop app

```
archeus gui
```

This opens the app in its own window, and starts Core in the background if it is not running.
Closing the window hides it in the system tray. The tray menu has **Open**, **Pause all**,
**Emergency stop** and **Quit**. **Quit closes the window and tray only; Core keeps running.**

Without Qt, `archeus gui` says what to install; use `archeus core --open` instead.

## The terminal app

```
archeus tui
```

It needs a running Core and never starts one. Keys: `1` Now, `2` Work, `3` World,
`a` Attention, `4` Control, `?` help, `q` quit. Commands on a screen use upper-case letters.

## Add your first project

A project is a folder on the computer running Core.

- **In the app:** open **World**, open **New project**, give a **Name** and the
  **Root path on the computer running Archeus** (the full path, such as
  `C:\Users\you\projects\demo`), then press **Create project**.
- **In the terminal app:** press `3`, then `N`.

## Connect an account

**There is no screen or command for adding an account yet.** For now, save this as
`add_account.py` in the checkout folder:

```python
import os
import sys

from archeus.cli.tui.client import Core

core, why = Core.local()
if core is None:
    sys.exit('Archeus Core is not running (%s)' % why)
account = core.post('/v1/accounts', {
    'harness_id': 'claude_code',
    'label': 'main',
    'auth_kind': 'subscription_oauth',
    'home_ref': os.path.expanduser('~/.claude'),
    'idempotency_key': os.urandom(16).hex(),
})
print(account['id'], account['label'], account['health'])
```

Change `~/.claude` if your Claude Code settings folder is somewhere else. With Core running:

```
py add_account.py
```

The last word of the output is `AVAILABLE` when a Claude Code login was found, or
`UNAUTHENTICATED` when not. The account then appears under **Control**, **Resources**.

## Allow automated calls

Until you answer this, Archeus makes no AI calls on your accounts. Check that your provider's
terms allow automated use, then:

```
archeus terms claude_code permit
```

If you have more than one account and want Archeus to rotate between them, that is a separate
answer: add `--rotation permit`. Type `archeus terms` to see your answers.

## Start a first mission

Open **Now** and write in **Tell Archeus what you want**, then press **Send**. For example:

> In the demo project, add a README that says how to run the tests.

In the terminal app, press `1`, then `M`.

Archeus usually reads your message with an AI call, which counts against your account. If it asks a
question or asks you to confirm, answer in the same conversation. Follow the mission in
**Work**. Anything that waits for your decision is in **Attention**.

## Where your data is kept

| System | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\Archeus` |
| macOS | `~/Library/Application Support/Archeus` |
| Linux | `$XDG_DATA_HOME/archeus`, or `~/.local/share/archeus` |

To use another folder, set `ARCHEUS_HOME` to a full path in **every** terminal where you run
Archeus. It cannot be inside a folder named `.archeus`. Keep it under your own user folder;
Core warns you if other users of the computer can get at it.

## Stopping

- **Core in a terminal:** press `Ctrl+C` there.
- **Core started by `archeus gui`:** there is no stop command. Run `archeus status` to get its
  process number (`pid`), then `taskkill /PID <pid> /F` on Windows, or `kill <pid>` on macOS
  and Linux.

Stopping Core does not stop work that is already running. To stop all of it, run
`archeus estop` first. After that, Archeus starts no new work until you press **Re-arm**
(app: **Control**, **About**; terminal app: `4`, then `Tab` to **About**, then `R`).

## When Core is not running

Commands that need Core say so and do nothing. Start it with `archeus core`.
`archeus status` tells you where you stand with its exit code:

| Exit code | Meaning |
|---|---|
| 0 | Core is running |
| 1 | Core is not running |
| 2 | Core seems to be running, but could not be read or did not answer |
| 3 | Core is running, but its engine has failed: restart it |

`archeus doctor` checks the database and works with Core stopped.

Next: [pair a phone](devices.md), or read the [command reference](cli.md).
