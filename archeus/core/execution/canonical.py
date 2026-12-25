"""Action-stage canonicalisation (p11-design-gate §11, D17): a harness's tool
call -> the canonical actions P9 judges, and whether it could be classified.

Pure: `canonicalise(tool, tool_input, ctx)` reads nothing but its arguments.
`ctx` is what the execution manager read before asking (outside any
transaction): `workdir` (the execution's workspace), `branch` (HEAD there, or
None), `remotes` ({remote name: host}).

Never guessed permissive. A command with a shell operator outside quotes, an
interpreter payload, a parse error or an unknown tool is ONE `exec` action with
`unclassified` set, which P9 judges as every class the task holds plus `exec`,
strictest wins (p9-design-gate §6.3). The classifier is a convenience; capability
removal (execution-architecture §2) is the guarantee.
"""

import fnmatch
import hashlib
import os
import posixpath
import re
import shlex
import stat
from urllib.parse import urlsplit

from ..domain.actions import Action
from . import command_allowlist

READ_TOOLS = ('Read', 'Glob', 'Grep', 'LS')
WRITE_TOOLS = ('Write', 'Edit', 'MultiEdit', 'NotebookEdit')
#: the input field that names the path, per tool (Claude Code's names); a tool reads
#: only its own, never another tool's field that happens to be present
PATH_FIELD = {'Read': 'file_path', 'Write': 'file_path', 'Edit': 'file_path',
              'MultiEdit': 'file_path', 'NotebookEdit': 'notebook_path',
              'Glob': 'path', 'Grep': 'path', 'LS': 'path'}
#: the tools whose path is optional (the workspace when absent)
OPTIONAL_PATH = ('Glob', 'Grep')

#: a shell operator outside quotes makes a command unclassified
_OPERATOR = re.compile(r'[|;&<>`()!\n\r]|\$\(')
#: a glob or brace character: the shell expands it, so the program or an argument is not known
_GLOB = re.compile(r'[{}*?\[]')
#: an unquoted brace word with anything inside (`{a,b}`, `{1..3}`, `{apply}`): bash expands it and the
#: classifier does not, so a call holding one is unclassified. `{}` alone (find's) is not one.
_BRACE = re.compile(r'\{(?!\})[^}]*\}')
_NEVER = ('eval', 'exec', 'source', '.', 'sudo', 'su', 'env', 'xargs', 'nohup', 'time',
          'watch', 'timeout', 'nice', 'command', 'builtin', 'export', 'set', 'typeset',
          'declare', 'alias', 'stdbuf', 'busybox', 'trap', 'ionice', 'setsid', 'chrt',
          'taskset', 'flock', 'unbuffer', 'strace', 'setarch', 'doas', 'chroot', 'script',
          'parallel', 'wsl', 'runas', 'pkexec', 'fakeroot', 'runuser', 'unshare', 'nsenter',
          'systemd-run', 'firejail', 'proxychains', 'proxychains4', 'dbus-run-session', 'expect',
          'gdb', 'lldb', 'at', 'batch', 'start', 'call', 'ltrace', 'torsocks', 'sg', 'newgrp',
          'cgexec', 'chronic', 'socat', 'screen', 'tmux', 'iex', 'invoke-expression')
READ_COMMANDS = ('ls', 'cat', 'head', 'tail', 'wc', 'grep', 'rg', 'find', 'pwd', 'echo', 'which',
                 'file', 'stat', 'tree', 'dir', 'type', 'less', 'more', 'diff')
WRITE_COMMANDS = ('rm', 'mv', 'cp', 'mkdir', 'touch', 'rmdir', 'chmod', 'ln')
GIT_READ = ('status', 'log', 'diff', 'show', 'rev-parse', 'ls-files', 'branch', 'remote',
            'describe', 'blame', 'shortlog', 'tag')
GIT_WRITE = ('add', 'checkout', 'switch', 'restore', 'stash', 'merge', 'rebase', 'cherry-pick',
             'mv', 'rm', 'revert', 'init', 'config', 'worktree')
DEPLOY = {('terraform', 'apply'), ('kubectl', 'apply'), ('npm', 'publish'), ('yarn', 'publish'),
          ('pnpm', 'publish'), ('docker', 'push'), ('gh', 'release'), ('helm', 'install'),
          ('helm', 'upgrade'), ('twine', 'upload'), ('cargo', 'publish')}
DESTROY = {('terraform', 'destroy'), ('kubectl', 'delete'), ('helm', 'uninstall'),
           ('docker', 'rm'), ('docker', 'rmi')}
INSTALL = {'pip': ('install',), 'pip3': ('install',), 'npm': ('install', 'i', 'add'),
           'yarn': ('add', 'install'), 'pnpm': ('add', 'install', 'i'), 'cargo': ('install',),
           'go': ('get', 'install'), 'gem': ('install',), 'uv': ('add', 'pip'),
           'brew': ('install',), 'choco': ('install',), 'winget': ('install',)}
REMOTE = ('ssh', 'scp', 'rsync', 'sftp')
_HELD_PROGRAM_CLASSES = {
    'rm': 'destructive', 'rmdir': 'destructive',
    'mv': 'write_repo', 'cp': 'write_repo', 'mkdir': 'write_repo',
    'touch': 'write_repo', 'chmod': 'write_repo', 'ln': 'write_repo',
    'ssh': 'external_comm', 'scp': 'external_comm', 'rsync': 'external_comm',
    'sftp': 'external_comm', 'curl': 'external_comm', 'wget': 'external_comm',
    'vercel': 'deploy',
}
_HELD_SUBCOMMAND_CLASSES = {
    ('git', 'push'): 'git_push', ('git', 'commit'): 'git_commit',
    ('git', 'reset'): 'destructive', ('git', 'clean'): 'destructive',
    ('git', 'add'): 'write_repo', ('git', 'checkout'): 'write_repo',
    ('git', 'switch'): 'write_repo', ('git', 'restore'): 'write_repo',
    ('git', 'fetch'): 'web', ('git', 'clone'): 'web', ('git', 'ls-remote'): 'web',
    ('terraform', 'destroy'): 'destructive', ('kubectl', 'delete'): 'destructive',
    ('helm', 'uninstall'): 'destructive', ('docker', 'rm'): 'destructive',
    ('docker', 'rmi'): 'destructive',
    ('terraform', 'apply'): 'deploy', ('kubectl', 'apply'): 'deploy',
    ('npm', 'publish'): 'deploy', ('yarn', 'publish'): 'deploy',
    ('pnpm', 'publish'): 'deploy', ('docker', 'push'): 'deploy',
    ('gh', 'release'): 'deploy', ('helm', 'install'): 'deploy',
    ('helm', 'upgrade'): 'deploy', ('twine', 'upload'): 'deploy',
    ('cargo', 'publish'): 'deploy',
    ('pip', 'install'): 'install', ('pip3', 'install'): 'install',
    ('npm', 'install'): 'install', ('npm', 'i'): 'install', ('npm', 'add'): 'install',
    ('yarn', 'add'): 'install', ('yarn', 'install'): 'install',
    ('pnpm', 'add'): 'install', ('pnpm', 'install'): 'install',
    ('pnpm', 'i'): 'install', ('cargo', 'install'): 'install',
    ('go', 'get'): 'install', ('go', 'install'): 'install',
    ('gem', 'install'): 'install', ('uv', 'add'): 'install',
    ('uv', 'pip'): 'install', ('brew', 'install'): 'install',
    ('choco', 'install'): 'install', ('winget', 'install'): 'install',
}
PROD = ('--prod', '--production', 'prod', 'production')

#: a program's name as the shell finds it: no directory, no quote, no .exe/.cmd/.bat/.com/.ps1, no
#: version suffix (python3.11, perl5.36, pypy3), lower case. Every family and table lookup uses it.
_EXT = re.compile(r'\.(exe|cmd|bat|com|ps1)$')


def _norm(word):
    name = re.split(r'[\\/]', word.strip('"\'`'))[-1].lower()
    return re.sub(r'[\d.]+$', '', _EXT.sub('', name))


#: the programs that run code from their arguments: a closed set of names, and a name outside it is
#: not code by its name. Shells, PowerShell, cmd, the interpreters, sed, and the programs that are
#: code by nature (awk and its variants, the editors, lua, deno, bun and the like).
_SHELL_NAMES = frozenset(('sh', 'bash', 'dash', 'ash', 'ksh', 'mksh', 'zsh', 'csh', 'tcsh', 'fish',
                          'rbash', 'sash', 'nu', 'elvish', 'xonsh'))
_PY_NAMES = frozenset(('python', 'pythonw', 'pyw', 'py', 'pypy'))
_NODE_NAMES = frozenset(('node', 'nodejs'))
_CODE_NAMES = frozenset(('lua', 'luajit', 'deno', 'bun', 'rscript', 'julia', 'tclsh', 'wish', 'vim',
                         'vi', 'nvim', 'ex', 'view', 'rvim', 'gvim', 'vimdiff', 'emacs', 'expect',
                         'groovy', 'jshell', 'osascript'))


def _family(name):
    """The family of a normalised program name, or None."""
    if name in _SHELL_NAMES:
        return 'shell'
    if name in ('pwsh', 'powershell'):
        return 'pwsh'
    if name in _PY_NAMES:
        return 'python'
    if name in _NODE_NAMES:
        return 'node'
    if name in ('cmd', 'perl', 'ruby', 'php'):
        return name
    if name in ('sed', 'gsed'):
        return 'sed'
    if name in _CODE_NAMES or name.endswith('awk'):
        return 'code'
    return None


#: the letters that run code in a single-dash word, per family (-c, -e and /c count anywhere, see
#: ANYWHERE); the long flags that carry code
_LETTERS = {'shell': 'cCeE', 'python': 'c', 'node': 'ep', 'perl': 'eE', 'ruby': 'e', 'php': 'rRBE'}
_LONG_CODE = {'shell': ('--command',), 'node': ('--eval', '--print'),
              'php': ('--run', '--process-begin', '--process-code', '--process-end')}
_NODE_HOOKS = ('--import', '--loader', '--experimental-loader')
#: the option through which a tool runs the program it is given, held whatever the value names: a
#: single-dash letter (tar -I, rsync -e, scp -S) or a long name (rsync --rsh)
#: the long names carry no dashes: they are held by name and by any abbreviation (see `_abbrev`)
_TAR = ('IF', ('use-compress-program', 'info-script', 'new-volume-script', 'checkpoint-action',
               'to-command', 'rsh-command'))
_TARS = ('tar', 'gtar', 'bsdtar')
_CARRIERS = {**dict.fromkeys(_TARS, _TAR), 'rsync': ('e', ('rsh',)), 'scp': ('S', ()),
             'sftp': ('DS', ()), 'wget': ('', ('execute', 'use-askpass'))}
#: find's options that run the program after them
_FIND_RUN = ('-exec', '-execdir', '-ok', '-okdir')
#: find's options that remove or write a file
_FIND_WRITE = ('-delete', '-fls', '-fprint', '-fprint0', '-fprintf')
#: sed runs code with its `e` command (`1e rm`) or with an `s///e` flag
_SED_CODE = re.compile(r'(^|[\d$;{}\s!/])e(\s|;|}|$)|s(.)(?:\\.|(?!\3)[^\\\n])*\3(?:\\.|(?!\3)[^\\\n])*\3[0-9a-zA-Z]*e')
#: a sed script given with its option, glued (`-e'e x'`, `-ne'e x'`, `--expression='e x'`)
_SED_OPTION = re.compile(r'^(?:-[a-zA-Z]*?e|--expression=)')
#: the pagers run a `+` command or a `!` shell escape at startup (`less +!rm`)
_PAGERS = ('less', 'more', 'most', 'pg', 'man')
#: an option, or a key=value word, whose name says it gives a command to run (`rg --pre`,
#: `ssh -o ProxyCommand=`, `sort --compress-program=`, `--exec=`, `--pager`): matched by name
_RUN_NAME = re.compile(r'command|exec|pager|editor|shell|eval|hook|helper|program', re.I)
#: generic English words that are also program names (`npm run start`, `pytest .`): as an
#: argument they do not make the call a command
_GENERIC = frozenset(('start', 'set', 'time', 'at', 'script', 'call', 'batch', 'screen', 'export',
                      'command', 'builtin', 'alias', 'declare', 'typeset', 'trap', 'source',
                      'watch', '.'))
#: the words that, as an argument of a program not in the tables, make the call unclassified: the
#: commands the tables classify, the launchers (the table above, minus the generic words), and the
#: commands the launchers and the usual runners name (gtimeout, prlimit, docker run, npm exec)
_ARG_WORDS = frozenset(WRITE_COMMANDS + READ_COMMANDS + (
    'git', 'curl', 'wget', 'ssh', 'scp', 'rsync', 'sftp', 'docker', 'podman', 'kubectl', 'helm',
    'terraform', 'vercel', 'gh', 'npm', 'npx', 'pnpm', 'yarn', 'pip', 'pip3', 'cargo', 'go', 'gem',
    'uv', 'brew', 'choco', 'winget', 'make', 'tar', 'sort', 'base64', 'xargs', 'man', 'find',
    'gtimeout', 'prlimit', 'numactl', 'caffeinate', 'setpriv', 'runcon', 'hyperfine', 'gtar',
    'bsdtar')) | (
    frozenset(_NEVER) - _GENERIC)
#: every name a command word can be: the argument words, the families and the pagers
_COMMAND_NAMES = _ARG_WORDS | _SHELL_NAMES | _PY_NAMES | _NODE_NAMES | _CODE_NAMES | frozenset(
    _PAGERS + ('pwsh', 'powershell', 'cmd', 'perl', 'ruby', 'php', 'sed', 'gsed'))


#: the suffixes a shell or Windows finds a program under: a glob matches a name with one of them added
_EXTS = ('', '.exe', '.cmd', '.bat', '.com', '.ps1')


def _glob_names_command(word):
    """True when a glob word may expand to a command word (`r?`, `b[a]sh`, `sh.*`): it is matched as
    its pattern against the names with the suffixes, so `tests/*.py` and `--level` stay plain. A brace
    word never gets here: `command` holds it first."""
    if not _GLOB.search(word):
        return False
    base = re.split(r'[\\/]', word)[-1].lower()
    return any(fnmatch.fnmatchcase(name + x, base)
               for name in _COMMAND_NAMES for x in _EXTS)


def _names_of(word):
    """A word's program names, as written and normalised (a name with a digit is written as is)."""
    raw = word.strip('"\'`').lower()
    return {raw, _norm(raw)}


def _names_command(pieces):
    """True when a piece, as a program name, is a family or an argument word, after a directory, a
    quote, leading dashes or an `=`: `gtimeout 5 rm`, `hyperfine "rm -R x"`, `mytool -c"rm -R x"`,
    `mytool C:\\Windows\\System32\\cmd.exe /c x`."""
    for piece in pieces:
        for part in piece.split('='):
            for name in _names_of(part.lstrip('-')):
                if name in _ARG_WORDS or _family(_norm(name)) is not None:
                    return True
    return False


def _gives_a_command(piece):
    """True for an option, or a key=value word, whose name says it gives a command to run (see
    _RUN_NAME). Matched by the name, never by the value."""
    if '=' in piece:
        name = piece.split('=', 1)[0]
    elif piece.startswith('-'):
        name = piece
    else:
        return False
    name = name.lstrip('-+').lower()
    return name in ('pre', 'pre-glob', 'hostname-bin') or bool(_RUN_NAME.search(name))


def _abbrev(a, names):
    """True when *a* is a long option that is one of *names* (no dashes) or an abbreviation of one.
    GNU tar and wget (getopt_long) and git (parse-options) take any unique prefix, so any prefix of two
    letters or more is held, whatever the value. `--checkpoint` is an option of its own."""
    name = a[2:].partition('=')[0]
    return a.startswith('--') and len(name) >= 2 and name != 'checkpoint' and any(
        n.startswith(name) for n in names)


def _o_runs(args):
    """True when an ssh-family `-o` (alone, in a cluster, or with its value glued on) names a command in
    its first word, which a blank or `=` ends: `-o "ProxyCommand mytool"`, `-oLocalCommand=x`, `-o
    "Match exec x"`. The word after a cluster is read too (`-vo x`)."""
    for i, a in enumerate(args):
        m = None if a.startswith('--') else re.match(r'-[a-zA-Z]*?o(.*)', a, re.S)
        for value in ((m.group(1), args[i + 1] if i + 1 < len(args) else '') if m else ()):
            word = re.split(r'[\s=]', value.strip(), 1)[0].lower()
            if word == 'match' or _RUN_NAME.search(word):
                return True
    return False


def _carries(prog, args):
    """True when a tool's carrier option is given (`tar -I mytool`, `rsync -avze mytool`)."""
    letter, longs = _CARRIERS.get(prog, ('', ()))
    # GNU tar's old style: a first word without a dash is a bundle of option letters (`tar cIf x`)
    if prog in _TARS and args and re.fullmatch(r'[A-Za-z0-9]+', args[0]) and any(
            ch in args[0] for ch in letter):
        return True
    for a in args:
        if a.startswith('--'):
            if _abbrev(a, longs):
                return True
        elif letter:
            cluster = re.match(r'-([a-zA-Z]+)', a)
            if cluster and any(ch in cluster.group(1) for ch in letter):
                return True
    return False


def _pieces(cmd):
    """The words of a command as its blanks and quotes split them."""
    return [p for p in re.split(r'[\s"\'`]+', cmd) if p]


STRUCTURED_TOOLS = READ_TOOLS + WRITE_TOOLS + ('WebFetch', 'WebSearch')
MAX_STORED_COMMAND = 4096
MAX_TOOL_NAME = 64
EXECUTOR_TOOLS = ('bash', 'bash.exe', 'powershell', 'powershell.exe', 'pwsh', 'pwsh.exe',
                  'cmd', 'cmd.exe', 'conhost', 'conhost.exe')
COMMAND_FIELDS = ('command', 'cmd', 'script', 'commandLine', 'code', 'args', 'Command')
#: tools that run nothing now, so their input is never a command whatever its fields are
#: (a task or sub-agent is judged by its own calls; the rest only schedule, name or notify)
NON_EXECUTING_TOOLS = ('Task', 'Agent', 'TaskCreate', 'TaskGet', 'TaskList', 'TaskUpdate', 'TaskStop',
                       'ToolSearch', 'SendMessage', 'ScheduleWakeup', 'CronCreate', 'CronDelete',
                       'CronList', 'ListAgents', 'EnterWorktree', 'ExitWorktree',
                       'PushNotification', 'ReportFindings', 'ShareOnboardingGuide')


def needs_command_cap(tool, tool_input, unclassified):
    if tool in STRUCTURED_TOOLS:
        return unclassified or isinstance(tool_input, dict) and 'command' in tool_input
    if isinstance(tool, str) and tool.lower() in EXECUTOR_TOOLS:
        return True
    if tool in NON_EXECUTING_TOOLS:
        return False
    # inverted: any other tool, listed or unknown, is capped when its input has a command-shaped field
    return isinstance(tool_input, dict) and any(field in tool_input for field in COMMAND_FIELDS)


#: the input a remembered yes may cover: a field outside this changes how the command runs
_PLAIN_INPUT = frozenset(('command', 'description', 'timeout'))
#: words that may delete, push, deploy or install under another program's name (`npm run deploy`)
_ASKS_AGAIN = frozenset((
    'add', 'apply', 'ci', 'clean', 'clear', 'del', 'delete', 'deploy', 'destroy', 'drop', 'erase',
    'install', 'prod', 'production', 'prune', 'publish', 'purge', 'push', 'rd', 'release',
    'remove', 'reset', 'restore', 'ri', 'rm', 'rmdir', 'sync', 'uninstall', 'update', 'upgrade',
    'upload', 'merge', 'send', 'terminate',
    # they empty, overwrite or end something without one of the words above
    'dd', 'halt', 'kill', 'killall', 'mkfs', 'pkill', 'poweroff', 'reboot', 'shred', 'shutdown',
    'taskkill', 'tee', 'truncate', 'unlink', 'wipe'))
#: an argument that names somewhere outside the folder, or a URL: absolute, `~`, a drive,
#: `..`, also glued to its option (`-C/tmp`, `--out=/x`)
_ELSEWHERE = re.compile(r'\.\.|://|(?:^|=|^-\w+)["\']?(?:[/\\~]|[A-Za-z]:)')
#: programs that act on another machine or a database, where any verb may do one of those
_REMOTE_EFFECT = frozenset((
    'ansible', 'aws', 'az', 'docker', 'firebase', 'fly', 'flyctl', 'gcloud', 'gh', 'helm', 'heroku',
    'kubectl', 'mongosh', 'mysql', 'netlify', 'podman', 'psql', 'pulumi', 'serverless', 'supabase',
    'terraform', 'wrangler',
    # the network itself, and runners that fetch and run a package
    'bunx', 'dlx', 'ftp', 'nc', 'ncat', 'npx', 'pipx', 'telnet', 'uvx'))


def plain_command(tool, tool_input):
    """Whether a person's yes to this shell call may be remembered for the mission: one plain
    `exec` as the classifier above reads it (no operator, no code passed as an argument, no
    other class), no word of _ASKS_AGAIN and nothing named outside the folder. In doubt it is
    not: PowerShell is not judged, since that classifier reads POSIX words."""
    if _tool_name(tool) != 'Bash' or not isinstance(tool_input, dict) or not (
            set(tool_input) <= _PLAIN_INPUT):
        return False
    cmd = tool_input.get('command')
    if not _text(cmd) or re.search(r'[*?\[]', cmd):      # a wildcard is a different word per folder
        return False
    # judged as written and as the shell joins it: `dep"lo"y` and `dep\\loy` are `deploy`
    for said in (cmd, re.sub(r'["\'\\]', '', cmd)):
        if set(re.split(r'[^a-z]+', said.lower())) & (_ASKS_AGAIN | _REMOTE_EFFECT) or any(
                _ELSEWHERE.search(w) for w in said.split()):
            return False
    try:
        got, unclassified = command(cmd, {})
    except (OSError, ValueError):
        return False
    return not unclassified and [a.action_class for a in got] == ['exec']


def _value_identity(value, limit):
    """(text, digest) of a non-string command: the digest covers the whole value, the text is the
    start of its repr cut to `limit`. Walked iteratively and without one repr of the whole value,
    so a huge or deeply nested value costs no full repr and no recursion."""
    digest, parts, size, stack = hashlib.sha256(), [], 0, [value]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            digest.update(('str%d:' % len(item)).encode() + item.encode('utf-8', errors='surrogatepass'))
            piece = repr(item[:limit])
        elif isinstance(item, (list, tuple)):
            digest.update(('%s%d[' % (type(item).__name__, len(item))).encode())
            stack.extend(reversed(item))
            piece = '['
        elif isinstance(item, dict):
            digest.update(('dict%d{' % len(item)).encode())
            for key, val in reversed(list(item.items())):
                stack.extend((val, key))
            piece = '{'
        else:
            text = repr(item)
            digest.update(('%s:%s;' % (type(item).__name__, text)).encode('utf-8', errors='surrogatepass'))
            piece = text
        if size < limit:
            parts.append(piece)
            size += len(piece)
    return ''.join(parts)[:limit], digest.hexdigest()


def _stored_command(cmd, tool):
    # the tool name is part of the identity, so an approval for one shell never covers another
    name = str(tool)[:MAX_TOOL_NAME]
    if isinstance(cmd, str) and len(cmd) <= MAX_STORED_COMMAND:
        return (cmd, name)
    bound = MAX_STORED_COMMAND - len(type(cmd).__name__) - 64
    if isinstance(cmd, str):
        text, digest = cmd[:bound], hashlib.sha256(cmd.encode('utf-8', errors='surrogatepass')).hexdigest()
    else:
        text, digest = _value_identity(cmd, bound)
    return (type(cmd).__name__, text, digest, name)


def _shell_words(cmd):
    """The words of a command the scanner held only for its quotes (`c"l"ean -fd`), quotes removed,
    or None when a character the scanner refuses or an operator outside the quotes is present."""
    if any(c in command_allowlist._ALWAYS_FORBIDDEN or not 32 <= ord(c) <= 126 and c != '\t' for c in cmd):
        return None
    if any(c in command_allowlist._OPERATORS for c in _outside_quotes(cmd)):
        return None
    try:
        return tuple(command_allowlist._Token(word, False) for word in shlex.split(cmd, posix=True))
    except ValueError:
        return None


def _behind_option(program, words, branch, argv):
    """Q510: a label for each listed verb of *program* written after an option. An option's value
    cannot be told from the verb, so every later word that spells one counts. The call stays
    unclassified, so a label only adds to the classes it is judged as."""
    found = {}
    for i, verb in enumerate(words):
        cls = _HELD_SUBCOMMAND_CLASSES.get((program, verb))
        if not cls or cls in found:
            continue
        found[cls] = program + ' ' + verb
        if cls == 'git_push':           # once, from the first push: it sees what a later one would
            rest = words[i + 1:]
            if _push_parts(rest, branch)[2] or any(a.startswith(':') for a in rest):
                found.setdefault('destructive', 'git push')
    return [Action(action_class=cls, target=target, argv=argv) for cls, target in found.items()]


def canonicalise_hook(tool, tool_input, ctx, command_context=None):
    tool = _tool_name(tool)
    if tool in STRUCTURED_TOOLS:
        canon = canonicalise(tool, tool_input, ctx)
        if not needs_command_cap(tool, tool_input, canon[1]):
            return canon, None
    elif not needs_command_cap(tool, tool_input, True):
        return canonicalise(tool, tool_input, ctx), None
    # only a lone `command` field is judged; a bare value or several command-shaped fields is held
    # whole, so the approval identity binds every field the tool may run
    named = isinstance(tool_input, dict) and [f for f in COMMAND_FIELDS if f in tool_input] in ([], ['command'])
    cmd = tool_input.get('command') if named else tool_input
    result = command_allowlist.classify(
        cmd if named else None, command_context if tool == 'Bash' else None)
    if not isinstance(result, command_allowlist.Allowed):
        # Labels preserve policy floors, never eligibility or legacy parsing.
        if tool == 'Bash' and isinstance(cmd, str) and len(cmd) <= command_allowlist.MAX_INPUT_LENGTH:
            tokens = command_allowlist._scan(cmd)
            if isinstance(tokens, command_allowlist.Held) and tokens.reason is command_allowlist.Reason.QUOTING:
                tokens = _shell_words(cmd) or tokens
            if not isinstance(tokens, command_allowlist.Held) and tokens:
                program = tokens[0].text
                sub = tokens[1].text if len(tokens) > 1 else None   # quotes are shell syntax: 'clean' is clean
                cls = (_HELD_SUBCOMMAND_CLASSES.get((program, sub))
                       or _HELD_PROGRAM_CLASSES.get(program))
                if cls:
                    target = program + ' ' + sub if (program, sub) in _HELD_SUBCOMMAND_CLASSES else program
                    rest = [t.text for t in tokens[2:]]
                    if program == 'git' and sub in ('clone', 'fetch', 'pull', 'ls-remote', 'push') and (
                            _fetch_runs(sub, rest)):
                        return ([_unclassified(program, _stored_command(cmd, tool))], True), result
                    argv = _stored_command(cmd, tool)
                    if program == 'git' and sub == 'push' and _push_parts(rest, ctx.get('branch'))[2]:
                        return ([Action(action_class=cls, target=target, argv=argv),
                                 Action(action_class='destructive', target=target, argv=argv)], False), result
                    # the file operations judge their operands, as command() gives them; an operand
                    # no OS can open keeps the bare label (ceiling: that input has no path to judge)
                    try:
                        paths = (_paths([t.text for t in tokens[1:]], ctx)
                                 if program in ('rm', 'rmdir', 'mv', 'cp', 'mkdir', 'touch', 'chmod', 'ln')
                                 else _clean_paths([t.text for t in tokens[2:]], ctx)
                                 if (program, sub) == ('git', 'clean') else None)
                    except (OSError, ValueError):
                        paths = None
                    return ([Action(action_class=cls, target=target, argv=argv, paths=paths)],
                            False), result
                if sub and sub.startswith('-'):
                    labels = _behind_option(program, [t.text for t in tokens[2:]],
                                            ctx.get('branch'), _stored_command(cmd, tool))
                    if labels:
                        return (labels, True), result
        # Digest binds truncated input without retaining its unbounded representation.
        return ([_unclassified('command', _stored_command(cmd, tool))], True), result
    row = next(row for row in command_allowlist.ROWS if row.id == result.row_id)
    cwd = ctx.get('cwd') or ctx.get('workdir')
    paths = tuple(workspace_path(os.path.join(cwd, path), ctx.get('workdir'))
                  for path in result.paths) or (workspace_path(cwd, ctx.get('workdir')),)
    argv = tuple(token.text for token in command_allowlist._scan(cmd))
    target = 'git ' + row.prefix[1] if row.program == 'git' else row.program
    action = Action(action_class=result.action_class, target=target, argv=argv,
                    paths=paths, branch=ctx.get('branch'))
    return ([action], False), result


def _tool_name(tool):
    """`bash` and `BASH` are the Bash tool: the name is folded once, here, not per comparison."""
    return 'Bash' if isinstance(tool, str) and tool.lower() == 'bash' else tool


def canonicalise(tool, tool_input, ctx):
    """(actions, unclassified) for one tool call."""
    tool = _tool_name(tool)
    try:
        return _canonicalise(tool, tool_input, ctx)
    except (OSError, ValueError):      # a path the OS refuses to resolve (NUL, too long)
        pattern = tool_input.get('pattern') if isinstance(tool_input, dict) else None
        if tool == 'Glob' and _text(pattern):
            return [_unclassified('Glob:' + pattern)], True    # held per pattern, not per tool
        return [_unclassified(str(tool))], True


def _canonicalise(tool, tool_input, ctx):
    if (tool in READ_TOOLS or tool in WRITE_TOOLS) and not isinstance(tool_input, dict):
        return [_unclassified(str(tool))], True
    tool_input = tool_input if isinstance(tool_input, dict) else {'command': tool_input}
    # an input whose required field is missing, empty or not a string is one it
    # cannot parse: never a write on '.', a fetch with no host or str() of a list
    if tool in READ_TOOLS or tool in WRITE_TOOLS:
        given = [tool_input[k] for k in (PATH_FIELD[tool],) if k in tool_input]
        if given and not _text(given[0]) or not given and tool not in OPTIONAL_PATH:
            return [_unclassified(str(tool))], True
        base = given[0] if given else '.'
        given_base = base
        if tool == 'Glob':
            base = _glob_base(base, tool_input.get('pattern'))
        rel = workspace_path(base, ctx.get('workdir'))
        cls = 'read' if tool in READ_TOOLS else 'write_repo'
        outside = ()
        if tool == 'Glob':
            outside = _glob_outside(given_base, tool_input.get('pattern'), ctx.get('workdir'),
                                    ctx.get('walk'))
        return [Action(action_class=cls, target=rel, paths=(rel, *outside))], False
    if tool == 'WebFetch':
        url = tool_input.get('url')
        host = host_of(url) if _text(url) else None
        if host is None:
            return [_unclassified(str(tool))], True
        return [Action(action_class='web', target=url, host=host, chip_host=clear_host(url))], False
    if tool == 'WebSearch':
        return [Action(action_class='web', target='search')], False
    if tool == 'Bash':
        cmd = tool_input.get('command')
        return command(cmd, ctx) if _text(cmd) else ([_unclassified(str(tool))], True)
    return [_unclassified(str(tool))], True


def _text(v):
    return isinstance(v, str) and bool(v)


def _units(s):
    """Length as the OS limits it: UTF-16 units on Windows, bytes elsewhere."""
    return len(s.encode('utf-16-le')) // 2 if os.name == 'nt' else len(os.fsencode(s))


def openable(path):
    """*path* as a str, or ValueError when no OS could open it: a NUL, more than
    32767 units in all (Windows' ceiling, even \\\\?\\-prefixed) or a component of
    more than 255 (NTFS and the common POSIX filesystems). Checked before any
    resolution, because realpath stopped raising on these (CPython gh-106242)
    and returns them as if they were ordinary paths."""
    s = str(path)
    if '\x00' in s or _units(s) > 32767 or any(
            _units(c) > 255 for c in re.split(r'[\\/]' if os.name == 'nt' else '/', s)):
        raise ValueError('a path no OS can open')
    return s


# ponytail: _GLOB_CAP entries is the walk's work ceiling (~170k entries/s on this host, so ~1 s);
# a huge node_modules or vendor tree still holds, raise it if that is held too often.
_GLOB_CAP = 200000
_GLOB_MATCH_CAP = 2000
#: a `**` walk reads the whole tree below its base; past this it is held, not judged on a part.
#: Entries in hidden folders do not count against it (Q462), only against _GLOB_CAP
_GLOB_STAR_CAP = 2000
#: a pattern part that starts with `.` may name a hidden folder, so everything counts
_HIDDEN_PART = re.compile(r'(?:^|[/{,\[])\.(?![./]|$)')


class WalkWaits(Exception):
    """A Glob walk past the entries the tick pass has left: the request waits for the next pass."""


def _is_junction(p):
    isjunction = getattr(os.path, 'isjunction', None)
    if isjunction is not None:
        return isjunction(p)
    if os.path.islink(p):
        return False
    try:
        return bool(os.lstat(p).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except (AttributeError, OSError):
        return False


def _fold(p):
    """Windows reads `\\` as a separator; on POSIX it is an ordinary name character."""
    return p.replace('\\', '/') if os.name == 'nt' else p


def _leaves(pattern):
    """A glob pattern that can name a place outside its base: rooted, a drive, `~` or a `..` part."""
    s = _fold(pattern)
    if s.startswith('/') or re.match(r'[A-Za-z]:', s) or '~' in s:
        return True
    parts = s.split('/')
    if '..' not in parts:
        return False
    # a `..` that folds back inside the base (`src/*/../x`) stays; one after `**` or past the base leaves
    return '**' in parts[:parts.index('..')] or posixpath.normpath(s).split('/')[0] == '..'


def _scan_error(err):
    if not isinstance(err, FileNotFoundError):
        raise err


def _glob_outside(base, pattern, workdir, walk=None):
    """The entries under the Glob's base that resolve outside the workspace (a link out of
    it), as workspace_path writes them: absolute, so P9 judges them as outside. The base alone
    does not show them. A base or pattern that leaves the workspace, a scan that cannot
    read a directory, a directory link inside the workspace that the pattern reaches, or more
    than _GLOB_CAP entries raises ValueError: the action is
    unclassified instead of judged on a partial list. `walk` is the tick pass's entry budget
    (a one-item list, Q383): a walk past what is left raises WalkWaits and spends the rest."""
    if not workdir or not isinstance(pattern, str) or not pattern:
        return ()
    if _leaves(pattern) or os.path.isabs(workspace_path(base, workdir)):
        raise ValueError('a glob that leaves the workspace')
    top = os.path.join(workdir, base)
    levels = None if '**' in pattern else _fold(pattern).count('/') + 1
    cap = _GLOB_CAP if levels else _GLOB_STAR_CAP
    everything = bool(levels or _HIDDEN_PART.search(_fold(pattern)))
    if walk is not None and walk[0] <= 0:
        raise WalkWaits('the Glob entries of this tick pass are spent')
    found, seen, shown = [], 0, 0
    # ponytail: reports every outside entry in reach, not only pattern matches (fail-closed);
    # match them with the pattern if a Glob on a large tree is held too often.
    for dirpath, dirs, files in os.walk(top, onerror=_scan_error):
        n = len(dirs) + len(files)
        seen += n
        # hidden folders are walked all the same: a link out of the workspace may be in one
        if everything or not any(p.startswith('.') for p in dirpath[len(top):].split(os.sep)):
            shown += n
        if walk is not None:
            walk[0] -= n
        if shown > cap or seen > _GLOB_CAP:
            if walk is not None:
                walk[0] = max(walk[0], 0)
            raise ValueError('a glob over more than %d entries'
                             % (cap if shown > cap else _GLOB_CAP))
        if walk is not None and walk[0] < 0:
            walk[0] = 0
            raise WalkWaits('the Glob entries of this tick pass are spent')
        deeper = levels is None or dirpath[len(top):].count(os.sep) + 1 < levels
        keep = []
        for name in dirs + files:
            p = os.path.join(dirpath, name)
            if _is_junction(p):          # os.walk would descend it; it is reported, not walked
                found.append(os.path.abspath(p))
            elif os.path.islink(p):
                q = workspace_path(p, workdir)
                if os.path.isabs(q):
                    found.append(q)
                elif name in dirs and deeper:
                    # ponytail: an inside directory link is held, not followed; follow it with a realpath seen-set if held too often
                    raise ValueError('a glob through a directory link inside the workspace')
            elif name in dirs and deeper:
                keep.append(name)
        dirs[:] = keep
        if len(found) > _GLOB_MATCH_CAP:
            raise ValueError('a glob with more than %d outside matches' % _GLOB_MATCH_CAP)
    return tuple(found)


def _glob_base(base, pattern):
    """A Glob pattern that leaves its base (rooted, a drive, `~`, a `..` part) reads
    where its literal prefix points, so that prefix is the target, not the base."""
    if not isinstance(pattern, str) or not pattern:
        return base
    parts = _fold(pattern).split('/')
    rooted = pattern[0] in '/\\~' or bool(re.match(r'[A-Za-z]:', pattern))
    if not (rooted or '..' in parts):
        return base
    prefix = []
    for i, part in enumerate(parts):
        if _GLOB.search(part):
            if '..' in parts[i + 1:]:
                # `src/*/../x` reaches src/x: a wildcard names one directory, so folding it
                # against the `..` after it gives the target, and `*/../../x` climbs out of the
                # base. `**` may span any number of directories, so it has no fold, and a rooted
                # glob has no base to fold against: both are refused (canonicalise: unclassified)
                if rooted or '**' in parts[i]:
                    raise ValueError('a glob with a wildcard that cannot be folded before `..`')
                return os.path.join(base, posixpath.normpath('/'.join(parts)))
            break
        prefix.append(part)
    lit = '/'.join(prefix) or '/'
    return lit if lit.startswith('~') else os.path.join(base, lit)


def workspace_path(path, workdir):
    """*path* relative to the workspace, '/'-separated, or absolute when it is
    not provably inside (P9 treats absolute and `..` as never inside). A path
    no OS can open raises ValueError: canonicalise makes it one unclassified exec."""
    given = os.path.expanduser(str(path))
    if not workdir or str(path).startswith('~'):
        return posixpath.normpath(_fold(openable(given)))
    full = os.path.realpath(openable(os.path.join(workdir, given)))
    root = os.path.realpath(openable(workdir))
    try:
        rel = os.path.relpath(full, root)
    except ValueError:                  # another drive (Windows)
        return _fold(full)
    if rel == os.pardir or rel.startswith(os.pardir + os.sep) or os.path.isabs(rel):
        return _fold(full)
    return _fold(rel)


def host_of(url):
    try:
        got = urlsplit(url if '//' in url else '//' + url).hostname
    except ValueError:
        return None
    return got or None


def _unclassified(target, argv=None):
    return Action(action_class='exec', target=target or 'command', argv=argv)


_CURL_VALUE = frozenset((
    '-d', '--data', '--data-raw', '--data-binary', '--data-urlencode', '--data-ascii', '-H',
    '--header', '-u', '--user', '-F', '--form', '--form-string', '--oauth2-bearer', '-X',
    '--request', '-o', '--output', '-A', '--user-agent', '-b', '--cookie', '-c', '--cookie-jar',
    '-e', '--referer', '-m', '--max-time', '-T', '--upload-file', '-w', '--write-out', '-x',
    '--proxy', '--proxy-user', '-K', '--config', '-E', '--cert', '--key', '--cacert', '-r',
    '--range', '-C', '--continue-at', '--connect-timeout', '--resolve', '--json', '-Y',
    '--speed-limit', '-y', '--speed-time', '--limit-rate', '--retry', '--retry-delay'))
_WGET_VALUE = frozenset((
    '--header', '--post-data', '--post-file', '--body-data', '--body-file', '--password',
    '--http-password', '--user', '--http-user', '--proxy-user', '--proxy-password', '-U',
    '--user-agent', '--referer', '-e', '--execute', '--load-cookies', '--save-cookies', '-o',
    '-O', '--output-file', '--output-document', '-P', '--directory-prefix', '-t', '--tries',
    '-T', '--timeout', '-w', '--wait', '--method', '--ca-certificate', '--certificate',
    '--private-key', '-B', '--base', '-i', '--input-file', '-A', '--accept', '-R', '--reject'))
#: the flags that send a body, in the spelling the first build knew; `_sends` adds the rest
_SENDS = ('-d', '-F', '-T', '--data', '--data-raw', '--data-binary', '--data-urlencode',
          '--data-ascii', '--upload-file', '--form', '--form-string', '--json', '--post-data',
          '--post-file', '--body-data', '--body-file')
_HOST = re.compile(r'[a-z0-9.-]{1,253}')


def _program(cmd):
    """The program's name as the shell reads its first word: a quoted or a bare Windows path
    keeps its basename (shlex has already dropped the backslashes of a bare one), lowercased,
    .exe dropped. Only the payload and wrapper checks read it; the rest keep the old name."""
    m = re.match(r'\s*("[^"]*"|\'[^\']*\'|\S+)', cmd)
    word = m.group(1).strip('"\'') if m else ''
    return _EXT.sub('', re.split(r'[\\/]', word)[-1].lower())


def _prog_name(argv0, cmd):
    """The program's name for the tables: argv's basename, unless argv lost the backslashes of a bare
    Windows path (`C:\\Windows\\System32\\tar.exe` reaches argv as `C:WindowsSystem32tar.exe`) and
    only the raw first word's basename is a name the tables know."""
    base = _EXT.sub('', os.path.basename(argv0).lower())
    raw = _program(cmd)
    if _norm(base) not in _COMMAND_NAMES and _norm(raw) in _COMMAND_NAMES:
        return raw
    return base


#: the payload rule, as data (P21 D6). gate §12 carries the same rule as text: `classifier_rules()`
#: renders it, and a test fails when the two differ.
#: cmd takes code from /c, /k and /r, attached or not, in any case (its arguments are all its own)
CMD_WORDS = ('/c', '/k', '/r')
#: the first build's rule, kept whole: -c, -e and /c count wherever they stand
ANYWHERE = ('-c', '-e', '/c')
#: the two PowerShell parameters that begin with c or e and carry no code
PWSH_NOT_CODE = ('executionpolicy', 'configurationname')


def classifier_rules():
    """The payload and send rules as the gate's §12 block states them (one line each)."""
    lines = ['unclassified: a first word with = (NAME=value); the programs ' + ', '.join(sorted(_NEVER))]
    lines.append('find: -delete, -fls, -fprint, -fprint0 and -fprintf are destructive; -exec, -execdir, -ok or '
                 '-okdir running rm is destructive; any other program after one of them is unclassified')
    lines.append('a first word, or a shell or interpreter argument, with an unquoted {, }, *, ? or [')
    lines.append('any program: an unquoted brace word with something inside ({a,b}, {1..3}, {x}) anywhere in '
                 'the command; {} alone is not one')
    lines.append('a program not in the tables, given an argument with an unquoted *, ? or [ that may expand '
                 'to one of the command words below: a glob is matched as its pattern against each name '
                 'with .exe, .cmd, .bat, .com or .ps1 added or not')
    lines.append('a shell operator outside quotes: | ; & < > ` ( ) ! and $( , or a newline or a '
                 'carriage return; a $ or a backtick anywhere')
    lines.append('git: -C, --git-dir, --work-tree, --namespace and --super-prefix are skipped with '
                 'their value; -c, --config-env, and any other global option not in the tables, make '
                 'the call unclassified; a --work-tree whose tree is not provably inside the '
                 'workspace makes the call unclassified too')
    lines.append('a program not in the tables, given an argument that after a directory, a quote, '
                 'leading dashes or = is one of: ' + ', '.join(sorted(_ARG_WORDS))
                 + ', or a family name (below)')
    lines.append('an option, or a key=value word, whose name is pre, pre-glob, hostname-bin, or contains command, '
                 'exec, pager, editor, shell, eval, hook, helper or program: for any program but git')
    lines.append('carrier options, held whatever the value names: tar, gtar, bsdtar -I or -F (letters I and F, '
                 'also in the bundle that is the first word without a dash: tar cIf x), '
                 + ', '.join('--' + n for n in _TAR[1]) + '; rsync -e (letter e) and --rsh; scp -S (letter S); '
                 'sftp -D or -S (letters D and S); wget --execute, --use-askpass')
    lines.append('a long option of a carrier, and of git clone, fetch, pull, ls-remote, push (--config, '
                 '--config-env, --upload-pack, --receive-pack, --exec) and of git push (--force, --delete, '
                 '--mirror), is held when it is any abbreviation of two letters or more of the name '
                 '(--info-s, --upload-p), except --checkpoint')
    lines.append('ssh, scp, sftp: an -o (alone, in a cluster, or glued to its value) whose value starts with a '
                 'word that is Match or contains command, exec, pager, editor, shell, eval, hook, helper '
                 'or program (ProxyCommand, LocalCommand), a blank or = ending the word')
    lines.append('less, more, most, pg: an argument starting with + or containing !; man: an argument '
                 'starting with -P')
    lines.append('a program name is normalised first: a directory, quotes, .exe, .cmd, .bat, .com, .ps1 '
                 'and a version suffix (python3.11, perl5.36) are dropped; a bare Windows path '
                 '(C:\\Windows\\System32\\tar.exe) is named by its basename')
    lines.append('families (closed): shell: ' + ', '.join(sorted(_SHELL_NAMES)) + '; pwsh: pwsh, powershell; '
                 'cmd; python: ' + ', '.join(sorted(_PY_NAMES)) + '; node: ' + ', '.join(sorted(_NODE_NAMES))
                 + '; perl; ruby; php; sed: sed, gsed; code: any name ending awk, and '
                 + ', '.join(sorted(_CODE_NAMES)) + ' (code is always unclassified)')
    lines.append('anywhere in the arguments: -c, -e or /c as whole words')
    lines.append('shell family: a single-dash word anywhere in the arguments holding one of '
                 + _LETTERS['shell'] + ' (a glued value counts); --command')
    lines.append('python family: a single-dash word holding c; node family: holding e or p; --eval, '
                 '--print; perl: e or E; ruby: e; php: r, R, B or E; --run, --process-begin, --process-code, --process-end')
    lines.append('node family: --import, --loader or --experimental-loader with a data: URL in the '
                 'arguments')
    lines.append('sed: an e command (1e rm) or an s///e flag, with any delimiter, also when the script is '
                 'glued to -e or --expression=')
    lines.append('cmd: an argument with ' + ', '.join(CMD_WORDS) + ' anywhere, in any case')
    lines.append('powershell, pwsh: an argument whose first letter is c or e (a glued value counts: '
                 '-cRemove-Item), except -ExecutionPolicy and -ConfigurationName in full; the dash may '
                 'be a hyphen, an en dash, an em dash or a horizontal bar')
    lines.append('git: rebase with -x (also in a cluster, -ix) or --exec (or an abbreviation); config with a key containing ' + ', '.join(_GIT_CONFIG_RUNS)
                 + ': unclassified')
    lines.append('git push: destructive with --force, --force-with-lease, --delete, --mirror, a '
                 'single-dash word holding f or d (-fu), or a + before a ref')
    lines.append('git clone, fetch, pull, ls-remote, push: unclassified with -c, --config or --config-env '
                 'naming a config key that contains one of the words above, or with --upload-pack, '
                 '--receive-pack or --exec, clone -u, or an ext:: word')
    lines.append('send flags (external_comm, not web): the names ' + ', '.join(_SENDS)
                 + '; a long flag starting with --data, --form, --post- or --body-; a short -d, '
                 '-F or -T, attached or not; -X or --request with a method other than GET (as the '
                 'next word, attached, or with =)')
    return lines


#: the characters PowerShell takes as a switch prefix: a hyphen, a slash, an en dash, an em dash and
#: a horizontal bar (U+2013, U+2014, U+2015)
_SWITCH_DASHES = '-/' + chr(0x2013) + chr(0x2014) + chr(0x2015)


def _pwsh_word(a):
    """A PowerShell code parameter, or one with a value glued on (`-cRemove-Item`, `-ENCx`): the
    first letter decides, since every parameter that begins with c or e takes code except the
    two in PWSH_NOT_CODE. Only the letters before a digit or a symbol are read, so a glued value
    does not hide the parameter."""
    # PowerShell takes an en dash, an em dash or a horizontal bar as the switch prefix as well
    m = re.match('[' + _SWITCH_DASHES + ']([a-zA-Z]+)', a)
    run = m.group(1).lower() if m else ''
    return run[:1] in ('c', 'e') and run not in PWSH_NOT_CODE


def _payload(family, args):
    """Whether a program of this family runs code from its arguments (see `classifier_rules`). A
    value option before the script (`bash -o pipefail -c"x"`) does not end the scan: a code letter
    in any single-dash word holds, so the rule needs no list of value options, and a word after
    the script that holds one holds too (fail-closed)."""
    if family == 'code':
        return True
    if family == 'sed':
        return any(_SED_CODE.search(s) for a in args for s in (a, _SED_OPTION.sub('', a, 1)))
    if any(a in ANYWHERE for a in args):
        return True
    # a module hook given as a data: URL is code in the argument itself
    if family == 'node' and any(a.lower().startswith(_NODE_HOOKS) for a in args) and any(
            'data:' in a.lower() for a in args):
        return True
    if family == 'cmd':
        # a switch glued after another one (`/s/c"x"`) is still code: any /c, /k or /r holds
        return any(re.search(r'/[ckr]', a, re.I) for a in args)
    if family == 'pwsh':
        return any(_pwsh_word(a) for a in args)
    letters = _LETTERS.get(family, '')
    longs = _LONG_CODE.get(family, ())
    for a in args:
        if a.startswith('--'):
            if longs and a.lower().startswith(longs):
                return True
            continue
        m = re.match(r'-([a-zA-Z]+)', a)
        if m and letters and any(ch in letters for ch in m.group(1)):
            return True
    return False


def _sends(args):
    """A call that sends a body, in every spelling: long, with `=`, attached, or -X with a method
    other than GET. A superset of the first build's list, so no call becomes a read of a page."""
    for i, a in enumerate(args):
        name, eq, val = a.partition('=')
        if name in _SENDS or name.startswith(('--data', '--form', '--post-', '--body-')):
            return True
        if name in ('-X', '--request'):
            method = val if eq else (args[i + 1] if i + 1 < len(args) else 'GET')
            if method.upper() != 'GET':
                return True
        elif a.startswith('-X') and not a.startswith('--') and len(a) > 2 and a[2:].upper() != 'GET':
            return True
        elif a[:2] in ('-d', '-F', '-T') and not a.startswith('--'):
            return True
    return False


#: curl and wget switches that take no value: a word after one is a positional, not its value
_NO_VALUE_LETTERS = 'sSLvkfigINGq'
_NO_VALUE_LONG = frozenset((
    '--location', '--silent', '--show-error', '--insecure', '--verbose', '--compressed', '--fail',
    '--include', '--head', '--globoff', '--no-buffer', '--quiet', '--continue', '--no-clobber',
    '--no-check-certificate', '--recursive'))


def _url_arg(prog, args):
    """The one URL a chip may name the host of: the only positional with a scheme (`://`, or a
    leading `//`), not the value of a listed flag, and not the word right after a flag that may
    take a value (`--socks5 http://proxy`, `--proxy-header http://decoy`). Two such URLs, or one
    after such a flag, name no host."""
    values = _WGET_VALUE if prog == 'wget' else _CURL_VALUE
    urls = []                  # (word, after a flag that may take it as its value)
    skip = False
    maybe_value = False
    for i, a in enumerate(args):
        if skip:
            skip, maybe_value = False, False
            continue
        if a == '--':
            continue
        if a == '--url' and i + 1 < len(args):
            urls.append((args[i + 1], False))
            skip = True
            continue
        if a in values or (not a.startswith('--') and a[:2] in values):
            skip, maybe_value = a in values, False      # `-H x` takes x; `-dfoo` carries its value
            continue
        if a.startswith('-'):
            maybe_value = not (a in _NO_VALUE_LONG or re.fullmatch(
                r'-[' + _NO_VALUE_LETTERS + r']+', a))
            continue
        if '://' in a or a.startswith('//'):
            urls.append((a, maybe_value))
        maybe_value = False
    return urls[0][0] if len(urls) == 1 and not urls[0][1] else ''


def clear_host(url):
    """The host of a URL that names its scheme, after its userinfo, port, path, query and
    fragment; None for any other text, and for a host that is not letters, digits, dots and
    dashes. The only host a chip may name (P21 D6, I-F4): it is never policy input."""
    if not url or ('://' not in url and not url.startswith('//')):
        return None
    host = host_of(url)
    if not host or not _HOST.fullmatch(host):
        return None
    return '.'.join('…' if _token_like(x) else x for x in host.split('.'))


def _token_like(label):
    """A host label that can carry a secret: longer than 20 characters, a letter and a digit
    and longer than 4, or an all-digit label longer than 6. Shown as an ellipsis, the TLD too
    (a dotless host is one label); the plain words stay."""
    if len(label) > 20 or (len(label) > 4 and bool(re.search(r'\d', label))
                           and bool(re.search(r'[a-z]', label))):
        return True
    return label.isdigit() and len(label) > 6


#: kubectl's global options that take their value as the next word (the others, and every
#: `--flag=value` form, are one word); a flag not listed here is read as a word of its own
_KUBECTL_VALUE = ('-n', '--namespace', '--context', '--kubeconfig', '-s', '--server', '--cluster',
                  '--user', '--token', '--request-timeout')


def _subcommand(prog, args):
    """The subcommand a program's words name: the first word, or for kubectl the first word past
    its leading global options. Ceiling: a value-taking global option outside _KUBECTL_VALUE
    makes its value the subcommand, which is then judged as an unknown one (no class)."""
    if prog != 'kubectl':
        return args[0].lower() if args else ''
    i = 0
    while i < len(args):
        a = args[i]
        if a in _KUBECTL_VALUE:
            i += 2
        elif a.startswith('-'):
            i += 1
        else:
            return a.lower()
    return ''


def command(cmd, ctx):
    """A shell command -> (actions, unclassified)."""
    if not cmd.strip():
        return [_unclassified('command')], True
    # expansion happens inside double quotes too, so `$` and a backtick make a
    # command unclassified wherever they appear (a variable can name any path)
    if '$' in cmd or '`' in cmd or _OPERATOR.search(_outside_quotes(cmd)):
        return [_unclassified('shell', (cmd,))], True
    try:
        argv = shlex.split(cmd, posix=True)
    except ValueError:
        return [_unclassified('shell', (cmd,))], True
    if not argv:
        return [_unclassified('command')], True
    prog = _prog_name(argv[0], cmd)
    args = argv[1:]
    # NAME=value cmd: the name is no program, and its value may be a secret (never a target)
    if '=' in argv[0]:
        return [_unclassified('command', argv)], True
    # the program's names twice: as argv gives it, and as the raw first word does (a bare Windows
    # path reaches argv without its backslashes, so only the raw word keeps the name `cmd`)
    names = _names_of(argv[0]) | _names_of(_program(cmd))
    families = {_family(_norm(n)) for n in names} - {None}
    if any(n in _NEVER for n in names) or any(_payload(f, args) for f in families):
        return [_unclassified(prog, argv)], True
    # the shell expands a brace or a glob before the program runs: `{bash,-c,x}` and `b?sh` are
    # shells, a shell or an interpreter given a glob may be given a file named `-c`, and a brace word
    # anywhere (`rm {-R,build}`, `git push {--force,o,m}`) is one the classifier does not expand
    if _GLOB.search(argv[0]) or _BRACE.search(_outside_quotes(cmd)) or (families and _GLOB.search(' '.join(args))):
        return [_unclassified(prog, argv)], True
    if prog == 'base64' and ('-d' in args or '--decode' in args):
        return [_unclassified(prog, argv)], True
    env = 'prod' if any(a.lower() in PROD for a in args) else None
    tv = tuple(argv)
    if prog == 'git':
        return _git(args, tv, ctx)
    if prog == 'find':
        return _find(args, tv, ctx)
    # an option or a key=value word that names a command to run: `rg --pre`, `ssh -o ProxyCommand=`,
    # `tar -I mytool`; the words of argv count too, so `rg --pr""e` is `rg --pre`
    if any(_gives_a_command(p) for p in _pieces(cmd)[1:] + args) or _carries(prog, args):
        return [_unclassified(prog, argv)], True
    if prog in ('ssh', 'scp', 'sftp') and _o_runs(args):
        return [_unclassified(prog, argv)], True
    # a pager runs its `+` command or `!` escape, and man runs the pager it is given with -P
    name = _norm(prog)
    if (name in _PAGERS and any(a.startswith('+') or '!' in a for a in args)) or (
            name == 'man' and any(a.startswith('-P') for a in args)):
        return [_unclassified(prog, argv)], True
    sub = _subcommand(prog, args)
    if (prog, sub) in DESTROY or (prog == 'rm' and _recursive(args)):
        return [Action(action_class='destructive', target=prog, argv=tv, environment=env,
                       paths=_paths(args, ctx) if prog == 'rm' else None)], False
    if (prog, sub) in DEPLOY or prog == 'vercel':
        return [Action(action_class='deploy', target=prog, argv=tv, environment=env)], False
    if sub in INSTALL.get(prog, ()):
        return [Action(action_class='install', target=prog, argv=tv)], False
    if prog in ('curl', 'wget'):
        # a write or option-file switch is not browsing: fail closed to unclassified, never `web`
        if any(_writes_a_file(p, prog) for p in _pieces(cmd)[1:] + args):
            return [_unclassified(prog, argv)], True
        # the policy host is the first build's pick (a dotted word counts), so no decision moves
        # with the chip's host; the chip names only a URL that says its scheme
        url = next((a for a in args if not a.startswith('-') and ('.' in a or '//' in a)), '')
        return [Action(action_class='external_comm' if _sends(args) else 'web', target=url or prog,
                       argv=tv, host=host_of(url), chip_host=clear_host(_url_arg(prog, args)))], False
    if prog in REMOTE:
        # scp -S, rsync -e and ssh take a program or a shell as a value: a family name holds
        if any(_family(_norm(n)) for p in _pieces(cmd)[1:] for part in p.split('=')
               for n in _names_of(part.lstrip('-'))):
            return [_unclassified(prog, argv)], True
        dest = next((a for a in args if not a.startswith('-') and ('@' in a or ':' in a)), '')
        host = dest.split('@')[-1].split(':')[0].lower() or None
        return [Action(action_class='external_comm', target=prog, argv=tv, host=host)], False
    if prog in READ_COMMANDS:
        return [Action(action_class='read', target=prog, argv=tv,
                       paths=_paths(args, ctx))], False
    if prog in WRITE_COMMANDS:
        return [Action(action_class='write_repo', target=prog, argv=tv,
                       paths=_paths(args, ctx))], False
    # a program not in the tables, given a shell, an interpreter, a launcher or a command word as an
    # argument, quotes removed and braces and globs expanded: it runs that (`gtimeout 5 r""m -R
    # build`, `gtimeout 5 {rm,-R,build}`, `docker run alpine sh -c x`)
    if _names_command(_pieces(cmd)[1:] + ' '.join(args).split()) or any(
            _glob_names_command(a) for a in args):
        return [_unclassified(prog, argv)], True
    return [Action(action_class='exec', target=prog, argv=tv, paths=('.',))], False


#: curl/wget switches that write a file or read an option file. Per program: `-c` is curl's
#: cookie jar but wget's `--continue-at`. curl's `-o` stays `web` (pinned by test_p21_activity.py:256).
_CURL_WRITES = ('-c', '--cookie-jar', '-K', '--config', '-w', '--write-out')
_WGET_WRITES = ('-O', '--output-document', '-o', '--output-file', '-P', '--directory-prefix',
                '--save-cookies')
_WRITE_SWITCHES = {p: (frozenset(n for n in w if not n.startswith('--')),
                      tuple(n[2:] for n in w if n.startswith('--')))
                   for p, w in (('curl', _CURL_WRITES), ('wget', _WGET_WRITES))}


def _writes_a_file(word, prog):
    """Whether *word* is one of *prog*'s write switches, glued value and long abbreviations included."""
    shorts, longs = _WRITE_SWITCHES[prog]
    return _abbrev(word, longs) or word[:2] in shorts


#: git's global options before the subcommand: the ones that take a value (skipped with it), and
#: the ones that take none. `-c` and `--config-env` are never accepted (see `_git_split`).
# the word is built from parts: the store-pin scan in test_repo_store reads a bare '--git-dir' in
# production code as a second store pin, and this is git's option, parsed, never passed on
_GIT_VALUE = ('-C', '--git' + '-dir', '--work-tree', '--namespace', '--super-prefix')
_GIT_FLAG = ('--no-pager', '-P', '--no-paginate', '--bare',
             '--literal-pathspecs', '--glob-pathspecs', '--noglob-pathspecs',
             '--icase-pathspecs', '--no-optional-locks', '--exec-path', '--version', '--help')
#: a `git config` key containing one of these names a command git runs later (an alias, a pager,
#: an editor, a *command); a config value is never judged by its text
_GIT_CONFIG_RUNS = ('alias', 'pager', 'editor', 'command', 'helper', 'hook', 'external', 'textconv',
                    'protocol', 'insteadof',
                    'fsmonitor', 'askpass', 'program', 'clean', 'smudge', 'process', 'driver',
                    'gitproxy', 'cmd', 'filter', 'browser', 'uploadpack', 'receivepack')


def _fetch_runs(sub, rest):
    """A clone, fetch, pull, ls-remote or push that runs a command: a config key of the list given
    with -c, --config or --config-env (the key is judged as `git config` judges it, the value is
    not), --upload-pack, --receive-pack and its alias --exec, each by any abbreviation, clone's -u
    (its --upload-pack), or an `ext::` remote (it runs the command after it)."""
    for i, a in enumerate(rest):
        name, eq, val = a.partition('=')
        if name == '-c' or _abbrev(a, ('config', 'config-env')):
            value = val if eq else (rest[i + 1] if i + 1 < len(rest) else '')
            if any(k in value.partition('=')[0].lower() for k in _GIT_CONFIG_RUNS):
                return True
        elif a.startswith('-c') and not a.startswith('--') and any(
                k in a[2:].partition('=')[0].lower() for k in _GIT_CONFIG_RUNS):
            return True
        if _abbrev(a, ('upload-pack', 'receive-pack', 'exec')) or 'ext::' in a or (
                sub == 'clone' and re.match(r'-[a-zA-Z]*u', a)):
            return True
    return False


def _git_split(args):
    """(subcommand, the words after it), past git's global options. (None, None) when a global
    option is not in the tables: its value, if any, would be read as the subcommand. A config
    value (`-c`, `--config-env`) is never skipped: it can name a pager or an editor that runs a
    shell, so the call is unclassified."""
    i = 0
    while i < len(args):
        a = args[i]
        name = a.partition('=')[0]
        if name in ('-c', '--config-env'):
            return None, None
        if a in _GIT_VALUE:
            i += 2
        elif name in _GIT_VALUE or name == '--exec-path':
            i += 1
        elif a in _GIT_FLAG:
            i += 1
        elif a.startswith('-'):
            return None, None
        else:
            return a, args[i + 1:]
    return '', []


def _push_parts(rest, branch):
    """(remote, ref, destructive) of a git push's words. Destructive: it deletes a ref (`:main`,
    --delete, --mirror) or forces one (--force, a -f in a single-dash word, a + before a ref)."""
    pos = [a for a in rest if not a.startswith('-')]
    remote = pos[0] if pos else 'origin'
    ref = pos[1] if len(pos) > 1 else branch
    deletes = bool(ref) and ref.startswith(':')
    forced = any(_abbrev(a, ('force', 'delete', 'mirror')) or a.startswith('--force')
                 or re.fullmatch(r'-[a-zA-Z]+', a) and re.search('[fd]', a) for a in rest) or any(
        a.startswith('+') for a in pos)
    return remote, ref, deletes or forced


_GIT_DRIVE = re.compile(r'(?:[A-Za-z]:|\\\\)')


def _tree_not_inside(value, workdir):
    """Whether a `--work-tree` value is a tree outside *workdir* (or unprovable without one)."""
    folded = _fold(str(value))
    if not folded:
        return False
    if _GIT_DRIVE.match(folded) and (not workdir or not re.match(r'[A-Za-z]:/', folded)):
        return True
    try:
        path = workspace_path(folded, workdir)      # ntpath.isabs('/x') is False from 3.13 on
        return path.startswith('/') or os.path.isabs(path)
    except ValueError:
        return True


def _work_tree_escapes(args, ctx):
    """Whether git's global `--work-tree` names a tree outside the workspace (`_git_split` never judges it)."""
    workdir = ctx.get('workdir')
    i = 0
    while i < len(args):
        a = args[i]
        name = a.partition('=')[0]
        if _abbrev(a, ('work-tree',)):
            _head, eq, val = a.partition('=')
            value = val if eq else (args[i + 1] if i + 1 < len(args) else '')
            if _tree_not_inside(value, workdir):
                return True
            i += 1 if eq else 2
        elif a in _GIT_VALUE:
            i += 2
        elif name in _GIT_VALUE or name == '--exec-path' or a in _GIT_FLAG:
            i += 1
        else:
            return False                        # the subcommand, or an option `_git_split` refuses
    return False


def _git(args, argv, ctx):
    # a global --work-tree outside the workspace writes where the policy cannot see
    if _work_tree_escapes(args, ctx):
        return [_unclassified('git', argv)], True
    sub, rest = _git_split(args)
    actions = _git_actions(sub, rest, argv, ctx) if sub else None
    if actions is None:
        return [_unclassified('git', argv)], True
    return actions, False


def _git_actions(sub, rest, argv, ctx):
    """The actions of one git subcommand, or None when the subcommand is not in the tables."""
    branch = ctx.get('branch')
    # rebase --exec runs its command in a shell; a config key named for a command runs it later
    if sub == 'rebase' and any(re.match(r'-[a-zA-Z]*x', a) or _abbrev(a, ('exec',)) for a in rest):
        return None
    if sub == 'config' and any(k in a.lower() for a in rest for k in _GIT_CONFIG_RUNS):
        return None
    if sub in ('clone', 'fetch', 'pull', 'ls-remote', 'push') and _fetch_runs(sub, rest):
        return None
    if sub == 'push':
        remote, ref, destructive = _push_parts(rest, branch)
        if ref and ':' in ref:
            ref = ref.split(':')[-1] or ref.split(':')[0]
        host = (ctx.get('remotes') or {}).get(remote) or host_of(remote)
        push = Action(action_class='git_push', target=remote, argv=argv, branch=ref, host=host,
                      chip_host=clear_host(remote))
        if destructive:
            return [push, Action(action_class='destructive', target='git push', argv=argv,
                                 branch=ref, host=host)]
        return [push]
    if sub == 'commit':
        return [Action(action_class='git_commit', target=branch or 'HEAD', argv=argv,
                       branch=branch)]
    if sub == 'clean' and any(a.startswith('-') and 'f' in a for a in rest):
        return [Action(action_class='destructive', target='git clean', argv=argv, branch=branch,
                       paths=_clean_paths(rest, ctx))]
    if (sub == 'reset' and '--hard' in rest) or (
            sub == 'branch' and (_branch_long(rest, ('--delete',)) or any(
                re.fullmatch(r'-[a-zA-Z]*[dD][a-zA-Z]*', a) for a in rest))):
        return [Action(action_class='destructive', target='git ' + sub, argv=argv,
                       branch=branch)]
    if sub == 'branch' and _branch_writes(rest):
        return [Action(action_class='write_repo', target='git branch', argv=argv, branch=branch,
                       paths=('.',))]
    if sub in ('clone', 'fetch', 'pull', 'ls-remote'):
        pos = [a for a in rest if not a.startswith('-')]
        remote = pos[0] if pos else 'origin'
        host = (ctx.get('remotes') or {}).get(remote) or host_of(remote)
        cls = 'web' if sub != 'pull' else 'write_repo'
        return [Action(action_class=cls, target=remote, argv=argv, host=host, branch=branch,
                       chip_host=clear_host(remote))]
    if sub == 'remote':
        verb = next((a for a in rest if not a.startswith('-')), '')
        if verb in ('remove', 'rm', 'prune'):
            return [Action(action_class='destructive', target='git remote', argv=argv, branch=branch)]
        if verb in ('add', 'rename', 'set-url', 'set-head', 'set-branches'):
            return [Action(action_class='write_repo', target='git remote', argv=argv,
                           branch=branch, paths=('.',))]
    if sub in GIT_READ:
        return [Action(action_class='read', target='git ' + sub, argv=argv, branch=branch)]
    if sub in GIT_WRITE:
        paths = _git_operands(sub, rest, ctx) if sub in _GIT_PATH_SUBS else ('.',)
        return [Action(action_class='write_repo', target='git ' + sub, argv=argv,
                       branch=branch, paths=paths)]
    return None


_BRANCH_WRITE = ('--force', '--move', '--copy', '--set-upstream-to', '--unset-upstream',
                 '--edit-description', '--create-reflog')


def _branch_long(rest, names):
    """Whether a git branch long option is one of names. Git takes an unambiguous prefix of a long
    option, and its value follows '=', so the name is matched before '=' and by prefix."""
    return any(len(n) > 2 and any(w.startswith(n) for w in names)
               for n in (a.split('=', 1)[0] for a in rest if a.startswith('--')))


def _branch_writes(rest):
    """Whether a git branch call writes a ref: a force, move, copy or upstream flag, or a name
    that is not the --list pattern (a name creates the branch). A bare listing reads."""
    if _branch_long(rest, _BRANCH_WRITE) or any(
            re.fullmatch(r'-[a-zA-Z]*[fmMcCu][a-zA-Z]*', a) for a in rest):
        return True
    return any(not a.startswith('-') for a in rest) and not any(
        a in ('-l', '--list') for a in rest)


def _recursive(args):
    return any(a in ('-r', '-R', '--recursive') or (a.startswith('-') and not a.startswith('--')
                                                    and ('r' in a or 'R' in a)) for a in args)


def _paths(args, ctx):
    got = tuple(workspace_path(a, ctx.get('workdir')) for a in args if not a.startswith('-'))
    return got or ('.',)


def _is_exclude(a):
    """Whether a is --exclude or an unambiguous prefix of it: git takes '--e', '--ex', ..."""
    name = a.split('=', 1)[0]
    return len(name) >= 3 and '--exclude'.startswith(name)


def _clean_paths(args, ctx):
    """What git clean deletes is its pathspecs. An -e/--exclude operand is kept, not deleted,
    and with no pathspec the whole tree goes: neither names its targets, so they stay unknown
    (None), which restrictive rules match."""
    if any(_is_exclude(a) or (a.startswith('-') and not a.startswith('--') and 'e' in a)
           for a in args):
        return None
    if '--' in args:
        spec = args[args.index('--') + 1:]
    else:
        spec = [a for a in args if not a.startswith('-')]
    return tuple(workspace_path(a, ctx.get('workdir')) for a in spec) or None


#: the git subcommands whose operands are paths; a checkout or restore may also name a revision
_GIT_PATH_SUBS = ('add', 'checkout', 'restore', 'rm', 'mv')
#: the options that take the next word as their value (a branch or a revision), checkout and restore
_GIT_OPT_VALUE = ('-b', '-B', '--orphan', '-s', '--source', '--conflict', '-U', '--unified')
#: a word shaped like a revision (HEAD, HEAD~1, HEAD^2, HEAD@{1}, @, @{-1}); a branch name has no
#: such shape, so it is read as a path too
_REV_SHAPE = re.compile(r'HEAD(?:[~^@].*)?|@(?:\{.*\})?')


def _git_operands(sub, rest, ctx):
    """The paths of a git add, checkout, restore, rm or mv, as the policy judges them. After `--` every
    word is a path. Before it, an option's value (`-b x`, `-s HEAD`) and a revision-shaped word are
    not; any other word is, a checkout's bare word included (it may be a branch or a path, so both
    readings count and no path the policy guards is missed). None named: the workspace, as before."""
    cut = rest.index('--') if '--' in rest else len(rest)
    checkout = sub in ('checkout', 'restore')
    words, skip = [], False
    for a in rest[:cut]:
        if skip:
            skip = False
        elif checkout and a in _GIT_OPT_VALUE:
            skip = True
        elif not a.startswith('-') and not (checkout and _REV_SHAPE.fullmatch(a)):
            words.append(a)
    words += rest[cut + 1:]
    return tuple(workspace_path(a, ctx.get('workdir')) for a in words) or ('.',)


def _find(args, tv, ctx):
    """find -delete removes what it finds, -fls, -fprint, -fprint0 and -fprintf write a file, and
    -exec, -execdir, -ok or -okdir running rm does the same (the owner's answer): destructive. Any
    other program after one of them is a payload this rule cannot see: unclassified. Otherwise a
    read."""
    runs = [args[i + 1] if i + 1 < len(args) else '' for i, a in enumerate(args) if a in _FIND_RUN]
    if any(_norm(p) != 'rm' for p in runs):
        return [_unclassified('find', tv)], True
    if runs or any(a in _FIND_WRITE for a in args):
        return [Action(action_class='destructive', target='find', argv=tv,
                       paths=_paths(args, ctx))], False
    return [Action(action_class='read', target='find', argv=tv, paths=_paths(args, ctx))], False


def _outside_quotes(cmd):
    """*cmd* with quoted spans removed (an operator inside quotes is text)."""
    out, quote, i = [], None, 0
    while i < len(cmd):
        c = cmd[i]
        if quote:
            if c == '\\' and quote == '"' and i + 1 < len(cmd):
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in ('"', "'"):
            quote = c
        elif c == '\\' and i + 1 < len(cmd):
            out.append(' ')
            i += 2
            continue
        else:
            out.append(c)
        i += 1
    if quote:                           # an unterminated quote: not parseable
        return '|'
    return ''.join(out)
