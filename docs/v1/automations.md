---
description: >-
  Automations in Archeus V1: start a mission on a schedule or when something
  happens, try it first, turn it on and off, and what it may never do.
---

# Automations

An automation asks Archeus for a mission, either on a schedule or when something
happens in Archeus. That is all it does. The mission is then planned, checked
against your rules, run and verified like any other.

This guide is for Archeus V1, which is separate from the released Archeus app.

## Where to find it

- **In the app:** open **Control**, then **Automations**.
- **In the terminal app:** press `4`, then `Tab` to **Automations**.
- **From the command line:** `archeus automation list`.

A scheduled automation can be created and tried in both apps. A trigger on an
event is written with the command line, and so is explaining a run. Core must be
running.

## Create one

Creating and turning on need an admin client; a paired device also needs its
[PIN](devices.md#the-pin).

- **In the app:** fill in **New automation** and press **Create automation**.
- **In the terminal app:** press `N`. Several things that must be true at the end
  are separated with `;`. A project is given by name or id.

You give a name, a project if you want one, how often (a number of minutes, hours
or days, from one minute to 7 days), the mission's title and objective and, if
you want, what must be true at the end. Those are checked by you. It starts as
**Draft**: nothing happens until you turn it on.

### From a file

For an event trigger, `max_depth` or `rate_limit`, write a file, for example
`nightly.json`:

```json
{
  "name": "Daily test run",
  "project_id": "prj_01EXAMPLE",
  "trigger": {"kind": "schedule", "every": "1d"},
  "template": {
    "title": "Run the tests",
    "objective": "Run the tests and report what fails. Do not change any file.",
    "success_criteria": [{"text": "The report names each failing test", "check": "human"}]
  }
}
```

Then:

```
archeus automation create nightly.json
```

It starts as **Draft**: nothing happens until you enable it.

| Field | Meaning |
|---|---|
| `name` | What you call it. |
| `project_id` | The project it belongs to. The app shows the id under the project's **Details**. Leave it out for no project. |
| `trigger` | When it fires. See below. |
| `template` | The mission to ask for: `title`, `objective` and, if you want, `success_criteria`, each with `text` and `check` (`automatic` or `human`). |
| `max_depth` | Optional. How long a chain of automations setting off automations may get. Default 3. |
| `rate_limit` | Optional. How many missions it may start in an hour. Default 6. |

### On a schedule

`every` is a number with `m`, `h` or `d`, such as `15m`, `2h` or `1d`; `s` also
works. The shortest is one minute and the longest 7 days. The first run is one
period after you enable it. If Core was stopped over several times, they run
once together.

### When something happens

```json
"trigger": {"kind": "event", "type": "mission.state_changed", "where": {"to": "COMPLETED"}}
```

`type` is the kind of event. `where` is optional and compares values the event
carries: a plain value, `{"glob": "pattern"}` or `{"not_glob": "pattern"}`.

The title and objective may include `{event.type}`, `{event.seq}`,
`{subject.kind}`, `{subject.id}` or `{payload.<name>}`.

An automation reacts only to events of its own project (with no `project_id`,
only to events of no project), and only to events after you last enabled it.

The example above also matches the mission it starts itself. The limits below
stop such a loop, but it is better not to write one.

## Try it

Press **Try it** in the app, or `T` on the automation in the terminal app. From
the command line:

```
archeus automation simulate <id>
```

For an event trigger it lists which events of the last 30 days it would have
fired on. For a schedule it counts how many times it would have come due.
Nothing is started. It does not try the depth limit or the rate limit.

## Turn it on and off

| Action | App button | Terminal app | Command |
|---|---|---|---|
| Turn on | **Enable** | `E` | `archeus automation enable <id>` |
| Turn off | **Disable** | `D` | `archeus automation disable <id>` |
| Remove for good | **Archive** | `X` | `archeus automation archive <id>` |

Archive works on an enabled or disabled automation and cannot be undone.

The [emergency stop](safety.md#emergency-stop) also holds automations: they
request no work while it is on.

## What it may never do

- Choose the account, model, harness or safety profile.
- Approve anything, verify work or change your rules. Its mission goes through
  the same [safety rules](safety.md) as your own. Under the careful profile it
  asks before it starts. The other profiles start it without asking.
- React to automation events.
- Act on an event that an agent's run itself produced.
- Start more missions in an hour than its rate limit.
- Go deeper than its depth limit.

Three runs escalated for depth, or three stopped by the rate limit, within an
hour turn the automation to **Suspended**. It shows under **Attention** as
**Automation suspended**. **Enable** it again when you have fixed the cause.

## Where results show

Each automation lists its latest runs, up to 20 on screen.

| Run state | Meaning |
|---|---|
| Mission created | It asked for a mission. |
| Succeeded | That mission completed. |
| Failed | That mission was cancelled. |
| Skipped | Nothing was started. The run says why. |
| Escalated | The depth limit was reached. |

Open a run to see the event, why it fired and the mission. From the command
line:

```
archeus automation show <id>
archeus automation why <run id>
```

The mission itself is under **Work**, marked **from an automation**. **Now**
says how many automations are watching and, under **Upcoming**, when scheduled
ones run next. An enabled schedule that is being held shows **Waiting** with the
reason.

`archeus automation list` also shows any event Archeus gave up on after three
failed tries.

## Not available yet

- Creating an event trigger, or setting `max_depth` or `rate_limit`, in the app
  or the terminal app.
- Changing an automation. Archive it and create a new one.
- Simulating more or fewer than 30 days from the apps or the command line. The
  programming interface accepts 1 to 180 days.
- Triggers on a condition. Only schedules and events exist.
