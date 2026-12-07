# V2-A0a owner run sheet: STT engine install and bench (card fyq1051)

State: 2026-12-07. Base: b46a1bbd (staging head, last two batches merged). Phase A0, kind docs.
Research and docs only. Nothing was run, installed, downloaded or benchmarked for this note.
Every claim cites file:line on base b46a1bbd. UNKNOWN = the repo does not say.

Short keys: **A1R** = `docs/research/2026-12-v2-a1-readiness.md`. **A0a-R** = `docs/research/2026-12-v2-a0a-results.md`.
**A0a-H** = `docs/research/2026-12-v2-a0a-harness-design.md`. **A0a-S** = `docs/research/2026-12-v2-a0a-survey.md`.
**A0a-C** = `docs/research/2026-12-v2-a0a-clip-sources.md`. **REG** = `docs/research/2026-12-v2-licence-register.md`.
**EL** = `docs/research/2026-12-v2-a1-endpoint-latency-design.md`. **r59** = `D:\Archeus\.collab\runs\owner-answers-r59.md`.
**r52** = `D:\Archeus\.collab\runs\owner-answers-r52.md`. **Bench** = `tools/v2_research/a0a_bench.py`.
**Fetch** = `tools/v2_research/a0a_fetch.py`.

---

## 1. What the run proves, and which A1 rows it closes

The run is the A1R row **E7** owner action (A1R:29, verdict OPEN-OWNER-ACTION + OPEN-WORK). A1R:29 cites
A0a-R:15-16 (faster-whisper not installed, whisper.cpp binary absent), A0a-R:73 (install needs owner decision)
and A0a-R:61-64 (no row measured).

What one run on this PC produces (per clip, per engine, `Bench:250-262`):
- WER (`wer`), processing time (`processing_time_s`), real-time factor (`rtf`), CPU seconds (`cpu_time_s`),
  whole-process peak RAM in MB (`peak_ram_mb`), and for faster-whisper the load and decode split (`load_s`, `decode_s`,
  `Bench:40-46`).
- Engines in scope: faster-whisper small int8 and base int8 (`--model` folders), whisper.cpp base (`--model` ggml file
  plus `--whisper-cpp` binary). The 23-clip set is in A0a-R:55.

Rows it moves or closes:

| A1R row | Effect of this run | Why |
|---|---|---|
| E7 (PV-1 acceptance) | Partly. Closes the "this PC" measurements only | A1R:29 needs a dated report covering every V2 §3.1 dimension on the full hardware matrix. Q-A0a-9 says "this PC only to start" (r59:15). One PC is not the matrix. The matrix owner question is open (A1R E21, GATE:181 PV1-Q7) |
| E17 (Q-A1-5 and Q-A1-6 thresholds) | Feeds the input. Does not close the thresholds | r59:48 "Q-A1-5 and Q-A1-6 thresholds stay open until the A0a report". The thresholds themselves stay an owner decision (A1R:39) |
| E16 (endpoint latency) | Does NOT close | The bench times a whole clip handed in at once (`Bench:236-244`). A0a-H:17-18 says `processing_time_s` is not end-of-speech latency and endpoint latency is NOT MEASURED. Needs W2 (A1R:74, EL) |
| E14 (licence attribution, Whisper weights) | Does NOT close, and it gates the run | REG:47 row 2 CONFLICT (MIT vs apache-2.0 on the large-v3 card). Q-A0a-8 "close licence gate before any run" (r59:15). See section 2 |
| E12, E9, E13, E18, E19, E21 to E23 | No effect | Telemetry, P26, idle invariant, PV-2 and PV-3 notes, matrix and go-ahead are not A0a outputs (A1R:34, :31, :35, :40, :41, :43 to :45) |
| E24 (Python 3.10 wheels) | Gives one data point for faster-whisper only | See section 2, Python. Does not settle onnxruntime (A1R:46, E24 CONFLICT) |

Correction to the readiness note. A1R:73 (W1) and A0a-R:72 say the `faster_whisper` and `whisper_cpp` adapters
are stubs. At base b46a1bbd they are real: `faster_whisper` at `Bench:28-47`, `whisper_cpp` at `Bench:86-110`.
Only `sherpa_onnx` is still a stub (`Bench:117-118`). A0a-R is dated 2026-12-06 and predates this. W1 as written is stale.

---

## 2. Before you start

### 2.1 Gates that must be closed first

- **Licence gate (blocker).** Q-A0a-8 says "close licence gate before any run" (r59:15). The Whisper weights row is
  CONFLICT (REG:47; A1R:36, E14; PRIM C1 at A1R:176-181). The owner must rule on which licence applies, or record
  that the local measurement is accepted while the shipping question stays open. UNKNOWN which of these the owner
  picks. Do not start until this is answered.
- **Install approval (open).** The owner model approval A-A0A-1206b (r52:437) covers model files only, not installs.
  A0a-R:73 and A1R:64 (O-2) leave the installs as an owner decision. Do not install until the owner says yes.
- **Clip download approval** is already given: A-A0A-1206 (r52:431) and the fetch refuses without
  `--approved A0A-1206` (`Fetch:3`, `Fetch:25`, `Fetch:394-396`). Models may already be on disk
  (A0a-R:31-45, folder `D:/archeus-worktrees/_scratch/a0a-models`). Check before downloading again.

### 2.2 Machine state

- Run rule (repo copy): do not start if CPU load is above about 60 %, free RAM is under about 4 GB, GPU is above
  about 70 % (not used here), or another heavy job of ours runs. Run at below-normal priority, no console window,
  thread cap at half the cores or fewer, and a small sample first (A0a-H:151-154). Source of the rule is the user's
  global CLAUDE.md, not this repo (A0a-H:149).
- Last numbers taken: CPU median 44 %, free RAM 7.41 GB (A0a-R:25-27). These are old. Re-measure on the day.
- Close heavy apps: the repo does not name any. UNKNOWN which apps the owner runs. Use the top-process check in step 0.
- Power plan: UNKNOWN. The repo does not say. Owner choice.
- Thread cap: `_threads()` is half the logical cores by default (`Bench:24-25`), or `--threads N` (`Bench:274`).
  The core count of this PC is UNKNOWN in the repo. Read it in step 0.

### 2.3 Disk and RAM

Sizes from the repo, bytes:

| Item | Size | Source |
|---|---|---|
| Clip archives (en test-clean, it_it test, DEMAND noise) | about 1.2 GB (346 MB + 658 MB + about 241 MB) | A0a-C:142-148; it_it 657,731,057 bytes (A0a-C:47) |
| faster-whisper small int8 folder (model.bin 483,546,902; config 2,370; tokenizer 2,203,239; vocabulary 459,861) | 486,212,372 bytes (about 0.49 GB) | A0a-R:37-40 |
| faster-whisper base int8 folder (model.bin 145,217,532; config 2,309; tokenizer 2,203,239; vocabulary 459,861) | 147,882,941 bytes (about 0.15 GB) | A0a-R:41-44 |
| whisper.cpp base ggml-base.bin | 147,951,465 bytes (142 MiB) | A0a-R:45; A0a-S:24 |
| Model files total | 782,046,778 bytes (about 0.78 GB) | sum of the three rows above |
| Installs: faster-whisper wheel, ctranslate2 wheel (cp310 win_amd64 exists), whisper.cpp zip, venv | UNKNOWN (A0a-S:11, :22 give no sizes) | |
| Extracted clip WAV and FLAC files | UNKNOWN | the repo gives archive sizes only |

- Disk: at least 2.0 GB free for archives plus models, and the install and extraction sizes that are UNKNOWN. Check
  free space in step 0 and record it.
- RAM: peak RAM per engine is UNVERIFIED. A0a-H:40 cites a 2 GB figure for the low-end class from the gate plan, with
  no source. The 812.4 MB in A0a-H:82 is an example line, not a measurement. Free-RAM floor is 4 GB (A0a-H:152).

### 2.4 Python

- Use Python 3.10 for the A0a engines. faster-whisper is `py3-none-any` with requires_python >=3.9, and its native
  ctranslate2 4.9.2 has a cp310 win_amd64 wheel (A0a-S:11).
- onnxruntime needs Python 3.11 or later for the latest versions (A0a-S:127, :153). It is not used by the faster-whisper
  or whisper.cpp steps. It matters for the A1 sidecar, not this run. A1R:46 (E24) is the CONFLICT row.
- Which Python is installed is UNKNOWN. List them with `py -0`.
- Use a venv, not the system Python, so the install can be removed cleanly (section 5). The repo has no venv command
  (the venv command is in step 2; the repo has the pinned requirements file, no venv script).

### 2.5 Nothing is sent off the machine

- The bench makes no network call. `faster_whisper` refuses a model name that would download (`Bench:36-37`).
  `whisper_cpp` needs an explicit binary and never searches PATH or downloads (`Bench:86-94`, docstring `Bench:87`).
- The fetch does HTTP GET only, with User-Agent `archeus-research/0.1` (`Fetch:26`), and only with the approval flag.
- The installs in step 2 and 3 do reach PyPI and GitHub (inbound downloads). They send nothing about the user.
- Results files contain hypothesis text of public corpora and timings. They hold no personal data. Do not paste
  the clips or the lock file's local paths into any outside service.

---

## 3. Steps (PowerShell)

Paths below use the folders from the results file (A0a-R:31-55). Replace them if the owner picks other folders.
Keep every output folder outside the repo (`Fetch:387-391`). Run each step in order. Stop at the first failure.

**Step 0. Machine check (not a repo command; the rule in section 2.2).**
```
Get-CimInstance Win32_Processor | Select-Object LoadPercentage, NumberOfLogicalProcessors
Get-CimInstance Win32_OperatingSystem | Select-Object @{n='FreeRAMGB';e={[math]::Round($_.FreePhysicalMemory/1MB,2)}}
Get-PSDrive -PSProvider FileSystem | Select-Object Name, @{n='FreeGB';e={[math]::Round($_.Free/1GB,2)}}
Get-Process | Sort-Object CPU -Descending | Select-Object -First 8 Name, Id, CPU
```
- Does: reads CPU load, logical cores, free RAM, free disk, and the top processes.
- Time: under 1 minute. Repeat the CPU line 5 times, 2 s apart (the CLAUDE.md rule).
- Means it worked: median load under 60, free RAM over 4 GB, free disk over 2.0 GB plus the install sizes, no other
  heavy job of ours in the list. Otherwise stop and wait.

**Step 1. Python 3.10 check (not a repo command).**
```
py -0
py -3.10 --version
```
- Does: lists installed Pythons and confirms 3.10.
- Time: under 1 minute.
- Means it worked: a line "Python 3.10.x". If there is no 3.10, the install of 3.10 is an owner decision (section 2.1).

**Step 2. Create a venv and install the pinned A0a requirements (closed by fyq1056, pin file in the repo).**
```
py -3.10 -m venv D:\archeus-worktrees\_scratch\a0a-venv
D:\archeus-worktrees\_scratch\a0a-venv\Scripts\python.exe -m pip install -r D:\archeus-worktrees\pv20-fyq1056\tools\v2_research\requirements-a0a.txt
```
- Does: makes a venv outside the repo and installs `tools/v2_research/requirements-a0a.txt` into it: faster-whisper
  1.2.1 (`licence register :46`, `a0a survey :10`), ctranslate2 4.9.2 (`a0a survey :11`, cp310 win_amd64 wheel at
  `:183-185`), and psutil (UNKNOWN version, optional). Other dependencies are left to pip.
- Repo status: pinned file added (fyq1056). OWNER decision: the licence register names CTranslate2 4.9.1 (`register :48`,
  licence checked at the v4.9.1 tag) while the file pins 4.9.2, the one with a confirmed Python 3.10 Windows wheel.
  The install is still the owner's step; no card installs it.
- Time: low 3 min, likely 8 min, high 30 min (network and wheel size UNKNOWN).
- Means it worked: `D:\archeus-worktrees\_scratch\a0a-venv\Scripts\python.exe -c "import faster_whisper, ctranslate2; print('ok')"`
  prints `ok`. This check is not a bench command.
- Time: low 3 min, likely 8 min, high 30 min (network and wheel size UNKNOWN).

**Step 3. whisper.cpp binary (MISSING in the repo).**
- Download the Windows x64 zip of the upstream release (A0a-S:22 names GitHub release b5907 with
  `whisper-bin-x64.zip`). Unzip to `D:\archeus-worktrees\_scratch\whisper-cpp-bin\`. Find the CLI exe (A0a-R:16
  names `whisper-cli` or `main`; name UNVERIFIED).
- Does: puts the binary where the bench can be pointed at it. The bench never searches for it (`Bench:91-92`).
- Repo status: **MISSING**. No script in the repo fetches the release, and no checksum is recorded for it. A card
  would need to add a fetch with a recorded SHA-256, like the clip fetch does (`Fetch:101`, `LOCK_NAME` at `Fetch:29`).
- Time: low 3 min, likely 10 min, high 30 min (zip size UNKNOWN).
- Means it worked: the exe runs and prints its help text. Check with `<exe> -h`. This is not a bench command.
- Outcome (fyq1052): FLAC is refused, not converted. The bench says the input must be the 16 kHz WAV the upstream CLI
  expects (`tools/v2_research/a0a_bench.py:91`). The LibriSpeech clips are FLAC (`Fetch:189`). `whisper_cpp` now raises
  `NotImplementedError: whisper.cpp needs 16 kHz WAV; FLAC is not converted ...` before it starts the binary
  (`a0a_bench.py:100-101`). The repo has no FLAC decoder (`requirements-docs.txt` has none) and the stdlib has none, so
  no conversion was added. Step 10 therefore records that error on every clip until WAV clips or an approved converter
  exist. Owner decision.

**Step 4. Check the model files (fetch tool `--verify`, closed by fyq1056; read only).**
```
py D:\archeus-worktrees\pv20-fyq1056\tools\v2_research\a0a_fetch.py --verify D:\archeus-worktrees\_scratch\a0a-models\whisper-cpp-base\ggml-base.bin
py D:\archeus-worktrees\pv20-fyq1056\tools\v2_research\a0a_fetch.py --verify D:\archeus-worktrees\_scratch\a0a-models\faster-whisper-small-int8\model.bin
py D:\archeus-worktrees\pv20-fyq1056\tools\v2_research\a0a_fetch.py --verify D:\archeus-worktrees\_scratch\a0a-models\faster-whisper-base-int8\model.bin
```
- Does: hashes each file and compares it with the expected sha256 in `a0a_clips.json` key `model_sha256`, keyed by
  folder and file name. A mismatch exits 1, names the file and deletes nothing. A file with no expected hash exits 2.
  `--sha256 HEX` overrides the manifest value. The hashes are copied from the results file (`A0a-R:38`, `:42`, `:45`).
- Fallback, same result: `Get-FileHash -Algorithm SHA256 <file>` (the verify command above reads the same bytes).
- Expected hashes: ggml-base.bin `60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe` (A0a-R:45);
  small model.bin `3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671` (A0a-R:38);
  base model.bin `d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9` (A0a-R:42).
- Note: these are local hashes, not checked against the hub (A0a-R:51).
- Time: under 2 minutes.
- Means it worked: all three match. If a file is missing, the model download is a separate step that the repo does not
  script (MISSING; the results file records a download, A0a-R:33, done by a step not in the repo).

**Step 5. Clip set (only if not already on disk).**
```
py D:\archeus-worktrees\pv20-fyq1051\tools\v2_research\a0a_fetch.py --dest D:\archeus-worktrees\_scratch\a0a-clips
py D:\archeus-worktrees\pv20-fyq1051\tools\v2_research\a0a_fetch.py --dest D:\archeus-worktrees\_scratch\a0a-clips --approved A0A-1206
```
- Does: the first call prints the plan and refuses with exit 2 (`Fetch:394-396`). The second downloads about 1.2 GB,
  writes the archives, extracts clips, writes `a0a_clips.lock.json` (`Fetch:29`, `Fetch:324-325`), the bench
  manifest `a0a_bench_manifest.jsonl` (`Fetch:30`, `Fetch:353`) and `ATTRIBUTION.txt` (`Fetch:352`).
- Use the repo checkout at b46a1bbd or later. UNKNOWN whether the owner's `D:\Archeus` checkout has these files.
- Time: low 5 min, likely 15 min, high 60 min (network UNKNOWN; 1.2 GB).
- Means it worked: the output prints `bench manifest: ... (23 clips)` (`Fetch:353`) and each lock line has a sha256.
  A0a-R:55 says 23 clip lines already exist, so the owner may skip this step.

**Step 6. Set the working folder to the clip folder (optional since fyq1052).**
```
Set-Location D:\archeus-worktrees\_scratch\a0a-clips
```
- Before fyq1052 the bench passed the manifest's relative `audio` path to the engine unchanged (`Fetch:343` writes it
  relative to `--dest`), so the run only worked from the clip folder. Now the faster-whisper and whisper.cpp adapters
  resolve it against the manifest's own folder (`a0a_bench.py:28-30`, `:49`, `:105`, `:290`). An absolute path stays as it is.
  So this step is optional: run it or not; `--manifest` may also be absolute.
- Time: instant.
- Means it worked: `Get-ChildItem clips | Select-Object -First 1` lists a file.

**Step 7. faster-whisper small, sample first (10 clips).**
```
$env:OMP_NUM_THREADS = "4"
$p = Start-Process -FilePath "D:\archeus-worktrees\_scratch\a0a-venv\Scripts\python.exe" -ArgumentList 'D:\archeus-worktrees\pv20-fyq1051\tools\v2_research\a0a_bench.py','--manifest','a0a_bench_manifest.jsonl','--engine','faster-whisper','--model','D:\archeus-worktrees\_scratch\a0a-models\faster-whisper-small-int8','--threads','4','--limit','10','--out','D:\archeus-worktrees\_scratch\a0a-results\fw-small-sample10.jsonl' -PriorityClass BelowNormal -WindowStyle Hidden -Wait -PassThru
$p.ExitCode
```
- Flags and where they are in the bench: `--manifest` `Bench:269`, `--engine` `Bench:270`, `--out` `Bench:271`,
  `--limit` `Bench:272` (default 10, 0 means all), `--model` `Bench:273`, `--threads` `Bench:274`.
- `OMP_NUM_THREADS` is not read by the bench. It is set here as the CLAUDE.md rule asks. The thread count the engine
  uses comes from `--threads` (`Bench:41`). `Start-Process -PriorityClass BelowNormal` is the owner-side priority;
  the bench sets priority only for whisper.cpp (`Bench:101`). `-WindowStyle Hidden` hides the window.
- Does: transcribes 10 clips with the small int8 model, writes one JSON line per clip.
- Time: low 2 min, likely 5 min, high 15 min. Estimate only: no real-time factor is measured anywhere in the repo.
  The first clip includes the model load (`Bench:40-42`).
- Means it worked: `$p.ExitCode` is `0` (`Bench:288`). Every line of the `.jsonl` has `"error": null`, a numeric
  `wer`, `processing_time_s`, `rtf` and `peak_ram_mb`. A non-zero exit or `error` text means failure.
  `NotImplementedError: needs package faster-whisper` means step 2 did not install it. `needs a local model folder`
  means the `--model` path is wrong (`Bench:37`).

**Step 8. faster-whisper small, all 23 clips (after step 7 looks right).**
Same command as step 7 with `'--limit','0'` and `--out` set to `fw-small-all23.jsonl`. Optional whole-run cap by hand:
```
Wait-Process -Id $p.Id -Timeout 3600
if (-not $p.HasExited) { Stop-Process -Id $p.Id }
```
- Repo status: `--limit 0` is in the repo (`Bench:272`). Closed by fyq1056: each faster-whisper clip now has the same
  900 s cap as whisper.cpp (`FASTER_WHISPER_TIMEOUT_S` in `tools/v2_research/a0a_bench.py`, next to `WHISPER_CPP_TIMEOUT_S`).
  An over-limit clip writes an error row `TimeoutError: faster-whisper ran over 900 s; the thread was left running` and
  the run goes on. The thread cannot be killed in-process, so it lives until the bench process exits; the cap above
  kills only the PID of this run and is still the way to stop the whole run.
- Time: low 5 min, likely 25 min, high 2 h (estimate; RTF unmeasured).
- Means it worked: same as step 7, 23 lines, exit 0.

**Step 9. faster-whisper base int8, sample then all (same as steps 7 and 8).**
Change `--model` to `D:\archeus-worktrees\_scratch\a0a-models\faster-whisper-base-int8` and the `--out` names to
`fw-base-*.jsonl`. Time: low 5 min, likely 20 min, high 90 min (estimate).

**Step 10. whisper.cpp base, sample then all.**
```
py D:\archeus-worktrees\pv20-fyq1051\tools\v2_research\a0a_bench.py --manifest a0a_bench_manifest.jsonl --engine whisper-cpp --model D:\archeus-worktrees\_scratch\a0a-models\whisper-cpp-base\ggml-base.bin --whisper-cpp D:\archeus-worktrees\_scratch\whisper-cpp-bin\<CLI name>.exe --threads 4 --limit 10 --out D:\archeus-worktrees\_scratch\a0a-results\cpp-base-sample10.jsonl
```
- Flags: `--whisper-cpp` `Bench:275`, `--model` `Bench:273`. The bench builds the child command with `-m`, `-f`,
  `-t`, `-np`, `-otxt`, `-of` (`Bench:97`) and `-l` for the manifest language (`Bench:100`). The flag names come from
  the upstream README and are UNVERIFIED offline (`Bench:87-88`). Check them with the CLI's `-h` before the run.
- The bench gives the child BELOW_NORMAL priority and no window (`Bench:101`) and a 900 s limit (`Bench:17`).
- Time: low 3 min, likely 10 min, high 40 min (estimate).
- Means it worked: as in step 7. A line with `whisper.cpp exit N` means the CLI failed (`Bench:106-108`). A line with
  `NotImplementedError: whisper.cpp needs 16 kHz WAV` is the FLAC refusal from step 3 (fyq1052): no clip was run.

**Step 11. sherpa-onnx: not run.** The adapter is a stub (`Bench:117-118`) and no model is approved for it
(A0a-R:17). Skip.

**Step 12. Endpoint latency: not measured by any step.** The bench does not take a speech-end time (A0a-H:18, `Bench:236-244`).
EL describes the planned measure. Its build is W2 (A1R:74) and is not part of this run.

---

## 4. What to send back

Send back, from the `--out` folders (absolute paths as in section 3):
1. `D:\archeus-worktrees\_scratch\a0a-results\fw-small-sample10.jsonl`, `fw-small-all23.jsonl`
2. `D:\archeus-worktrees\_scratch\a0a-results\fw-base-sample10.jsonl`, `fw-base-all23.jsonl`
3. `D:\archeus-worktrees\_scratch\a0a-results\cpp-base-sample10.jsonl`, `cpp-base-all23.jsonl`
4. `D:\archeus-worktrees\_scratch\a0a-clips\a0a_clips.lock.json` (hashes and sizes, no audio)
5. The step 0 output (CPU samples, free RAM, free disk, top processes) and the `$p.ExitCode` values
6. The `pip` version line from step 2 and the `<exe> -h` output from step 3

Where to put them: UNKNOWN in the repo. Suggest `D:\Archeus\.collab\runs\` with the file names above, so the
results can be filled into A0a-R section 5. Do not send the clips, the archives or the model files.

---

## 5. How to undo it

| What | Where | How to remove | Repo command |
|---|---|---|---|
| Python venv with faster-whisper and ctranslate2 | `D:\archeus-worktrees\_scratch\a0a-venv` | `Remove-Item -Recurse -Force D:\archeus-worktrees\_scratch\a0a-venv` | MISSING (no uninstall in repo) |
| whisper.cpp binary zip and unzipped folder | `D:\archeus-worktrees\_scratch\whisper-cpp-bin` | `Remove-Item -Recurse -Force` on that folder | MISSING |
| Clip archives, clips, lock file, manifest | `D:\archeus-worktrees\_scratch\a0a-clips` | `Remove-Item -Recurse -Force` on that folder, about 1.2 GB. Ask the owner first | none |
| Model files (approved to keep on this PC, r52:437) | `D:\archeus-worktrees\_scratch\a0a-models` | Keep. Remove only if the owner says so | none |
| Results files | `D:\archeus-worktrees\_scratch\a0a-results` | Keep for the report | none |
| Any system-wide pip install | not done here, because step 2 uses the venv | none needed | none |

- No step writes to the repo: the bench writes only to `--out`, and the fetch refuses to write inside the git work tree
  (`Fetch:389-391`). The `.jsonl` results are the only new files.
- Nothing in the run changes the PC's power plan, services or registry. UNKNOWN for any owner-side changes.
- Do not delete anything outside these folders. Ask before deleting clips or models (CLAUDE.md rule on deletion).

---

## 6. Time estimate for the owner (hours, low / likely / high)

Estimates only. No timing is measured anywhere in the repo, and the real-time factor is UNKNOWN, so the bench rows
are the least certain.

| Part | Low | Likely | High |
|---|---|---|---|
| Step 0 and step 1 (checks, Python) | 0.05 | 0.1 | 0.3 |
| Step 2 (venv and pinned install, pin file in repo) | 0.05 | 0.15 | 0.5 |
| Step 3 (whisper.cpp download and unzip, MISSING) | 0.05 | 0.15 | 0.5 |
| Step 4 (hash check) | 0.02 | 0.05 | 0.1 |
| Step 5 (clip fetch, skip if on disk) | 0 | 0.25 | 1.0 |
| Steps 6 to 7 (set folder, sample 10 clips, small) | 0.05 | 0.1 | 0.25 |
| Step 8 (23 clips, small) | 0.1 | 0.4 | 2.0 |
| Step 9 (base, sample and all) | 0.1 | 0.35 | 1.5 |
| Step 10 (whisper.cpp, sample and all) | 0.05 | 0.2 | 0.7 |
| Section 4 (send back) | 0.05 | 0.1 | 0.25 |
| **Total** | **0.5** | **1.9** | **7.1** |

The high total is driven by the RTF being unmeasured and by the install and download sizes being UNKNOWN.

---

## 7. Gaps the owner or a card must close

- Licence ruling on the Whisper weights (E14, Q-A0a-8). Owner.
- Install approval for faster-whisper, ctranslate2 and the whisper.cpp binary (O-2, A1R:64). Owner.
- MISSING in the repo: a checked fetch for the whisper.cpp binary (step 3); an uninstall or cleanup command. A card would add these.
- Closed by fyq1056: the pinned requirements file for the venv (step 2, `tools/v2_research/requirements-a0a.txt`), the sha256
  check of model files (step 4, `a0a_fetch.py --verify`, hashes in `a0a_clips.json` `model_sha256`) and the 900 s per-clip
  limit for faster-whisper (step 8). Open for the owner: the CTranslate2 4.9.1 versus 4.9.2 choice (step 2).
- UNVERIFIED: the whisper.cpp flag names (`Bench:87-88`). Whether the CLI reads FLAC is moot now: the adapter refuses
  FLAC (fyq1052, step 3). Open: WAV clips or an approved converter (owner).
- Fixed (fyq1052): the relative-path run bug (step 6). Stale adapter text corrected in A1R:73 and A0a-R:72 (see section 1).
- Endpoint latency has no step (E16, W2).

No code, tests or existing docs were changed for this note. The bench was not run and nothing was installed.
