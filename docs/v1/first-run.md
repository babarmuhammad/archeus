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

## Help

**Control**, **Help** in the app says where each thing is and lists the keys that work. Press
`?` outside a text field to open it, or type `help` in the command bar. In the terminal app,
`?` lists the places and keys, and **Control**, **Help** also says what each section is for.
For the command-line verbs, run `archeus --help`.

## Add your first project

A project is a folder on the computer running Core.

- **In the app:** open **World**, open **New project**, give a **Name** and the
  **Root path on the computer running Archeus** (the full path, such as
  `C:\Users\you\projects\demo`), then press **Create project**.
- **In the terminal app:** press `3`, then `N`.

While you type the path, Archeus suggests the folders on that computer: arrows choose, **Enter**
or **Tab** takes one, **Escape** closes the list. It lists folder names only, does not look into
network addresses or mapped network drives, and needs the `admin` scope. The folder must contain a
git repository.

### A folder on a network

A project may live on a network folder or a mapped drive. Choose a folder inside the share, not the
share itself: type its whole path, such as `\\server\share\project` (no suggestions are offered
there), and create the project or add the folder as usual. This works only from the computer running
Core, and, for adding a folder to a project, from a device you gave admin rights once it gives its
PIN: looking into a network folder signs that computer in to the server, so it is not looked into
before the PIN is accepted. Such a device cannot create a project, nor add a network folder that is
on the computer running Core: that one is added by its own path. Device addresses are refused
everywhere.

Archeus searches the folder for repositories before it saves anything, and gives it 20 seconds. If
the server does not answer in that time you are told so, nothing is saved, and everything else goes
on meanwhile. Afterwards Archeus keeps reading the folder to keep its
picture of the repository current: it asks once a minute, with a time limit too. A repository whose
folder does not answer is shown as unreadable and tried again later, one that takes longer than two
minutes to read is recorded as `inspection_too_long`, and your other projects go on.

Archeus does not save or restore the `CLAUDE.md` of a project on a network folder, because a save
sent to a server that stops answering could still land after you were told it had not: edit the
file itself. It does not merge a worktree there: merge in a terminal.

Opening its `CLAUDE.md`, listing or switching what its folder holds, and starting a session there
wait at most 20 seconds for the folder and then say that it did not answer. From another device
Archeus does not look into the folder for any of these, also when that device added it.

## Hide a project

A project you do not want to see every day can be hidden: **Hide project** on its page (in the
terminal app, `H`). It leaves the project list and the pickers. Nothing else changes: its
missions, sessions, files and rules go on, anything that needs you is still shown, and the
World graph still draws it. To see it again, tick **Show hidden projects** on **World** (`h` in
the terminal app) and press **Show again**.

## Add a folder to a project

A second repository for the same work goes into the project you already have: **Add a folder**
on its page (in the terminal app, `F`), then confirm. It needs the `admin` scope; unlike creating a
project, it is not limited to the computer running Core: a device you gave admin rights can do it
too, though never for a tool's account folder or Archeus's own data folder.
Archeus and its agents may work in that folder too: sessions can be started in it and the
repositories in it are inspected. The folder goes last, so missions, the project's `CLAUDE.md`
and its other first-folder settings stay where they were. What is already running does not move.

From another device a network folder or mapped drive asks for that device's PIN each time.

It is refused when the path is not a whole path, is a device address, is not a folder, does not
answer within 20 seconds, holds no git repository,
is already in the project, is inside one of its folders or contains one,
holds a repository that is already registered, or the project is archived or full.

A project with more than one folder lists them under **Folders** (in the terminal app, the folder
rows of its page: `M` and `X`). **Make this the first folder** moves it to the front and keeps the
order of the others: new missions run there, and its instructions are the ones read. **Remove
folder** takes a folder out of the project. Nothing on disk is touched; Archeus stops watching and
using its repositories and keeps their history, and adding the folder again, to this project or
another, takes that history up again. The first folder cannot be removed: make another one first.
Both need the `admin` scope and are refused, naming the mission, while a mission that has not ended
works there (for the first folder: any mission of the project). A running session is not stopped.

## Connect an account

Archeus needs an AI account before it can run a mission. It uses a login that Claude Code (or pi)
already has on this computer; it never asks for your password. You can add an account only on the
computer running Core.

- **In the app:** open **Control**, **Resources**. Under **Accounts**, give the account a name and
  press **Add account**. Leave **Login folder** empty to use your normal Claude Code login.
- **In the terminal app:** press `4`, then `Tab` to **Resources**, then `A`.

A second account needs its own login folder. If Archeus finds no login in the folder, it shows
the command that signs in there. Run it, then press **Check login again** on the account.

For Claude Code, Archeus can only check a subscription sign-in. An account that uses an API key
or a provider proxy can be added, but gets no work yet.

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
