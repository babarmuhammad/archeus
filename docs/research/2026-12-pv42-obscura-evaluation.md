# PV-42: Obscura evaluation for the agent browser (desk and hands-on)

Date: 2026-12-12. Card PV-42 (owner answers Q163 and Q166, `.collab/runs/owner-answers-r60.md`). Obscura v0.2.9 (released 2026-12-10), Apache-2.0, repo `h4ckf0r0day/obscura`. Compared with Playwright driving the installed Chrome (the PV-7 baseline).

## Hands-on result (part 2, run 2026-12-12)

Setup: Linux release assets `obscura-x86_64-linux.tar.gz` and `obscura-x86_64-linux-stealth.tar.gz`, both checked against the release `SHA256SUMS` before use. One Docker container per run: `--network none --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 3g --cpus 2 --user 65532:65532`; mounts were only our own static pages (read-only) and an empty output folder. Client: Python Playwright `connect_over_cdp`. Pages: a form, a script-heavy list of 2000 items, same-origin and cross-origin frames, a fingerprint probe, an XHR with a 1 s timeout against a server that never answers. Driver and pages are kept with the session scratch files, not in the repo.

| Check | Plain build | Stealth build (`--stealth`) |
|---|---|---|
| Form fill and submit, script-heavy page, both frames, screenshot, tracing, new context | pass | pass |
| `set_input_files` (file upload) | FAIL: `ReferenceError: DataTransfer is not defined` | same |
| XHR `timeout = 1000` against a hanging server | FAIL: never fires after 4 s (matches issue #1855) | same |
| 600 page loads (100 per page) | 600 ok, 0 errors, 0 over 30 s, server alive | same |
| Median load time | 12 to 26 ms; 111 ms for the 2000-item page | same |
| Memory (server plus worker RSS) at 1 / 10 / 50 open pages | 65 / 146 / 523 MB; 153 MB after the loops | 70 / 149 / 528 MB; 161 MB |
| `navigator.webdriver` | **false** | false |
| User-Agent | **Chrome 143 on Windows** (the container is Linux) | Chrome 145 on Windows |
| `hardwareConcurrency`, `deviceMemory`, canvas hash across 3 fresh servers | **different every run** (12/2, 2/0.5, 8/8; three canvas hashes) | different every run |
| Timezone | Europe/Berlin (container has none set) | same |
| WebGL | none | none |
| Synthetic click `isTrusted` | false | false |

Installed headless Chrome, same probe page, for comparison: `webdriver` true, User-Agent says `HeadlessChrome`, stable values across contexts. (The raw baseline holds this PC's hardware and locale values and stays out of the repo.)

Safety checks (all passed, run 2026-12-12):
- Without `--allow-private-network`, loading a loopback page is refused by the SSRF guard.
- `file://` navigation is refused unless `--allow-file-access` is given.
- `obscura mcp --http --host 0.0.0.0` with no token exits 1: "refusing to expose MCP without authentication; set OBSCURA_MCP_TOKEN to at least 32 bytes".

### What this means

1. **Obscura disguises itself even with stealth off.** The plain build claims to be Chrome on Windows, reports `webdriver = false`, and randomises hardware and canvas values per session. Stealth adds TLS impersonation and personas on top. There is no setting that makes it identify itself honestly as an automated browser, which is what PV-7 needs ("no stealth, anti-detection, persona or TLS impersonation").
2. It is fast and stable on simple pages (no crash in 1200 loads across both builds), but two standard web features were missing (upload, XHR timeout), on top of the gaps its own docs list (no video, limited storage state, no service workers).
3. Its network and MCP defaults are safe (SSRF guard, no file access, MCP refuses a non-loopback bind without a token).

## Owner decision (Q167, 2026-12-12)

Obscura is allowed only for internal tests against our own pages, never for agent browsing of other sites. The PV-7 agent browser stays Playwright on the installed Chrome, which identifies itself as automated, with no stealth, anti-detection, persona or TLS impersonation.

## Desk evaluation (part 1) (primary sources, dated)

Sources, all fetched 2026-12-11:
- GitHub API for h4ckf0r0day/obscura (repo, releases, contributors, labels, issues, advisories), via `curl` with UA `pv42-research/0.1`.
- Raw files on raw.githubusercontent.com/h4ckf0r0day/obscura/main: README.md, Cargo.toml, LICENSE, vendor/*/LICENSE, docs/Configure-stealth-and-proxies.md, docs/Run-in-production-at-scale.md, docs/Use-the-MCP-server.md, docs/Architecture-overview.md, docs/Use-with-Playwright.md.
- Release asset `SHA256SUMS` of v0.2.9 (github.com/h4ckf0r0day/obscura/releases/download/v0.2.9/SHA256SUMS).
- npm registry (registry.npmjs.org/playwright) for Playwright versions, dates, licence, maintainers. Playwright LICENSE from raw.githubusercontent.com/microsoft/playwright/main/LICENSE.
- Playwright docs, BrowserType.connectOverCDP (playwright.dev/docs/api/class-browsertype).
- One WebSearch for CVEs and advisories (secondary: newreleases.io, no primary CVE entry).

### 1.1 Maturity and release cadence

- Obscura: GitHub release list (22 entries) runs from v0.2.0 (2026-08-08) to v0.2.9 (2026-12-10). Gaps between releases: 15, 13, 14, 15, 13, 14, 13, 17, 10 days. About one release every two weeks. Earlier v0.1.x tags exist per secondary sources, not in this list. Repo created 2026-04-13 (figure carried from the existing reel-claims check, not re-read here). Still pre-1.0 (0.2.x).
- Playwright: npm `latest` is 1.66.0 (published 2026-12-10). 159 stable releases in total; 17 stable in 2026 (1.58.0 on 2026-01-23 onward); recent gaps of 3 to 4 weeks, with daily alpha builds. Mature.

### 1.2 Maintainers and bus factor

- Obscura: GitHub contributors (commit counts): SGavrl 1481, mnaza 95, h4ckf0r0day 34, xrip 26, ousamabenyounes 22, lisa0314 20, BlushingTomato 15, robbiebusinessacc 14, alexskinner 13, Sycatle 13. The top contributor has about 85 % of the top-10 commit count (1481 of 1733). Latest commit (2026-12-10, merge of PR #1883, "Add named browser identities and optional persistent fingerprints") was made by SGavrl and carries a verified GPG signature. Bus factor: effectively one person (INFERRED from commit counts; no governance document seen).
- Playwright: npm maintainers pavelfeldman, yurys, dgozman-ms, microsoft1es, microsoft-oss-releases. Microsoft-owned team. Bus factor is a team (INFERRED).

### 1.3 Security model

- Process model: V8 via deno_core 0.412 (crates/obscura-js/Cargo.toml). Quote from docs/Run-in-production-at-scale.md: "Obscura executes untrusted page JavaScript in-process through V8, so a V8 exploit lands with the process's privileges." No general OS sandbox is described. The only helper process is the WebGL preview: a separate sandboxed graphics helper for Linux x86-64 that needs bubblewrap and user namespaces (README "Windows" and WebGL sections). Windows standard builds have no WebGL.
- Container guidance: the project's own image runs as non-root uid 65532 on distroless (docs/Run-in-production-at-scale.md).
- Threads: docs/Architecture-overview.md lines 88-93: each CDP connection runs page work on its own OS thread with a current-thread Tokio runtime; each page runtime owns a V8 isolate; `CdpContext::v8_lock` serialises V8 work within one connection, "not a process-wide lock". So the reel-check claim "one shared V8 isolate on one thread" is false for current docs (confirmed again).
- SSRF: README: "Obscura blocks fetches to private/internal IPs by default".
- MCP: docs/Use-the-MCP-server.md: stdio is the default transport. HTTP binds 127.0.0.1 by default. Non-loopback bind needs `--host` and `OBSCURA_MCP_TOKEN`, and "a non-loopback bind is refused without a token of at least 32 bytes". Bearer auth. Origin allowlist: browser requests refused by default (`OBSCURA_MCP_ALLOWED_ORIGINS`). A bind to all interfaces without the token fails closed.
- Advisories and CVEs: GET `/repos/h4ckf0r0day/obscura/security-advisories` returned `[]` (unauthenticated, before the rate limit). WebSearch found no CVE assigned to Obscura. Secondary (newreleases.io, release page summary): v0.1.5 labelled a security release, details not read; v0.2.3 added token auth for DevTools and MCP HTTP and updated the bundled Deno and V8 components. Not verified on primary release notes (the GitHub release body was not fetched).
- Labels: the repo has no `security` or `crash` label (labels: bug, documentation, duplicate, enhancement, good first issue, help wanted, In Progress, invalid, P0, P1, P2, P3, question, Resolved, wontfix).

### 1.4 Windows support

- README "Windows": "x86_64 Windows only (no 32-bit build)". Standard archives are `obscura-x86_64-windows.zip` (rendering, no stealth), `-no-render`, `-stealth` and `-no-render-stealth` variants. All four are listed on v0.2.9 with SHA256 checksums in SHA256SUMS. No Windows arm64 build. Runtime DLLs "beside both executables" (not inspected).
- Caveat: the stealth feature enables wreq with `prefix-symbols` (crates/obscura-net/Cargo.toml). The comment there says "the renaming is only correct on Linux and Android (per wreq's README)". Windows stealth is therefore the least tested configuration (INFERRED from the comment; not tested).
- Build: the stealth build needs CMake, Clang and LLVM (README). Windows stealth build from source is not documented.

### 1.5 CDP coverage gaps that matter for Playwright

- Playwright's own docs (connectOverCDP): "Connecting over the Chrome DevTools Protocol is only supported for Chromium-based browsers." And: "This connection is significantly lower fidelity than the Playwright protocol connection." And: "some of Playwright functionality may be broken upon connecting". So Obscura is outside the stated support scope before any Obscura gap is counted.
- Obscura's own list (docs/Use-with-Playwright.md, "Current limits"): `page.video()` and tracing that needs desktop capture not implemented; BrowserContext storage-state save/restore limited; service workers, native media, some Web APIs, long-tail CSS and compositor behaviour incomplete; PDF not searchable; `document.queryCommandSupported()` reports editing commands unsupported; file upload from frames raises NotSupportedError; Navigation Timing not conformant.
- Open issues that touch the CDP path: #1527 CDP Profiler a no-op (precise V8 coverage returns {}; blocks Vitest coverage); #1648 (P0) Fetch.failRequest not honoured for img subresources; #1852 Fetch interception emits Network.requestWillBeSent before Page.frameNavigated; #1855 XHR timeout not enforced and abort() does not cancel native transport; #1629 EventSource fires open but sends no request; #1678 XPathEvaluator missing (breaks htmx 2.x).
- Playwright features that fail here are the ones above (video, tracing, storage-state, file upload from frames). Full Playwright matrix not run (needs the test plan).

### 1.6 Stealth: can it be off, and is it off by default?

- Off by default. docs/Configure-stealth-and-proxies.md: "`--stealth` is a global flag". README CLI table: `--stealth` default "off", "Enable anti-detection + tracker blocking".
- Can be switched off: yes, it is a runtime flag. Also a build-time choice: the `-no-render` and `none` archives are built without the stealth feature (README archive table: suffix "none" = Stealth transport "No"; "-no-render" = No). A non-stealth build is therefore a different binary, not just a flag.
- What stealth does (quoted from docs/Configure-stealth-and-proxies.md and README "Anti-fingerprinting"): browser-matching TLS ClientHello, ALPN and cipher order; tracker blocklist; bundled webpki roots; per-session fingerprint randomisation (GPU, screen, canvas, audio, battery); `navigator.userAgentData` (Chrome 145); `event.isTrusted = true`; `navigator.webdriver = false`; named identities with a persistent fingerprint seed (v0.2.9, PR #1883).
- Its own doc, "What stealth does not handle": Cloudflare interactive challenges, DataDome and Akamai active challenges, CAPTCHAs, IP rate limits, passive TCP/IP fingerprinting. Purpose is to avoid bot detection.

### 1.7 Licence of bundled third-party parts

- Obscura itself: Apache-2.0 (LICENSE; Cargo.toml `license = "Apache-2.0"`).
- Vendored in vendor/: taffy (MIT, vendor/taffy/LICENSE), cosmic-text (Apache-2.0, LICENSE-APACHE), wreq-util (Apache-2.0, vendor/wreq-util/LICENSE). Vendored wreq-util is pinned to `=3.0.0-rc.12`.
- Dependencies: deno_core 0.412 (V8; licence not re-checked here, deno_core is MIT-licensed per its crate, INFERRED), wreq `=6.0.0-rc.29` (pre-release, licence not checked), BoringSSL via wreq (licence not checked). No NOTICE or THIRD_PARTY file found in the repo root (404 for NOTICE and THIRD_PARTY_LICENSES.md).
- Playwright: Apache-2.0 (npm `license` field and LICENSE file verified).

### 1.8 Open issues: security or crash, counts and worst five

- Open issues: 179 (GitHub search API, `is:issue is:open`, 2026-12-11). Open PRs are the rest of the 338 open items quoted in the reel check.
- Labelled security: 0 (no such label). Labelled crash: 0 (no such label).
- Keyword scan (title or label containing secur, vuln, cve, sandbox, crash, panic, segfault, exploit, leak, overflow, oom, hang, abort, token, auth) over the 99 open issues I could read (pages 1 and 2; pages 3 and 4 hit the rate limit): 11 hits. Honest partial count, not the full 179.
- Worst five (my judgement: security relevance first, then crash and data-correctness impact):
  1. #1880 (2026-12-09, no label): `fix(mcp): browser_console_messages leaks stale logs across navigations and tabs`. Cross-navigation and cross-tab data leak through MCP. Security-relevant.
  2. #1648 (P0, 2026-11-19): CDP Fetch.requestPaused Fetch.failRequest (abort) not honoured for img subresources; CSP does not block. A request-level filter that does not hold is the exact control XR-2 needs.
  3. #1852 (2026-12-09): CDP Fetch interception emits subresource Network.requestWillBeSent before Page.frameNavigated. Ordering problem for any request-level tracking.
  4. #1855 (2026-12-09): XHR timeout never enforced; abort() does not cancel native transport. Resource exhaustion risk.
  5. #1714 (P1, 2026-11-29): same-origin child frame cannot read parent.document (SecurityError). Correctness, not a security hole, included for completeness.
- Crash-type issues with a crash label: none. Crash-like items (hangs, timeouts) are in the P1 list: #1510 Wikipedia fetch times out at the 30 s script deadline while curl loads it.

## Desk recommendation (part 1, before the hands-on run)

Evidence summary: the stealth features are a bot-detection evasion layer (TLS impersonation, fingerprint randomisation, persona identities, tracker blocking) that its own docs say does not beat the major bot managers. The product decision (XR-2) is CDP primitives only, profile-isolated, user-authorised sites. Stealth is opt-in, so the decision is only whether Archeus ships or enables it.

Options (recommended first):

- A. (Recommended) No stealth in the agent browser. Playwright on the installed Chrome, one profile per context, user-authorised sites only, no anti-detection, no persona or TLS impersonation. Obscura not used in the product. Why: Playwright is mature (1.66.0, Apache-2.0, Microsoft team), its CDP support is for Chromium only, and Obscura's stealth is pre-1.0 evasion code on a single-contributor project with untrusted JS in-process, with a Windows stealth build on a documented-unsafe symbol-prefix option and pre-release crates. Matches XR-2 option (a) without stealth. Cost: some sites that bot-block will fail; that is the intended boundary.
- B. Keep Obscura as a test-only tool outside the product, stealth off, run only in the isolated container against pages we own (plan in section 2), and decide after the plan's results. Why: it is cheap to learn from and the test plan answers the open questions on crash rate and memory. Cost: one more dependency to watch; pre-1.0. This does not enable stealth for anyone.
- C. Offer a stealth-on mode for user-authorised sites. Not recommended: it turns the product into a bot-evasion tool, contrary to XR-2's "user-authorised sites" boundary and to the terms of most sites; the stealth docs say it does not handle the challenges that matter. Only revisit with a written legal and terms-of-service review and an owner decision recorded in XR-2.

Recommended owner decision: A now, with B as an optional test-only step (no product impact). Update PV-7 acceptance: no stealth, anti-detection, persona or TLS impersonation; Playwright on the installed Chrome with per-profile contexts.

Questions for the owner (all answered by the owner on 2026-12-12, see each item):
1. Answered, owner Q167 (`.collab/runs/owner-answers-r60.md:98`): Chrome stays the agent browser and Obscura is for internal tests only. The question was whether a non-Chromium engine is needed. The id Q164 clashed with the owner's Q164 (PV-8 audit, `.collab/runs/owner-answers-r60.md:95`), so it is not used.
2. Answered, owner Q166 (`.collab/runs/owner-answers-r60.md:97`): run the Obscura container test (about 2 h, locked-down Docker, own pages, no logins), then decide on stealth with measurements. The id Q165 clashed with the owner's Q165 (PV-41), so it is not used.
3. Answered, owner Q167 (`.collab/runs/owner-answers-r60.md:98`): option C is not wanted; Obscura is never used for agent browsing of other sites. The id Q166 clashed with the owner's Q166, so it is not used.
Answered by the owner on 2026-12-12 (Q166, Q167 above); none is open.

- Q179 (2026-12-12): no card uses Obscura until a need appears; Playwright on the installed Chrome stays the test browser.

## Not checked

- Windows build of Obscura (only the Linux builds ran); source build; WebGL preview build; real-world sites (by design: only our own pages); long-running memory beyond 50 pages; deno_core, wreq and BoringSSL licences at source.
