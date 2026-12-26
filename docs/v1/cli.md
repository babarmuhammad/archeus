---
description: >-
  Every Archeus V1 command, with its options, exit codes and an example.
---

# Archeus V1 command reference

These commands are Archeus V1, which is not released yet. To install them, see
[first run](first-run.md). If you did not install, write `py -m claude_sessions` in place of
`archeus`.

**Exit codes used by most commands:** `0` done; `1` Core is not running; `2` wrong arguments,
an unknown item, or Core refused or gave no readable answer. Differences are listed under each
command. Wrong arguments print how that command is used, and so does
`archeus <command> --help`.

Except for `core`, `gui`, `estop`, `doctor` and `memory export`, commands need Core running.

Ids start with what they name: `msn_` mission, `apr_` approval, `ver_` verification,
`ses_` session, `acc_` account, `prj_` project, `dvc_` device. Copy them from the app or from
the commands that list them. The ids in the examples are made up.

## archeus core

Runs Core in this terminal until you press `Ctrl+C`. It listens on `127.0.0.1:7337`.

- `--open`: also open the app in a browser. If Core is already running, only open the app.
- `--remote-host NAME`: accept requests made to a tunnel's DNS name. Repeatable. See
  [other devices](devices.md).

Exit codes: `0` stopped normally (or app opened); `1` Core is already running, or refused to
start; `2` port 7337 is in use, or wrong arguments; `3` Core's engine failed.

```
archeus core --open
```

## archeus gui

Opens the desktop app and its tray icon, starting Core if needed. No options. Needs PySide6.

Exit codes: `0` you quit; `1` Core could not be started or reached; `2` Qt is not installed, or
the window could not sign in to Core.

```
archeus gui
```

## archeus tui

Opens the terminal app. It never starts Core.

- `--open KIND/ID`: open one item, such as a mission.
- `--once`: print one screen and exit.
- `--light`: colours for a light terminal.

Exit codes: `0`, `1`, `2` as above; `130` ended with `Ctrl+C`.

```
archeus tui --open mission/msn_01EXAMPLE
```

## archeus status

Without an argument: is Core running? With a mission id: that mission's state and title.

Exit codes without an argument: `0` running; `1` not running; `2` could not be read or did not
answer; `3` running but its engine failed.
With a mission id: `0`, `1`, `2` as above.

```
archeus status msn_01EXAMPLE
```

## archeus wait

`archeus wait <mission-id>` waits until the mission reaches a state, then prints it.

- `--until STATE[,STATE]`: states to wait for. Default: `COMPLETED`, `CANCELLED`, `FAILED`,
  `BLOCKED`, `PAUSED`, `APPROVAL_REQUIRED`.
- `--timeout SECONDS`: default `60`.

A mission that is completed or cancelled ends the wait whatever you asked for.

Exit codes: `0` reached; `1` Core is not running, or did not answer before the timeout; `2`
wrong arguments or unknown mission; `4` timed out; `5` ended in a state you did not ask for
(with the default: `FAILED`, `BLOCKED` or `CANCELLED`); `130` `Ctrl+C`.

```
archeus wait msn_01EXAMPLE --until COMPLETED --timeout 600
```

## archeus pause

`archeus pause <mission-id>` pauses a mission; its running work halts at the next tool call.
`archeus pause all --now` is the emergency stop, the same as `estop`.

Exit codes: as above; for `pause all --now`, as `estop`.

```
archeus pause msn_01EXAMPLE
```

## archeus estop

Stops all running work now. Archeus then starts no new work until you press **Re-arm** in the
app (**Control**, **About**) or the terminal app. There is no command to re-arm. It also works
when Core is not running, and never starts it.

Exit codes: `0` stopped; `2` it could not do the stop, or could not tell Core. If it prints
`Core did not confirm the stop`, the processes were ended here but Core did not answer.

```
archeus estop
```

## archeus approve

- `archeus approve`: list what waits for your approval.
- `archeus approve <approval-id>`: show one, with its **action hash**.
- `archeus approve <approval-id> allow|deny --hash H [--note N]`: decide it. `H` must be the
  action hash you were shown.

Exit codes: `0`, `1`, `2` as above; when deciding, `1` also means Core refused.

```
archeus approve apr_01EXAMPLE allow --hash abc123 --note "looks right"
```

## archeus sessionpolicy

`archeus sessionpolicy <mission-id|project-id> [auto|new|session-id]` shows or sets
[which session an attempt uses](missions.md#which-session-an-attempt-uses). A
project's choice applies to missions created afterwards. For a mission you can
give a session id instead, to [start from that
session](missions.md#starting-from-an-earlier-session). Exit codes are the usual ones.

```
archeus sessionpolicy msn_01EXAMPLE new
archeus sessionpolicy msn_01EXAMPLE ses_01EXAMPLE
```

## archeus verify

`archeus verify <mission-id>` shows how the mission's work was checked and reviewed, and what
waits for you.

Exit codes: as above.

```
archeus verify msn_01EXAMPLE
```

## archeus decide

- `archeus decide <verification-id> accept|reject [--note N]`: decide a check that waits for you.
- `archeus decide <mission-id> accept|changes|reject [--note N]`: review a mission's result.

Exit codes: as above.

```
archeus decide msn_01EXAMPLE changes --note "add a test"
```

## archeus sessions

Lists the sessions Core knows, newest first.

- `--project ID`, `--mission ID`: only those of one project or mission.

Exit codes: as above.

```
archeus sessions --project prj_01EXAMPLE
```

## archeus resume

`archeus resume <session-id>` reopens a session in a terminal on the computer running Core,
and reports how many changes happened since it was last used.

- `--model M`, `--effort E`: use another model or effort.

Exit codes: as above; `2` also when the terminal did not open.

```
archeus resume ses_01EXAMPLE
```

## archeus handoff

Continues a session in a new one on another tool or account.

- `--to NAME` (required): `claude_code` or `pi`.
- `--account ID`, `--model M`, `--effort E`.

Exit codes: as above.

```
archeus handoff ses_01EXAMPLE --to pi
```

## archeus route

`archeus route why <id>` says why an account and model were chosen. `<id>` is a routing
decision, or a task or mission (its latest decision is shown).

Exit codes: as above; `2` also when there is no decision.

```
archeus route why msn_01EXAMPLE
```

## archeus top

Shows the tokens and cost Archeus recorded. `--once` is required.

- `--by account|mission|pass`: how to group. Default `account`.

A `-` means nobody reported that figure; `complete` is `no` when a row is partial.

Exit codes: as above.

```
archeus top --once --by mission
```

## archeus terms

- `archeus terms`: show your answers about automated use, per tool.
- `archeus terms <tool> permit|refuse [--rotation permit|refuse]`: answer. `<tool>` is
  `claude_code` or `pi`. Until you permit, Archeus makes no AI calls there. `--rotation` is
  about rotating between several accounts.

Exit codes: as above.

```
archeus terms claude_code permit
```

## archeus pair

Makes a one-time code, valid for two minutes, to pair a phone or another browser.

- `--name N`: what to call the new device.
- `--host-label H`: your name for the machine or phone.
- `--scopes LIST`: any of `observe,control,approve`, separated by commas; `observe` is
  required. Default: all three.

Exit codes: as above.

```
archeus pair --name "Phone" --scopes observe,approve
```

## archeus devices

Lists the paired and signed-in devices. `archeus devices revoke <id>` removes one's access.

Exit codes: as above.

```
archeus devices revoke dvc_01EXAMPLE
```

## archeus automation

- `list`: the automations.
- `show <id>`: one, with its latest runs.
- `simulate <id>`: which events of the last 30 days it would have acted on.
- `create <file.json>`: add one from a file holding `name`, `trigger`, `template` and,
  optionally, `project_id`. It starts switched off.
- `enable <id>`, `disable <id>`, `archive <id>`.
- `why <run-id>`: why an automated action happened.

Exit codes: as above; `1` also if `show`, `simulate` or `why` cannot print the answer.

```
archeus automation list
```

## archeus executions

By default, the work Archeus runs does not load the hooks, plugins, skills or MCP servers from
your settings. You change that in the app under Control, then Resources, or on the same screen in
the terminal (`archeus tui`): pick an account or a project and switch each MCP server, plugin or
settings source on or off. A skill follows the plugin or the settings it comes with. A switch is
for the runs Archeus starts and changes nothing in Claude Code. Switching on always asks you first,
because settings and plugins can run commands that Archeus does not count; switching off never
asks. A run uses one account and one project, so it loads what either of them has switched on,
and the list says when the other one has.

On the same screen, `Show hooks` (key `H` in the terminal) lists the Claude Code hooks of the
account or project: when each one runs, for which tools, its command line, the file or plugin
it comes from, and whether it is switched off. The list is read only: nothing is run, and no
settings file is changed. Secrets in a command line are masked and a long one is cut. It needs
the `admin` scope and is answered only on this computer. Codex and pi hooks are not listed. A
run Archeus starts loads hooks only from the settings and plugins you switched on and from
managed settings, and adds Archeus's own policy hook.

The commands below do the same by name.

- `archeus executions opt-ins`: list what you allowed or removed.
- `archeus executions opt-in|opt-out <account-or-project-id> <kind> <name> [--digest SHA256]`

`<kind>` is one of:

- `source`: a settings source. For an account: `user`. For a project: `project` or `local`.
- `plugin` or `mcp`: a plugin or MCP server, by name. A project's `mcp` opt-in takes effect only
  with `--digest`, the SHA-256 of its `.mcp.json`; give the new one if the file changes.
- `context`: for a project, `injection` puts the mission's context into each prompt, and
  `review_rules` adds the project's `REVIEW.md` to reviews.
- `verify`: for a project, `baseline` runs a failed test again on the starting version.

Exit codes: as above.

```
archeus executions opt-in prj_01EXAMPLE source project
```

## archeus doctor

Read-only health checks. Works with Core stopped. No options.

Exit code `0` when nothing is found. Otherwise the sum of: `1` database missing or damaged,
`2` database version differs, `4` Core's background processing is far behind, `8` work
unfinished and untouched for 6 hours, `16` a safety hook is missing or broken, `32` a running
piece of work cannot be read.

It also warns, without changing the exit code, when the installed Claude Code is newer than the
one the safety hook was last seen running with. Run a small task and then `archeus doctor` again:
the warning goes when the hook has run with the new version.

```
archeus doctor
```

## archeus memory

`archeus memory export --project ID --out FILE` writes a project's confirmed knowledge to one
Markdown file. Secrets and home folder paths are removed where Archeus recognises them; read
the file before you share it. Both options are required.

Exit codes: `0` written; `1` no database, unreadable database, or the file could not be
written; `2` unknown project or wrong arguments.

```
archeus memory export --project prj_01EXAMPLE --out memory.md
```
