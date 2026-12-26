"""The round 52 client mutation suite: each TypeScript client fix merged into pv20-int29
since pv20-int27 (and the gen_api_docs.py fixes that feed the client), one mutant per
fix. Remove the fix, run the node test written for it, and require that test to fail.

    py tools/mutate_r52_c.py            every mutation
    py tools/mutate_r52_c.py K01 K11    only these

Replay's index clamp (376d0ae4) and the CommandBar / Now draft clear (bf13cb3c) have no
node test that pins them, so they have no mutant here; see the report.

The runner is tools/mutate_p18.py's (tools/mutate_p11.py's snippet engine). It edits
sources: run it with nothing else running against the tree.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_p18  # noqa: E402  (its runner)

NAV = 'clients/app/src/nav/destinations.ts'
TRANSPORT = 'clients/app/src/api/transport.ts'
SNAPSHOT = 'clients/app/src/data/snapshot.ts'
INVAL = 'clients/app/src/data/invalidation.ts'
CACHE = 'clients/app/src/data/cache.ts'
GEN_DOCS = 'tools/gen_api_docs.py'
APP = 'clients/app/src/App.tsx'
ATTENTION = 'clients/app/src/surfaces/Attention.tsx'
WORLD = 'clients/app/src/surfaces/World.tsx'
MISSION = 'clients/app/src/surfaces/Mission.tsx'
GV = 'clients/app/src/graph/GraphView.tsx'

T = 'node:test/'
TRANSPORT_COMMIT = T + 'transport-commit-gaps.test.ts'
IDB = T + 'idb-handles-gaps.test.ts'
SNAP = T + 'snapshot-gaps.test.ts'
ENC_IDS = T + 'invalidation-encoded-ids.test.ts'
PROTO = T + 'invalidation-proto-gaps.test.ts'
SHELL = T + 'shell.test.ts'
HASH = T + 'hash-links-encoded.test.ts'
INFLIGHT = T + 'cache-inflight-gaps.test.ts'
GEN_CURRENT = 'tests/v1/contract/test_api_generated.py::test_the_generated_files_are_current_and_deterministic'
GEN_CLOSED = 'tests/v1/unit/test_r52_unclosed_2.py::test_checking_a_generated_file_leaves_no_file_open'

MUTATIONS = [
    # ── d9361f8d: a malformed percent escape in the hash is the Now route, not a throw ──
    ('K01', 'nav: the hash decode unguarded again, a bad escape throws', [(NAV,
     "  let parts: string[];\n  try {\n    parts = h.slice(1, at < 0 ? undefined : at).split('/').map(decodeURIComponent);\n"
     "  } catch {\n    return { view: 'now' }; // a lone % is not a route; the render must not throw on it\n  }\n"
     "  const [a, b, c, d, e, f] = parts;",
     "  const [a, b, c, d, e, f] = h.slice(1, at < 0 ? undefined : at).split('/').map(decodeURIComponent);")],
     [SHELL]),
    # ── 99d5ce2a: the transport store resolves on the transaction's commit ──
    ('K02', 'transport store resolves on request success, before the commit', [(TRANSPORT,
     '        req.onsuccess = () => (out = req.result);',
     '        req.onsuccess = () => (out = req.result, resolve(out));')],
     [TRANSPORT_COMMIT]),
    ('K03', 'transport store closes no connection on commit', [(TRANSPORT,
     '        tx.oncomplete = () => (db.close(), resolve(out));',
     '        tx.oncomplete = () => resolve(out);')],
     [IDB]),
    ('K04', 'transport store closes no connection on abort', [(TRANSPORT,
     '        tx.onabort = () => (db.close(), reject(tx.error));',
     '        tx.onabort = () => reject(tx.error);')],
     [IDB]),
    # ── b420613a: the snapshot db resolves on commit and keep returns its promise ──
    ('K05', 'snapshot db resolves on request success, before the commit', [(SNAPSHOT,
     '      req.onsuccess = () => (out = req.result);',
     '      req.onsuccess = () => (out = req.result, resolve(out));')],
     [SNAP]),
    ('K06', 'snapshot keep returns nothing, so its write cannot be awaited', [(SNAPSHOT,
     "  return db('readwrite', (s) => s.put(k, `${k.origin} ${path}`)).then(() => undefined, () => undefined);",
     "  db('readwrite', (s) => s.put(k, `${k.origin} ${path}`)).catch(() => undefined);")],
     [SNAP]),
    # ── b9f53c0f: the IndexedDB connection closes when its transaction ends ──
    ('K07', 'snapshot db closes no connection on commit', [(SNAPSHOT,
     '      tx.oncomplete = () => (open.result.close(), resolve(out));',
     '      tx.oncomplete = () => resolve(out);')],
     [IDB]),
    ('K08', 'snapshot db closes no connection on abort', [(SNAPSHOT,
     '      tx.onabort = () => (open.result.close(), reject(tx.error));',
     '      tx.onabort = () => reject(tx.error);')],
     [IDB]),
    # ── 324963bb: a subject id in invalidation is encoded like the path builders encode it ──
    ('K09', 'invalidation matches the raw subject id, not its encoded segment', [(INVAL,
     '    .join(esc(seg(id)));',
     '    .join(esc(id));'), (INVAL,
     "import { seg } from '../api/generated.ts';\n",
     '')],
     [ENC_IDS]),
    ('K10', 'the generator no longer exports seg (the client imports it)', [(GEN_DOCS,
     '"export const seg = ',
     '"const seg = ')],
     [GEN_CURRENT]),
    # ── ab4d50e3: a subject kind is looked up in RULES only as its own key ──
    ('K11', 'a subject kind naming an Object prototype member looked up in RULES', [(INVAL,
     '  const rules = subject?.kind && Object.hasOwn(RULES, subject.kind) ? RULES[subject.kind] : [];',
     '  const rules = subject?.kind ? RULES[subject.kind] ?? [] : [];')],
     [PROTO]),
    # ── 973d15d5: project and work hash links are built by href(), encoded ──
    ('K12', 'the drift link built by hand, unencoded', [(ATTENTION,
     "  drift: (i) => (i.project_id ? href({ view: 'world', project: i.project_id }) : '#/world'),",
     "  drift: (i) => (i.project_id ? `#/world/${i.project_id}` : '#/world'),"), (ATTENTION,
     "import { href, objectHref } from '../nav/destinations.ts';",
     "import { objectHref } from '../nav/destinations.ts';")],
     [HASH]),
    ('K13', 'the project row link built by hand, unencoded', [(WORLD,
     "href={href({ view: 'work', project: x.id })}",
     'href={`#/work/${x.id}`}')],
     [HASH]),
    ('K14', 'the mission project link built by hand, unencoded', [(MISSION,
     "<a href={href({ view: 'world', project: mission.project_id })}>project</a>",
     '<a href={`#/world/${mission.project_id}`}>project</a>'), (MISSION,
     "import { INSPECTOR_TABS, TAB_LABEL, href, objectHref } from '../nav/destinations.ts';",
     "import { INSPECTOR_TABS, TAB_LABEL, objectHref } from '../nav/destinations.ts';")],
     [HASH]),
    ('K15', 'the on-screen check built by hand, unencoded', [(APP,
     "  if (h.startsWith(objectHref('mission', mission)) || h.startsWith(objectHref('execution', execution))) return true;",
     "  if (h.startsWith(`#/o/mission/${mission}`) || h.startsWith(`#/o/execution/${execution}`)) return true;")],
     [HASH]),
    # ── 973d15d5 (the graph half): the graph's Open-the-list link via href() ──
    ('K16', 'the graph list link built by hand, unencoded', [(GV,
     "<a href={focus ? (focus.kind === 'project' ? href({ view: 'world', project: focus.id }) : objectHref(focus.kind, focus.id)) : '#/world'}>Open the list</a>",
     "<a href={focus ? (focus.kind === 'project' ? `#/world/${focus.id}` : objectHref(focus.kind, focus.id)) : '#/world'}>Open the list</a>")],
     [HASH]),
    # ── d70fd2ac: an in-flight read invalidated while unshown is read again ──
    ('K17', 'an in-flight read invalidated unshown is dropped, not read again', [(CACHE,
     '          else if (e.inflight) e.again = true; // the answer in flight predates this frame: read once more\n',
     '')],
     [INFLIGHT]),
    # ── 603b1095: the --check read of the generated file closes its handle ──
    ('K18', 'the --check read of a generated file left open', [(GEN_DOCS,
     "                with open(path, encoding='utf-8') as fh:\n                    cur = fh.read()",
     "                cur = open(path, encoding='utf-8').read()")],
     [GEN_CLOSED]),
]

if __name__ == '__main__':
    mutate_p18.MUTATIONS = MUTATIONS
    sys.exit(mutate_p18.run(sys.argv[1:]))
