---
description: >-
  Disk clean-up in Archeus V1: see what Claude Code's leftovers take up, look at
  the list, and remove exactly that list.
---

# Disk clean-up

This guide is for Archeus V1, which is separate from the released Archeus app.

Claude Code keeps file snapshots, paste caches, shell snapshots and old
conversations. **Control → About → Disk clean-up**, in the app or in the
terminal screen, shows how much of that is older than your age limit and removes
it if you ask.

## Look, then remove

1. Press **Look for leftovers** (`L` in the terminal). Looking removes nothing.
2. Read the list: for each account, the files and size of each kind of cache, and
   each old conversation with its date and project folder name.
3. Choose what to remove. Caches and snapshots are selected. Old conversations
   are not: tick them (`O` in the terminal) if you want them gone.
4. Press **Remove** (`X` in the terminal) and confirm. A removed conversation
   cannot be brought back.

Only the files on the list are removed. A file that appeared later stays. A file
that changed, or that something now refers to, is kept, and the outcome says how
many. A list can be used for 15 minutes; after that, look again.

Looking needs the `control` scope; removing needs `admin`.

## What is never on the list

- Anything newer than your age limit. The limit is Claude Code's own
  `cleanupPeriodDays` in that account's `settings.json`, or 30 days when you set
  none.
- A conversation that any Archeus session or run names, also an archived one, or
  that you named or tagged.
- The snapshots of a conversation that was written within the age limit.
- Anything reached through a link or junction inside the account folder.
- Archeus's own folder, and the folders of Codex and pi.

If a reference file, a folder, the settings file or Archeus's own records cannot
be read, that account is skipped and the screen says why. An account is also
skipped when `cleanupPeriodDays` is set to something Archeus cannot use as a
number of days, such as `0`, a negative number or more than 36500. A store that
is itself a link is skipped and named.

If a removal stops before the end, the screen says so and how many files were
removed. Looking while a removal runs says that it is running.

Nothing runs by itself: there is no schedule and no automatic clean-up.
