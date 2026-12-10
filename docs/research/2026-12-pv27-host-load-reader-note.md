# PV-27 host load reader: options for the resource gate

Card fyq1343 (V2 research, Phase A1). Base `be27dd13` (staging head). Read-only research: no source, test or config change, no code run, no network.

Context: `docs/research/2026-12-pv27-resource-gate-adr-draft.md` proposes a start gate in `manager._spawn` that refuses with the numbers when host CPU or free RAM is out of policy. fyq1334 (`D:\Archeus\.collab\runs\triage-fyq1334.md`, row 5) found that no host CPU or RAM load reader exists. `claude_sessions/proc.py:431` reads `/proc/stat` only for process start time (`process_started_at`).

Estimate (written before starting): low 0.5 h / likely 1.0 h / high 2.0 h.

## 1. What the gate needs from a reader

The gate needs three numbers, one of them optional:

| Number | Form | Source of truth in the ADR |
|---|---|---|
| Host CPU busy share | percent over a short window (the last sample pair) | ADR Decision 3, Decision 4 (`cpu_max_pct`) |
| Free physical memory | MB available now (not total minus used of an old sample) | ADR Decision 3 (`free_ram_min_mb`) |
| Sample time | epoch seconds of the sample, so the gate can age it | ADR Decision 4 (`sample_max_age_s`), test `test_stale_sample_is_unmeasured_not_zero` |
| GPU (optional) | utilisation % and memory used/total | ADR "Not decided"; open point in section 3 |

Freshness and call rate:
- Called once per execution start (ADR Decision 1: `_spawn`), plus once per held resume tick. Verification checks may add calls (ADR Decision 2, open gap r65-3).
- A sample that is older than `sample_max_age_s` must read as unmeasured, not as zero (ADR test name `test_stale_sample_is_unmeasured_not_zero`).
- CPU busy share needs two counter samples. A reader that measures on demand must block for the window; a reader on a sampler thread does not.

Cost budget (proposed): the gate call adds at most 300 ms to a start, and the in-transaction read adds no I/O. The ADR already says the gate reads a cache and never the sampler inside the writer transaction (Decision 6, test `test_gate_reads_cache_not_sampler_inside_writer_transaction`). With a cache the start-path cost is a dict lookup, far under 300 ms. The real cost sits on the sampler thread, which must stay off the start path.

Cold start: the first CPU pair exists only after one sampling interval. Until then the gate has no CPU number. This needs a rule, see section 3.

## 2. Options

### (a) Stdlib only (ctypes on Windows, `/proc` on Linux)

How it works:
- Windows: `GetSystemTimes` (idle, kernel, user FILETIMEs). Busy share between two samples = `((kernel + user) - idle) delta / (kernel + user) delta`. Memory from `GlobalMemoryStatusEx` with `MEMORYSTATUSEX.dwLength` set before the call; available physical memory is `ullAvailPhys`. Both via `ctypes.WinDLL('kernel32')`.
- Linux: `/proc/stat` first line `cpu user nice system idle iowait irq softirq steal ...`. Busy = total minus `idle` minus `iowait`, from two samples. Memory from `MemAvailable` in `/proc/meminfo` (kB).
- macOS: no reader in V1.x (ADR Decision 3 says "unmeasured"). `os.getloadavg` is a load average, not a CPU share, and does not exist on Windows; rejected as the signal.

Reuse, with the precedent that already exists:
- `claude_sessions/proc.py:26` defines `WINDOWS = os.name == 'nt'`. It is in `__all__` (`proc.py:20-23`).
- `claude_sessions/proc.py:334-343` and `:379-391`: `ctypes.windll.kernel32` calls (`OpenProcess`, `GetExitCodeProcess`, `GetProcessTimes`) inside `if WINDOWS:`, with `ctypes.c_ulong` and `ctypes.byref`. This is the pattern for a plain call.
- `archeus/core/homes.py:83-106` (`_win_api`, `_win_name`): `functools.lru_cache` on the kernel32 function, `argtypes` and `restype` set once, a fail-soft return of None. This is the pattern for a cached, typed call.
- `archeus/node/isolation.py:2083-2084`: `import ctypes as C` / `from ctypes import wintypes as W` under `if WINDOWS:`.
- `claude_sessions/proc.py:403` (`open('/proc/%d/stat')`) and `:431` (`open('/proc/stat')`) show the Linux read style: plain `open()`, no dependency.
- `archeus/core/routing/usage.py:1-10` (module docstring): a feed read is "an in-memory lookup", and "the legacy poller refreshes its cache on its own thread". This is the cache-and-poller shape the ADR wants for the host sampler.
- Tooling only, not product code: `tools/v2_research/a0c_run/q2_run.py:214-222` reads process CPU and RAM by PID with stdlib ctypes ("the venv has no psutil").

Cost per call:
- Cache read (gate path): microseconds.
- Sampler: one `GetSystemTimes` plus one `GlobalMemoryStatusEx` call on Windows, two `/proc` reads on Linux, each a few microseconds to low milliseconds. Cost per sample is to verify by timing on both platforms, not measured here.

Failure modes:
- Windows: `GetSystemTimes` or `GlobalMemoryStatusEx` returns 0 (failure) or a struct not sized right (`dwLength` unset). Result must be "unmeasured", never 0%. `GetLastError` to check.
- Linux: `/proc` missing (some containers, `/proc` masked), or `MemAvailable` absent on old kernels (before 3.14). Result: unmeasured.
- Counter wrap or a sample pair of zero total ticks (busy divided by zero). Result: unmeasured for that pair.
- Thread death: a sampler thread that dies leaves a stale cache. The age check (`sample_max_age_s`) makes that visible as unmeasured after the age limit.

Dependency added: none.

Where it would live: the reader and sampler thread in `archeus/node` (new module next to `archeus/node/local.py`; the node layer already owns host facts such as `disarmed()` at `archeus/node/local.py:1062`). Core reads the cache through a node accessor, as ADR Decision 3 says. Core already imports `archeus.node` in `archeus/core/execution/manager.py` (grep hit, import line not opened), so the seam exists. The `infra` layer is not the place: the ADR puts the policy in Core and the sample in the node.

### (b) psutil as a new dependency

How it works: `psutil.cpu_percent(interval=...)` blocks for the interval it is given. `psutil.virtual_memory().available` gives free physical memory. On Windows psutil uses the Win32 API underneath, on Linux `/proc`.

Cost per call: `cpu_percent` with an interval blocks that long on the caller, so it must run on the sampler thread. Without an interval it returns a value since the last call, which is the cache pattern. The exact overhead per call: to verify.

Failure modes: import failure if the wheel is missing for the Python version (`requires-python = ">=3.10"`, `pyproject.toml:14`; the wheel set for the 3.10-3.14 range is to verify); a `psutil.Error` on a restricted process (the repo already catches `psutil.Error` in `tools/v2_research/a0a_bench.py:201,214`).

Dependency added: one runtime dependency. Today `pyproject.toml` has no runtime `dependencies` key at all; only `[project.optional-dependencies]` `dev = ["pytest"]` and `gui = ["PyQt6", "PyQt6-WebEngine"]` (`pyproject.toml:79-81`). Adding psutil would be the first runtime dependency. psutil appears only in `tests/v1/unit/test_r53_fyq308_mutate.py:14` (import), `tools/v2_research/a0a_bench.py:192-198` (optional import, `UNVERIFIED` fallback) and `tools/v2_research/requirements-a0a.txt:5` (optional; the version is marked UNKNOWN there). The product code does not use it.

Where it would live: the same node sampler as (a). A dependency decision is not a placement decision.

### (c) Subprocess: PowerShell `Get-CimInstance`, `nvidia-smi` for GPU

How it works:
- Windows CPU: `Get-CimInstance Win32_Processor | Select LoadPercentage`; RAM: `Get-CimInstance Win32_OperatingSystem` with `FreePhysicalMemory` (KB).
- GPU: `nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total --format=csv`.
- Linux: `nvidia-smi` for GPU; CPU and RAM from `/proc` (no reason to spawn a process there).

Cost per call: PowerShell 5.1 start-up plus CIM query is on the order of hundreds of milliseconds to over a second on a cold start on Windows. This is not measured here (no run allowed); to verify. Either way it is too slow for every start against a 300 ms budget, so it can only run on a sampler thread, never on the start path. `nvidia-smi` start-up cost: to verify.

Failure modes: PowerShell policy or missing module, `nvidia-smi` absent on non-NVIDIA hosts (a missing tool must read as "no GPU", not as 0%), output parsing of localised CSV, a child process window flashing (the repo uses `no_window_flags` at `claude_sessions/proc.py`, the `creationflags` in the `subprocess.run` near line 436 is the existing pattern). A process spawn per sample also adds handles and PID churn on a machine the gate is meant to protect.

Dependency added: none (PowerShell and `nvidia-smi` are on the host), but both are external programs whose presence and output format is not under our control.

Where it would live: the node sampler only. It fits the GPU question, not the CPU and RAM numbers.

## 3. Recommendation and owner points

Recommendation: option (a), stdlib only, in `archeus/node`, one sampler thread that keeps the last sample with its time; Core reads only the cache. Reason: no new dependency, the ctypes and `/proc` patterns already exist in `claude_sessions/proc.py` and `archeus/core/homes.py`, the cache-and-poller shape already exists in `archeus/core/routing/usage.py`, and the start path stays a memory read. Keep (c) for GPU only, outside the first version, if the owner wants GPU at all.

Recommendation on the gaps the ADR leaves open:
- Cold start: until two CPU samples exist the gate has no CPU number. Proposed rule for the owner: treat as unmeasured (see failure policy below), not 0%.
- Failure policy: ADR Open question 6 already recommends fail closed on Windows and fail open elsewhere with "unmeasured" shown in Attention. This note adds that a `GetSystemTimes` or `GlobalMemoryStatusEx` failure and a missing `/proc` have different causes, so the policy should be per signal, not per OS. Owner to decide.
- GPU: out of the first version, unless the owner wants it. If in, it is option (c) on the sampler thread, with "no nvidia-smi" meaning "no GPU", not 0%.
- Sampling interval: the ADR says "every few seconds". The interval sets the CPU window. Owner to confirm.
- Dependency: owner to confirm "no new runtime dependency" as a rule, since psutil is the only alternative.

Cite error to fix in the ADR (not changed here): the ADR cites `_resume` at `manager.py:908` (Decision 1). On `be27dd13` `def _resume` is at `archeus/core/execution/manager.py:980`. `_spawn` at `:278` is correct.

## Not checked

- No measurement: no call to `ctypes`, `psutil`, PowerShell, `nvidia-smi` or any `/proc` read was run. Timings above are "to verify".
- Win32 struct details (`MEMORYSTATUSEX` field sizes, `FILETIME` arithmetic, `GetSystemTimes` return value semantics): from memory of the public API, to verify against Microsoft docs before implementation.
- Linux `/proc/stat` field order and `MemAvailable` kernel version: from memory, to verify on a Linux host.
- psutil wheel availability for every Python in `requires-python` and its exact per-call overhead: to verify (no network).
- PowerShell and `nvidia-smi` start-up times: to verify.
- The ADR's other cites (`engine.py:293-302`, `executions.py:120-126`, `:211`, `entities.py:1075`, `local.py:1526`) were not opened here; only the ones listed above were read.
- `archeus/core/execution/manager.py` import line for `archeus.node`: matched by grep, not opened.
- Other `.collab` triage files beyond `triage-fyq1334.md` were not read.
