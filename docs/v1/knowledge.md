---
description: >-
  What Archeus V1 remembers about you and your projects, how an item becomes
  confirmed, who sees it, and how to make Archeus forget it.
---

# Memory and knowledge

Archeus keeps short notes that stay useful after a mission ends: your
preferences, decisions, lessons, and what your projects are made of. Each note
is an item you can read, confirm, retract or erase.

This guide is for Archeus V1, which is separate from the released Archeus app.

## Where to find it

- **In the app:** open **World**, then **Knowledge**. Filter by **State** to see
  only the items that wait for you.
- **In the terminal app:** open World, then its **Knowledge** tab.

Opening an item shows its text, where it came from, when it was observed and
which items it replaced.

A project's page, in the app and in the terminal app, has a section **What
Archeus knows**: how many of its items are confirmed, how many wait for your
confirmation and how many of the confirmed are past their valid-until date, in
all and by type. Each number opens the Knowledge list filtered that way. From
the section you can also review what waits and open the project's graph (in the
terminal app, its list of relationships). It counts the project's own items;
rules that hold everywhere are in the Knowledge list under **No project**.

The Knowledge list filters by **Project** (**All projects**, **No project** or
one project), **State** and **Type**.

## Where items come from

| Source | What Archeus notes | When |
|---|---|---|
| You | A preference. Write `remember` and the text in the conversation. | At once, as a proposal. |
| You | A lesson. Write `/feedback` and the text in the conversation. | At once, as a proposal. |
| You | A preference or lesson that Archeus reads in an ordinary message. | When it reads the message. |
| A project | Its main parts and how they relate. | Once, after its first inspection. |
| A mission | Lessons. | When it completes or fails. |

The last three use an AI call, which counts against your account. They run only
if you [allowed automated calls](first-run.md#allow-automated-calls).

A preference you state in a project's conversation is for that project. The card
says whether it is for one project or for all of them.

## Proposals and confirmed items

| State | Meaning |
|---|---|
| candidate | Proposed. Agents do not get it as a fact. |
| confirmed | In use. |
| superseded | Replaced by a newer item. |
| retracted | Rejected, or no longer used. |
| expired | Its validity has ended. |

A proposal waits for you: it shows on its card in the conversation, and under
**Attention** as **Knowledge proposal**. Press **Confirm** or **Reject**.

One kind confirms itself: a lesson that two different missions of the same
project both taught. You can still retract it.

If a new item says it replaces an old one, the old one stays in use until you
confirm the new one.

## Go through what waits

**To review** shows the proposals one at a time, oldest first, with the whole
text, its type, project, source and when it was observed. An item that would
replace a confirmed one, or is marked as contradicting one, shows that item
beside it.

- **In the app:** open **World**, **Knowledge**, then **To review**. Press
  **Confirm** (C), **Reject** (R) or **Skip** (S).
- **In the terminal app:** open World, its **Knowledge** tab, then
  **To review**. The keys are `C`, `R` and `S`; `p` changes the project.

A confirmed item can be retracted on its page. A rejected item cannot be
brought back. A skipped item comes back in the next review. An item decided
elsewhere while you review is named and passed over, and one that arrives in
the meantime waits for the next review.

## Who sees it

- **Planning.** When Archeus plans a mission it chooses the confirmed items that
  fit, within a size limit. The mission's **Context used** section shows what was chosen,
  what was left out, and why. An item whose source has changed since is marked stale.
- **Agents at work.** By default, an agent does not get these notes in its own
  prompt. It gets the task that planning wrote with them. To add the notes to
  every prompt of a project's missions, run:

```
archeus executions opt-in prj_01EXAMPLE context injection
```

Archeus checks each item again when the work starts, so one that was retracted
or expired in the meantime is left out. Secrets and home folder paths are
removed where Archeus recognises them.

The notes chosen for a call are sent to that account's AI provider. Do not store
a password or key in a note.

## Stop using an item, or erase it

On a confirmed item, **Retract** stops its use and keeps the text.

For more choice, open **Forget…** on any item:

1. Choose how. **Stop using it** keeps the item. **Erase its content** removes
   the title and text, and keeps only a record that an item existed and where it
   came from.
2. Press **See what would change**.
3. Press **Forget** and confirm. This cannot be undone.

Erasing an item does not erase the message or the notes it came from. It also
stays in your backups, in files you exported, in the stored results of missions
that used it, and in what an AI provider already received.

## Take it with you

`archeus memory export --project ID --out FILE` writes a project's confirmed
items to one Markdown file. See [Commands](cli.md#archeus-memory).

## Not available yet

These work through the programming interface only: replacing a confirmed item
with a corrected one, importing meeting notes, and asking Archeus to look for
repeated or outdated items in a project.
