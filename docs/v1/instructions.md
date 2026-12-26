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
4. Each `AGENTS.md` and `.claude/AGENTS.md` that exists in the first folder or above it, with
   whether Claude Code reads it. This page does not edit them.

For each file you see its size, an estimate of its tokens, and the files it
imports with `@`, each marked **there**, **missing** or **not looked at**. The
list is read only and never shows the text of a file.

The total counts the files that were read and that Claude Code loads. Imported files are not
counted. With
more than one account, the accounts' own files are left out of the total, because
a session uses one of them.

A session that you start yourself loads these files. A run that Archeus starts
loads only the settings sources that you switched on for the account or project.
An `AGENTS.md` goes with the project's source: while that is off, Archeus tells Claude Code to
read `CLAUDE.md` files only.

## CLAUDE.md or AGENTS.md

- **Claude Code** (2.1.277 or later) reads `AGENTS.md` only when there is no `CLAUDE.md`,
  `.claude/CLAUDE.md` or `CLAUDE.local.md` in the folder or above it. Your own
  `~/.claude/CLAUDE.md` does not count. A `CLAUDE.md` can import the file with `@AGENTS.md`,
  and the Claude Code setting **Project instructions** can change the rule.
- **Codex** reads its own `~/.codex` file and then, from the repository root down to the folder
  you work in, at most one file per folder: `AGENTS.override.md` if it is there, else
  `AGENTS.md`, else a fallback name you configured. A nearer file wins. Its guide does not name
  `CLAUDE.md`.

The vendors' pages: [Claude Code](https://code.claude.com/docs/en/memory#agents-md),
[Codex](https://learn.chatgpt.com/docs/agent-configuration/agents-md).

## What is not looked at

- A file or folder that is a link or a junction, anywhere along its path. The
  list says so and does not follow it.
- Network and device paths.
- An import that points outside the project and the account's login folder. A
  relative import in a parent folder's file usually does.
- A file over 256 KiB is not read.

Codex's and pi's own files (`AGENTS.override.md`, the files in their home folders) are not
listed. Claude Code
also loads the files under `.claude/rules`, which are not listed. An import
inside an imported file is not followed. At most 100 files, 30 imports per file
and 2 seconds are looked at, and the page says when a limit was reached.
