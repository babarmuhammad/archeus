---
description: >-
  Sessions and executions in Archeus V1: resume, hand off, read an agent's
  output, and what happens when an account reaches its limit.
---

# Sessions and executions

This guide is for Archeus V1, which is separate from the released Archeus app.

A **session** is one conversation with a provider on one harness and account. A
**mission** may continue across several sessions. An **execution** is one run of
an agent on one task. Today Archeus Core runs agents on Claude Code only.

## The sessions list

**Control → Sessions** shows the sessions Archeus knows, the last used first:
state, title, project (or "no project"), mode, when it was last used, harness,
model and account. When there is none it says "No session is known to Archeus
yet."

| State | Meaning |
|---|---|
| Open | The session can be continued. |
| Closed | It was closed or its run ended. |
| Lost — provider session not found | The provider's own session is gone. |

| Mode | Meaning |
|---|---|
| `manual`, `interactive_attached` | A session you work in yourself. |
| `headless` | A session that belongs to an execution. It closes when the run ends. |

### Finding a session

Type in **Search** to match the title, the project's name or the mission's name,
ignoring case (accents count). Narrow by **Project**, **Tool**, **Account** and
**State**; "Launch failed" and "Archived" are states of their own. The count
reads "12 of 340", and **Clear filters** shows everything again. In the app the
filters are in the address, so Back and a reload keep them. The first 100
sessions are shown; **Show more** brings the next 100.

In the terminal client the keys are **F** (find: fill in what you want, leave the
rest empty), **X** (clear) and **M** (show more).

### Saying which mission a session continues

A session's page says whether it continues a mission. With the **control**
permission you can choose one and press **Continue mission**. When it has one,
choose another, or **Not for a mission**, and press **Change**. The choice lists the unfinished missions of the
session's own workspace and project. In the terminal client the keys are **L**
(continue or change) and **U** (not for a mission).

A session page has these tabs. **Brief** shows what mattered, what changed since
the session last looked, what is unresolved and what to see next. It is rebuilt
from Archeus's records; the transcript is not replayed. **Lineage** shows the
earlier and later sessions. **Relations** shows what the session is linked to.

## Conversations you started outside Archeus

Archeus lists only the sessions it knows. To bring in one you had on your own,
open **Control → Sessions**, then **Conversations started outside Archeus**.
Choose a registered account and, if you want, part of a folder or a title, then
press **Show conversations**. In the terminal client the key is **O** in the
sessions list (**J** for the next page, **Z** closes).

They are listed newest first, 100 at a time, with title, folder, project and when
each was last used. **Add to Archeus** (**A** on a row) makes it a session like
any other: you can search for it, resume it and link it to a mission. It goes to
the project whose folder holds it. Adding twice gives the one session. Adding
starts nothing and changes nothing in the account's folder.

- It needs the **control** permission, also for a conversation whose folder is in
  no project. Opening a new session outside every project still needs **admin**.
- Only the chosen account's own folder is read, and only file names, sizes, times
  and the start of each file. Links are not followed. Secrets and home folders are
  masked in titles and folders.
- Left out: conversations Archeus already has, Archeus's own calls, subagent
  files and empty ones. Those whose session you deleted here are counted; tick
  **Show the ones deleted in Archeus** to see and add them again.
- A conversation whose folder is gone can be added but not resumed.
- A folder on a network drive, or behind a link to one, is not looked at: the
  row says so and whether it is still there is not known.
- A conversation already recorded for another account shows that account's name
  and cannot be added again.
- The same conversation in two folders of one account is one row, its newest copy.
- Very large folders are read within a limit of files and seconds; the list says
  when it is not complete.
- Claude Code accounts only. For other tools the list says it cannot be made.

With no account registered, add one first under **Control → Resources**.

## Starting a session

**New session** is on a project's page (**World**) and in **Control → Sessions**,
where you also choose the project. It opens a terminal window on the computer
that runs Archeus, in the project's folder, and the session joins the list.
Pressed from a paired phone, the window still opens on that computer.

Choose a tool and, if you want, an account, a model, an effort and a permission
mode. What you leave alone is the tool's own default. Only installed tools are offered, and the button
needs the `control` scope. A project with no folder cannot start a session.

A project's page has **Defaults** (needs `admin`), where you choose the tool,
account, model, effort and permission mode its new sessions start with. **New session** opens with
them already picked; what you change there is for that session only. A default
that is no longer offered is ignored, and the form says so. In the terminal
client an empty answer takes the default and `-` takes the tool's own.

If the window could not be opened, the session shows **Launch failed** with the
reason and a **Resume** button. While no window ever opened for the session, Resume
starts it as new, with the same tool, account, model, effort and folder. A hand-off
target also gets its handed-over context then. On a Linux computer with no terminal
program nothing is started, and the reason says so.

If Archeus restarted while it was opening the window, it cannot tell whether one
opened. Resume then continues the conversation when it can find it, and otherwise
refuses: start a new session instead.

In the terminal client the key is **N**, on a project and in the sessions list.

### Permission mode

How Claude Code asks before it acts. pi has no such choice, so no field is shown
for it.

| Mode | Meaning |
|---|---|
| the account's own | Nothing is sent: the tool starts as the account is set up, which may be any mode. |
| manual | Asks before edits, commands and network use. |
| plan | Read-only until you approve a plan. |
| acceptEdits | Edits files and runs common file commands without asking. |
| auto | A classifier reviews each action instead of you. It does not work with every model, and Archeus says so before the start. |

`bypassPermissions` and `dontAsk` are not offered and are refused.

The mode is kept with the session, shown on its page and used again on resume
unless you pick another (in the terminal client, **P** resumes with another). A
hand-off to the same tool keeps it too.

A resume or a hand-off gives the tool a text to read, and it starts on it before
anyone is at the terminal. So from another device (a paired phone) you cannot do
either with `acceptEdits` or `auto`: pick manual or plan, or do it on the
computer that runs Archeus. A session held in manual or plan cannot be moved back
to the account's own from there either. Starting a new session sends no text, so
any offered mode can be picked from anywhere.

### Presets

**Recommended**, **Cheap & fast**, **Deep reasoning** and **Max capability** fill
the model and the effort, which you can still change. Only those whose model and
effort are offered now are shown. A preset sets no model for sub-agents. In the
terminal client, type the preset's name in the **Preset** field; a model or
effort you also type wins.

## Saved file versions

Claude Code keeps a copy of a file before it edits it. The **Versions** tab of a
session (**V** in the terminal client), headed **Saved file versions**, lists the files that
session edited, newest first, with the time of each saved version. Choose a file
to see what changed between its last two versions, or pick any two. Added lines
start with `+` and removed lines with `-`. The tab only reads: it restores and
deletes nothing. It is not the **Checkpoints** tab of an execution, which is a
hand-over note.

It needs the **control** permission, like the transcript. Secrets and home
folders are masked, so a change inside a masked value does not show. Masking
works on known shapes of secrets, so do not treat a diff as safe to publish. A
very large file is not compared, a long diff is cut with a line saying how much
was left out, and a file that is not text is not shown. In a file where the same
lines repeat thousands of times, a whole stretch may show as changed. When only
the line endings changed, or changed too, the tab says it in a sentence.

The tab says so when no version was saved, when saved versions cannot be matched
to a file, when the tool of the session saves none (only Claude Code does
today), and when the account folder is not on this computer.

## Resuming

**Resume** reopens the session, prepares a brief of what changed and opens a
terminal. A lost session cannot be resumed, and neither can a headless one: hand
it off instead. **Close** closes an open session.

```
archeus sessions [--project <p>] [--mission <m>]
archeus resume <session> [--model <m>] [--effort <e>]
```

In the terminal client the keys are **R** (resume), **C** (close) and **H**
(hand off).

## Handing off

A hand-off starts a new session that carries the work on. The old session is not
changed. It needs a mission or a readable transcript; otherwise there is nothing
to hand over.

On the session page use **Hand off to another harness…**: choose the target
harness, and if you want an account, a model (by that harness's own name) and a
reason, then press **Hand off**.

```
archeus handoff <session> --to <harness> [--account <a>] [--model <m>] [--effort <e>]
```

A resume or hand-off that had not started when Core was restarted is dropped.
Ask again.

## Executions and their output

Open a mission, go to the **Now** tab and follow the "attempt" link of a task.
The list shows the state, harness, model, account and why the attempt ended.

| State | Meaning |
|---|---|
| Starting, Running | The agent is starting or working. |
| Awaiting approval | It waits for your answer. |
| Pausing, Paused | It is stopping at the next tool call, or stopped. |
| Handing off, Handed off | The work is moving to a new attempt. |
| Stopping, Killed | It is being stopped, or was. |
| Exited ok — not verified | It finished. Its result has not been checked yet. |
| Ended error | It ended with an error. |
| Ended: approval rejected | You rejected what it asked for. |
| Lost — Core is reconciling | Core lost track of the process and is checking. |
| Abandoned | It was given up. |

The **Output** tab shows the last 200 events. It is updated when Archeus records
a change to the execution, so it can be behind what the agent is doing. The
**Checkpoints** tab holds the summary Archeus makes when a run that started
ends.

**Stop** kills the agent's process; the mission then waits for you. **Hand off**,
on a running execution, moves the work to a new attempt. Archeus also hands off
on its own when the agent's context is nearly full.

`archeus executions` does not list executions. It manages what an execution is
allowed to inherit from your own setup.

## When an account reaches its limit

| What happens | What Archeus does |
|---|---|
| The provider refuses because of a limit | The account shows **Limited** until the reset time. If no time is given, one hour. |
| Usage reaches the account's allocation ceiling | No more work runs past it. |

In both cases running work on that account is handed off and continues in a new
attempt, on whichever account can take it. These stops do not use up the task's
attempts. If the account has no settings for use in Archeus, the work is stopped
instead.

If no other account can take it, what happens depends on the account's
**Fallback** setting:

| Fallback | Meaning |
|---|---|
| yes | Work may run there past the ceiling. |
| ask me first | You get an approval. The mission waits. |
| never | It does not run there. |

An account at 100 % of its limit is not used as a fallback. When nothing can run
a task, the mission is Blocked and Attention says "No resource can run this
mission", with the reset time when it is known. After the limit resets, press
**Resume**.

Set this under **Control → Resources → Change this account's policy…**: priority
(lower is tried first), allocation ceiling, reserves, fallback, budgets for
tokens per day, cost per day and attempts at once, and which projects may use
the account. Press **Save policy**.

To see usage:

```
archeus top --once [--by account|mission|pass]
```

## Worktrees of a repository

A project's page lists, for each of its repositories, its git worktrees: each
one's name and branch, how many files changed, how many commits it is ahead of
and behind the main worktree (the main one: against its upstream), whether an
execution or an open session works there, and which worktrees changed the same
files. In the terminal, choose Worktrees on the project's page. When there are
more than 32, the most recently used are listed.

Open a worktree to read its changes in one of three ways: the working tree (not
staged, with new files named), what is staged, or the branch's commits against
the main worktree. Reading changes nothing. Secrets and home folders are masked,
and reading needs the `control` scope.

**Merge into _branch_**, on a worktree that is not the main one, brings that
worktree's committed work into the branch checked out in the repository's main
worktree, as one merge commit. It needs the `admin` scope, from any device. It
first says both branches, how many commits and files it takes, how many files are
not committed there and so stay behind, and that nothing is pushed. The commit is
made as Archeus and its message names the source branch; **the repository's hooks
do not run**, and it is not signed. Nothing is pushed, and the worktree and its
branch are not removed. If a branch or commit has moved since you looked, nothing
is done. Conflicts are named and nothing is changed: resolve them in a terminal.
To judge a merge, git does run in the two checkouts, and it may add objects to
the repository's store; no file, branch or index is changed until you confirm.
Archeus makes the commit from exactly what it showed and then only moves the
branch to it, so git stops if a file is in the way or was changed meanwhile, and
the answer says nothing was changed. If git does not finish as asked, the answer
says the outcome is not confirmed: look with `git status` and `git log` before
anything else.

Git runs here with the repository's own settings only. Your own `core.autocrlf`
and `core.eol` are read and applied where the repository sets none, so line
endings come out as your git writes them. Everything else Archeus would write
differently from your git it refuses, and says why: tracked changes or an
unfinished merge, rebase, cherry-pick, revert or bisect in the main worktree; a
file that git does not track (an ignored one too) where the merge would write; a
`.gitattributes` filter (Git LFS among them), `ident`, `working-tree-encoding`
or line-ending rule that changes what is written, or a `merge` rule for a file
both branches changed; your own global or system attributes files when they set
any of these; a file name Windows cannot safely hold; a path too long for your
git without `core.longpaths` in the repository; a main worktree that is not in a
folder of the project (add that folder first); a submodule or nested repository;
a worktree that an execution or an unfinished mission uses; and, for now, any
computer that is not Windows. Where your global
or system settings take in a file under a condition (`includeIf`), Archeus cannot
tell whether it holds here: it refuses when that file sets line endings or an
attributes file, takes in another file, or cannot be read.
A file that is not there is skipped, as git skips it.
It also refuses when the repository's own `core.attributesFile`, or a
`.gitattributes` that git does not track in or above a folder the merge writes
into, has such rules.

**Review these changes**, under a comparison, makes one model call of Archeus's
own, without tools, on the masked text you see (at most 60,000 characters). The
project's `CLAUDE.md` (at most 8,000) goes with it only when the asking device
holds `admin`, the scope that reading it needs, because an answer can quote it; a
review made with it is likewise read only with `admin`, and another device is told
that it exists and when, and sees the newest one made without it. It lists what the model is at least
80% sure of, by severity, with file and line. That is a machine's opinion, not an
approval, and nothing it says starts, approves or changes anything. The answer
says what was not sent. It needs the `control` scope, an account you have
permitted for Archeus's own calls, and is made at most 10 times a day for each
project. The last review of each worktree and comparison is kept as long as
Core's events are (180 days), says when the changes have moved since, and
nothing is written into the repository.

The list does not count new files that were never added, so they are also not in
its count of shared files. The working tree comparison finds them itself,
leaving out ignored files. Only `.gitignore` files and the repository's own
`info/exclude` count as ignore rules, here and when Archeus commits what a run left
behind: a file that git's setting `core.excludesFile` names is not read. A link, and a folder that holds its own `.git`, is
named and not entered, and so is a file that cannot be compared (a name that is
no file's, one too large to hash, or a file with more than one name, a hard link).
A folder whose name ends in a dot or a space is named and not looked into. It does
not compare submodules: a checked-out one is named as not compared, so its
worktree's count reads "or more"; the staged and branch comparisons show a changed
submodule pointer. A tool that hard links tracked files makes each one that has to
be read named this way, never shown or called deleted. A file whose size and time are
as the index has them is not read and counts as unchanged; the file itself is asked for
both, because a folder's listing can be behind. When time runs out before every one was
asked, the count reads "or more" and the comparison says so.

Nothing outside the repository is shown. A folder inside a worktree that is a
junction or link is named and not looked into. A worktree that is gone, bare, on
a network path, behind a link, or that git cannot read says so. So does a
repository whose git folder holds a link, or that borrows objects from another
one (`objects/info/alternates`). A repository whose own git settings include
another file is not read, and neither is one whose folder, `.git` or git directory
belongs to another user (git's own rule, with no `safe.directory` exceptions; a
file system that records no owner, such as FAT, fails it). A network path is never
looked at. Lists and diffs are
bounded, and say where they stopped; a repository too large to read says that.

For the list and the comparisons git is never given a worktree's folder: it reads the repository's objects and
index, and Archeus reads the files itself. It runs with the repository's own
settings only, so none of your global git settings apply. A file whose line
endings alone differ does not count as changed; the comparison says that they
differ, unless git wrote them that way itself. While a list or a comparison runs,
Archeus holds the repository's configuration file, so a `git config` run at that
moment can fail and has to be run again. This works on Windows; elsewhere the page says Archeus reads
worktrees on Windows only for now.
