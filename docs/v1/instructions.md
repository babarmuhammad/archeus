---
description: >-
  Read and edit CLAUDE.md in Archeus V1, and see which instruction files a
  Claude Code session in a project loads.
---

# Instructions (CLAUDE.md)

`CLAUDE.md` is the text Claude Code reads when a session starts. Archeus shows
it in two places, and lists every file that a session in one project loads.

This guide is for Archeus V1, which is separate from the released Archeus app.

## Where to find it

- **An account's own file:** open **Control**, then **Instructions**.
- **A project's file:** open the project under **World**. The terminal app shows
  the same on the project's page.

In the app you can edit both files and bring an earlier version back. The
terminal app shows them and can bring a version back. Editing needs the `admin`
permission.

## What Claude Code loads here

The project's page lists the files, broadest first:

1. The own file of each Claude Code account on this computer, under the
   account's name.
2. `CLAUDE.md`, `.claude/CLAUDE.md` and `CLAUDE.local.md` in the folders above
   the project. Places with no file are counted, not listed.
3. The same three in the project's first folder.

For each file you see its size, an estimate of its tokens, and the files it
imports with `@`, each marked **there**, **missing** or **not looked at**. The
list is read only and never shows the text of a file.

The total counts the files that were read. Imported files are not counted. With
more than one account, the accounts' own files are left out of the total, because
a session uses one of them.

A session that you start yourself loads these files. A run that Archeus starts
loads only the settings sources that you switched on for the account or project.

## What is not looked at

- A file or folder that is a link or a junction, anywhere along its path. The
  list says so and does not follow it.
- Network and device paths.
- An import that points outside the project and the account's login folder. A
  relative import in a parent folder's file usually does.
- A file over 256 KiB is not read.

The list covers Claude Code only: Codex and pi read their own files. Claude Code
also loads the files under `.claude/rules`, which are not listed. An import
inside an imported file is not followed. At most 100 files, 30 imports per file
and 2 seconds are looked at, and the page says when a limit was reached.
