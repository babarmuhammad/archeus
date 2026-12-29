"""A made-up home of the old Archeus: two projects, two accounts, every store of
the P22-H survey, a corrupt graph and fake login files. Nothing in it is real."""

import hashlib
import json
import os
import tempfile

FAKE_KEY = 'sk-fake-0000-not-a-real-key'
_ENC = 'C--made-up-alpha'
_SID = '11111111-2222-3333-4444-555555555555'

_WORKDIR = ('memory/graph.json', 'memory/hits.log', 'memory/dirty.log', 'memory/worklog.json',
            'snapshots/graph.json.prev', 'snapshots/index.json', 'plan-latest.md',
            'session-log.md', 'plan-system-prompt.txt', 'context-system-prompt.txt',
            'injected-context.md', 'bash-log.txt', 'denied.jsonl', 'connections-cache.json',
            'connections-graph.html', 'workspace-manifest.json', '.gitignore')


def _files():
    """{path relative to the home or to a project: (category, store)}; None = unsupported."""
    stores = ('memory-graph A', 'recall-hits B', 'dirty-log B', 'worklog B', 'snapshots B',
              'snapshots B', 'plan A', 'session-log B', 'generated-prompt B',
              'generated-prompt B', 'injected-context D', 'bash-log D', 'denials D',
              'connections D', 'connections D', 'workspace A', 'workdir-marker D')
    workdir = {name: tuple(s.split()[::-1]) for name, s in zip(_WORKDIR, stores)}
    c = '.claude/'
    pf = c + 'projects/%s/' % _ENC
    home = {
        c + 'archeus.json': ('A', 'settings'),
        c + 'claudectl.json': ('A', 'settings'),
        c + 'last_plan.json': ('A', 'plan'),
        c + 'archeus-agents/review/critic.md': ('A', 'library'),
        c + 'archeus-skills/lint/SKILL.md': ('A', 'library'),
        c + 'archeus-account-creds/work.json': ('C', 'credentials'),
        c + 'archeus-limits.json': ('D', 'cache'),
        c + 'omniroute-dead.json': ('D', 'cache'),
        c + 'archeus-automem.stamp': ('D', 'cache'),
        c + 'archeus-events.jsonl': ('D', 'log'),
        c + 'failover.log': ('D', 'log'),
        c + 'archeus-update.log': ('D', 'log'),
        c + '.credentials.json': ('C', 'credentials'),
        c + 'archeus.json.corrupt-20260101': ('D', 'quarantined'),
        c + 'CLAUDE.md': ('D', 'global-instructions'),
        c + 'settings.json': ('D', 'harness-settings'),
        c + 'loop.md': ('D', 'loop-prompt'),
        c + 'archeus-loops.json': ('A', 'loops'),
        c + 'history.jsonl': ('D', 'harness-state'),
        c + 'projects/last-session.json': ('D', 'cache'),
        pf + _SID + '.jsonl': ('D', 'transcript'),
        pf + 'archived/' + _SID + '.jsonl': ('D', 'transcript'),
        pf + _SID + '/subagents/agent-1.jsonl': ('D', 'transcript'),
        pf + _SID + '.name': ('A', 'session-meta'),
        pf + 'tags.json': ('A', 'session-meta'),
        pf + 'session-agents.json': ('A', 'session-meta'),
        pf + 'system-prompt.txt': ('A', 'system-prompt'),
        pf + 'add-dirs.txt': ('A', 'extra-paths'),
        pf + 'extra-paths.txt': ('A', 'extra-paths'),
        pf + 'memory/MEMORY.md': ('D', 'harness-memory'),
        pf + '.archeus/memory/graph.json': ('A', 'memory-graph'),
        pf + '.archeus/snapshots/index.json': ('B', 'snapshots'),
        pf + '.archeus/workspace-manifest.json': ('A', 'workspace'),
        c + 'something-new.bin': (None, 'unsupported'),
        'work-account/.credentials.json': ('C', 'credentials'),
        'work-account/CLAUDE.md': ('D', 'global-instructions'),
        'work-account/projects/%s/%s.jsonl' % (_ENC, _SID): ('D', 'transcript'),
        '.claude.json': ('C', 'credentials'),
        '.claude.json.backup': ('C', 'credentials'),
        '.pi/agent/models.json.bak': ('C', 'credentials'),
        '.codex/auth.json': ('C', 'credentials'),
        '.codex/config.toml': ('D', 'harness-settings'),
        '.codex/state_5.sqlite': ('D', 'codex-state'),
        '.codex/sessions/2026/01/02/rollout-a.jsonl': ('D', 'transcript'),
        '.pi/agent/auth.json': ('C', 'credentials'),
        '.pi/agent/models.json': ('C', 'credentials'),
        '.pi/agent/settings.json': ('D', 'harness-settings'),
        '.pi/agent/sessions/--made-up--/1_a.jsonl': ('D', 'transcript'),
    }
    home.update({c + name: ('D', 'cache') for name in (
        'archeus-stats-cache.json', 'archeus-repostate.json', 'archeus-models.json',
        'archeus-versions.json', 'archeus-self.json', 'archeus-activity.json')})
    project = {'.archeus/' + k: v for k, v in workdir.items()}
    project.update({
        'CLAUDE.md': ('A', 'managed-blocks'),
        'AGENTS.md': ('A', 'managed-blocks'),
        '.claude/rules/archeus-mem-core.md': ('B', 'memory-rules'),
        '.claude/agents/critic.md': ('D', 'installed-agents'),
        '.claude/skills/lint/SKILL.md': ('D', 'installed-agents'),
        '.claude/.archeus-managed.json': ('D', 'installed-agents'),
        '.claude/.archeus-agents.json': ('D', 'installed-agents'),
        '.claude/settings.json': ('D', 'project-settings'),
        '.claude/loop.md': ('D', 'loop-prompt'),
        'docs/architecture/adr-1.md': ('D', 'project-docs'),
        'notes/p1-handoff.md': ('B', 'notes'),
        'next-handoff.md': ('B', 'notes'),
    })
    return home, project


HOME_FILES, PROJECT_FILES = _files()


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


class LegacyHome:
    def __init__(self):
        self._tmp = tempfile.TemporaryDirectory(prefix='legacy-home-')
        self.root = os.path.realpath(self._tmp.name)
        self.home = os.path.join(self.root, 'home')
        self.projects = [os.path.join(self.root, n) for n in ('alpha', 'beta')]
        for name in HOME_FILES:
            write(os.path.join(self.home, name), ('made up: %s\n' % name).encode())
        for p in self.projects:
            for name in PROJECT_FILES:
                write(os.path.join(p, name), ('made up: %s\n' % name).encode())
        write(os.path.join(self.projects[1], '.archeus', 'memory', 'graph.json'), b'{"entities": [')
        work = os.path.join(self.home, 'work-account')
        self.settings({'accounts': [{'name': 'work', 'dir': work}],
                       'provider_api_key': FAKE_KEY})
        self.before = self.state()

    def settings(self, value):
        write(os.path.join(self.home, '.claude', 'archeus.json'), json.dumps(value).encode())

    def state(self):
        """Every name, size, mtime and hash under the fixture."""
        out = {}
        for folder, dirs, files in os.walk(self.root):
            for name in dirs:
                path = os.path.join(folder, name)
                out[path] = os.stat(path).st_mtime_ns
            for name in files:
                path = os.path.join(folder, name)
                st = os.stat(path)
                with open(path, 'rb') as f:
                    out[path] = (st.st_size, st.st_mtime_ns, hashlib.sha256(f.read()).hexdigest())
        return out

    def unchanged(self):
        return self.state() == self.before
