"""Plan→Execute — two-model run from the launcher.

Plan a task headlessly with an accurate model (default Opus 5), let the user
approve/edit the plan, then launch an interactive session with a cheaper/faster
model (default Sonnet 5) seeded with the approved plan. Big token savings:
expensive reasoning happens once, execution runs on the cheap tier.

The plan is written to <project>/.archeus/plan-latest.md and the execution
session gets a SHORT `--append-system-prompt` pointer (avoids the Windows argv
length limit — the model reads the full plan from disk with its own tools).
"""

import json
import os
import re
import subprocess
import time

from . import config as _c
from . import llmcall as _llmcall
from . import store

PLAN_FILE = os.path.join(store.WORKDIR, 'plan-latest.md')

# Hard cap on a headless plan-generation call. A dead/slow OmniRoute upstream
# (or a failover proxy whose candidates are all unreachable) must never leave
# the plan job spinning in 'running' forever. Overridable via the
# ARCHEUS_PLAN_TIMEOUT env var or the plan_timeout_sec setting (see
# _plan_timeout); the value here is the default. Any override is capped at
# PLAN_TIMEOUT_MAX.
_PLAN_TIMEOUT = 900

# half an hour (owner Q391); its own constant because proc.RUN_LIMIT is for pip restores
PLAN_TIMEOUT_MAX = 1800


def _env_timeout():
    try:
        t = int(os.environ.get('ARCHEUS_PLAN_TIMEOUT') or _PLAN_TIMEOUT)
    except ValueError:
        return _PLAN_TIMEOUT
    return min(t, PLAN_TIMEOUT_MAX) if t > 0 else _PLAN_TIMEOUT


def _plan_timeout():
    """Effective plan-generation timeout in seconds: the env var when set, else
    settings 'plan_timeout_sec', else the constant (900); any override is capped
    at PLAN_TIMEOUT_MAX and non-positive values fall back to the default. The env
    var goes first because the settings file always carries the default and would
    shadow it."""
    if os.environ.get('ARCHEUS_PLAN_TIMEOUT'):
        return _env_timeout()
    try:
        t = int(_c.load_settings().get('plan_timeout_sec') or _env_timeout())
    except Exception:
        return _env_timeout()
    return min(t, PLAN_TIMEOUT_MAX) if t > 0 else _env_timeout()


def check_endpoint(base, label='OmniRoute/failover endpoint'):
    """Fast pre-flight reachability check before spawning headless `claude`.

    Any HTTP status (401/404/…) means the port is alive and speaking HTTP — the
    proxy may still route /v1/messages fine even when /v1/models is rejected, so
    HTTPError is treated as *healthy*. Only connection-level failures abort.
    Raises RuntimeError naming the endpoint; never blocks longer than 5s."""
    base = (base or '').rstrip('/')
    if not base:
        return
    if not base.startswith(('http://', 'https://')):
        raise RuntimeError('%s %s is not an http(s) endpoint' % (label, base))
    import urllib.request
    import urllib.error
    from . import netsafe
    netsafe.install()
    try:
        with urllib.request.urlopen(base + '/v1/models', timeout=5):
            pass
    except urllib.error.HTTPError as e:
        if e.fp is not None:        # any HTTP status = alive; a fake HTTPError may carry no body
            e.fp.close()
    except Exception as e:
        raise RuntimeError('%s %s is not reachable: %s' % (label, base, e))


def plan_store_path():
    """Return path for plan persistence (JSON), stored near the settings file."""
    return os.path.join(_c._USERPROFILE, '.claude', 'last_plan.json')


def save_plan(plan_text, path):
    """Write plan text and metadata to path as JSON. False when the write failed."""
    return _c.write_atomic(path, json.dumps({'plan_text': plan_text, 'generated_at': None}, indent=2))


def load_plan(path):
    """Read plan text from JSON path, returns plan_text string or ''."""
    try:
        with open(path, 'r', encoding='utf-8-sig') as f:
            text = json.load(f).get('plan_text')
    except (OSError, ValueError, AttributeError):
        return ''
    return text if isinstance(text, str) else ''


# The plan is written once by a strong/expensive model but EXECUTED by a
# cheaper one (that's the whole point of Plan->Execute) -- so the plan itself
# has to compensate for the executor's weaker reasoning: no step it has to
# fill in the blanks on. Shared by _plan() and the council synthesis step so
# a council-optimized plan can't drop this and regress to vague steps.
WEAK_MODEL_PLAN_INSTRUCTIONS = (
    "The plan will be carried out by a LESS capable model than you -- it cannot "
    "fill in gaps or use judgment on ambiguity. Write every step so it can:\n"
    "- Numbered, one atomic action per step (one file/function edit or one "
    "command per step, not a bundle of edits).\n"
    "- Exact file paths and function/symbol names per step, never \"the "
    "relevant file\" or \"the appropriate function\".\n"
    "- Say exactly what to change (old -> new), never \"update as needed\", "
    "\"figure out\", or \"handle appropriately\".\n"
    "- State preconditions and edge cases inline in the step they affect, "
    "not as a separate general note.\n"
    "- End each step with a concrete verify command/check and the expected "
    "result.\n"
    "- Each step self-contained -- readable and actionable without needing "
    "context from other steps."
)


# ── edit plan (pure) ───────────────────────────────────────────

def _plan_lines(plan):
    # splitlines would also break on U+2028 and friends inside a note line
    return plan.replace('\r\n', '\n').split('\n')


def _step_lines(plan):
    """Find all step lines (matching ``^\\d+\\. ``). Returns (indices, lines)
    where indices are positions in _plan_lines and lines hold the matched text."""
    indices, lines = [], []
    for i, ln in enumerate(_plan_lines(plan)):
        if re.match(r'^\d+\.\s', ln):
            indices.append(i)
            lines.append(ln)
    return indices, lines


def _step_end(lines, starts, n):
    """Where the lines of step *n* end: before the next step, a heading or a rule, and for
    the last step also before a new paragraph. Blank lines at the end are not its own."""
    last = n == len(starts) - 1
    end, fenced = starts[n] + 1, False
    for i in range(end, len(lines) if last else starts[n + 1]):
        ln = lines[i]
        if ln.lstrip().startswith('```'):
            fenced = not fenced
        elif not fenced and (re.match(r'#|---', ln) or (
                last and not lines[i - 1].strip() and re.match(r'[^\s*+-]', ln))):
            break
        if ln.strip():
            end = i + 1
    return end


def edit_plan(plan, action, index=None, text=''):
    """Return modified plan string. Pure function — no side effects.

    Actions:
      'edit'   — replace step at *index* with *text*
      'delete' — drop step at *index* with its own lines
      'insert' — add *text* as new step at *index* (before existing step)
      'move'   — move step at *index*, with its own lines, to *text* position (``int(text)``)

    Returns the renumbered plan, or raises ValueError on invalid index/empty
    text."""
    lines = _plan_lines(plan)
    si, steps = _step_lines(plan)
    n = len(steps)
    if not si:
        raise ValueError('No numbered steps found in plan')
    # `index is None` used to skip validation entirely and then raise TypeError
    # from the indexing below — every action needs an int.
    if index is None or index < 0 or index > n or (action != 'insert' and index >= n):
        raise ValueError(f'Step index {index} out of range (0-{n - 1})')

    if action == 'edit':
        if not text.strip():
            raise ValueError('Step text cannot be empty')
        lines[si[index]] = re.sub(r'^\d+\.\s', '', lines[si[index]])
        lines[si[index]] = f'{index + 1}. {text}'

    elif action == 'delete':
        del lines[si[index]:_step_end(lines, si, index)]

    elif action == 'insert':
        if not text.strip():
            raise ValueError('Step text cannot be empty')
        lines.insert(si[index] if index < n else _step_end(lines, si, n - 1), f'{index + 1}. {text}')

    elif action == 'move':
        dst = int(text)
        if dst < 0 or dst >= n:
            raise ValueError(f'Target position {dst} out of range (0-{n - 1})')
        if dst == index:
            return plan
        start, end = si[index], _step_end(lines, si, index)
        to = si[dst] if dst < index else _step_end(lines, si, dst) - (end - start)
        step = lines[start:end]
        del lines[start:end]
        lines[to:to] = step

    else:
        raise ValueError(f'Unknown action {action!r}')

    # renumber steps
    step_i = 0
    for i, ln in enumerate(lines):
        if re.match(r'^\d+\.\s', ln):
            step_i += 1
            lines[i] = re.sub(r'^\d+', str(step_i), ln)
    return '\n'.join(lines)


def _project_settings(env, cwd):
    """The project's own settings, from the account the call runs under."""
    from .launch import project_settings_args
    from .paths import encode_component
    return project_settings_args(store.project_folder(env['CLAUDE_CONFIG_DIR'], encode_component(cwd)))


def _plan(task, plan_model, cwd, effort='', cfgdir=''):
    """Headless plan generation with the plan model. Returns plan text or ''.
    effort matters here more than almost anywhere else in archeus -- this
    is the ONE call that does the expensive reasoning, so it's worth paying
    for xhigh/max if the task is hard; a cheap effort here undermines the
    entire point of Plan→Execute.

    cfgdir: resolved config dir of the account to plan under ('' = current
    active account). Same knob build_exec_launch() takes for the execute
    half -- without it the plan call always ran under whichever account
    archeus itself is running as, regardless of what account the user
    picked to execute under.

    run_with_progress_stdin itself is silent-aware (memory._tls.silent, set
    by every GUI job thread) -- no separate branch needed here; see its
    docstring for why that check exists at all (it isn't optional)."""
    from .config import get_claude_exe
    exe = get_claude_exe()
    if not exe:
        return ''
    prompt = (
        "Produce a concise, actionable implementation PLAN for the task below. "
        "Number the steps; name the files/functions to touch; note key edge cases "
        "and how to verify. Do NOT write code or use any tools — output only the "
        "plan as markdown.\n\n" + WEAK_MODEL_PLAN_INSTRUCTIONS +
        "\n\nTASK:\n" + task
    )
    from .launch import _value
    args = [exe, '-p', '--disallowedTools', _llmcall.DISALLOWED_TOOLS]
    if plan_model:
        args += ['--model', _value('model', plan_model)]
    if effort:
        args += ['--effort', _value('effort', effort)]
    # plan_timeout_sec bounds how LONG this may run; this bounds what it may
    # spend. Same helper as memory's calls, so there is one cap for all of
    # archeus's own headless work.
    from .memory import _budget_args
    args += _budget_args()

    env = _c.account_env(cfgdir or None)
    args += _project_settings(env, cwd)

    from .ui import run_with_progress_stdin
    out, _cancelled = run_with_progress_stdin(
        args, prompt, ('ARCHEUS', 'PLAN'),
        f'Planning with {plan_model}...', timeout=_plan_timeout(), cwd=cwd, env=env)
    result = (out or '').strip()
    if result and save_plan(result, plan_store_path()) is False:
        return ''
    return result


def _headless(model, prompt, cwd, prov_env=None, cfgdir='', prof=None, timeout=None):
    """One-shot headless call to `model` -- same plain-subprocess pattern
    _plan() uses for the silent/background path, minus the progress bar
    (council voices run back-to-back, not worth a renderer each).

    prov_env: same ANTHROPIC_BASE_URL/AUTH_TOKEN override _plan()'s exec half
    already supports (config.provider_env()) -- routes council calls through
    the free-tier proxy too when it's configured, since a council is N extra
    calls per plan and that's exactly where the extra cost shows up.

    cfgdir: same account override _plan() takes -- council voices should run
    under the same account the user picked for the plan/execute, not
    whatever account archeus itself is running as.

    Caller picks the right roster for the target (COUNCIL_MODELS for direct
    API, OMNI_COUNCIL_MODELS for OmniRoute) -- model arrives here ready to use
    as-is. Previously this guessed an 'anthropic/' prefix for OmniRoute, but
    OmniRoute's catalog has no such namespace (providers are aggregator-named:
    'aug/', 'tllm/', 'ddgw/', ...); that guess always 404'd.

    Returns stdout text or '' on failure/missing exe."""
    from .config import get_claude_exe
    exe = get_claude_exe()
    if not exe:
        return ''
    from .launch import _value
    args = [exe, '-p', '--disallowedTools', _llmcall.DISALLOWED_TOOLS]
    if model:
        args += ['--model', _value('model', model)]
    # a council is N extra calls per plan — exactly where an uncapped spend adds up
    from .memory import _budget_args
    args += _budget_args()
    env = _c.account_env(cfgdir or None)
    args += _project_settings(env, cwd)
    if prov_env:
        env.update(prov_env)
        # Council voices bypass the failover proxy on purpose: they are short
        # blocking calls, optimize_plan_council() already degrades to the
        # unmodified plan when they fail, and they run BEFORE the exec launch
        # starts the proxy -- so routing them through it would just silently
        # disable the council whenever failover is configured.
        #
        # The GATEWAY is not the same kind of hop and is NOT bypassed: it is the
        # thing that speaks the Anthropic Messages API, and the OpenAI-shaped
        # host behind it cannot answer `claude` at all. Skipping it would not
        # degrade the council, it would guarantee it never works.
        # THIS session's profile, passed in — not the globally active one. The
        # council must speak to the same backend the plan will be executed on,
        # or the plan is optimised by one model and carried out by another with
        # both reported as "Provider".
        prof_ = prof or _c.active_provider()
        if (prof_ or {}).get('gateway_kind'):
            from . import gateway
            gateway.ensure_running(prof_)
        _direct = _c.provider_upstream(prof_)
        if _direct:
            env['ANTHROPIC_BASE_URL'] = _direct
    from .gui_api import _run_cancellable, JobCancelled
    try:
        return _run_cancellable(args, input_text=prompt, cwd=cwd, env=env,
                                timeout=_plan_timeout() if timeout is None else timeout)
    except JobCancelled:
        raise                # a user cancel ends the job as cancelled, not as a plan without council
    except Exception:
        return ''


COUNCIL_MODELS = ['claude-sonnet-5', 'claude-opus-5', 'claude-haiku-4-5']

# OmniRoute's own stable meta-router ids (confirmed present in its live
# /v1/models catalog) -- used instead of COUNCIL_MODELS when routing through
# OmniRoute, since raw provider namespaces there are aggregator-specific
# ('aug/', 'tllm/', 'ddgw/', ...), not 'anthropic/'. Each 'auto/*' variant
# server-side-picks and fails over across whatever's actually healthy, which
# is also a reasonable stand-in for "3 distinct critique voices".
OMNI_COUNCIL_MODELS = ['auto/best-reasoning', 'auto/best-coding', 'auto/best-fast']


def optimize_plan_council(task, plan, cwd, models=None, prov_env=None, cfgdir='',
                          prof=None):
    """Fan the draft plan out to a small council of OTHER models for critique,
    then synthesize one improved plan. Disabled callers simply never call
    this -- zero extra token cost. Routes through OmniRoute (prov_env) when
    configured, same free-tier proxy the exec half already uses, so a
    council doesn't have to mean N extra paid Anthropic calls. Returns the
    original plan unchanged if: the plan is too short to bother, fewer than
    2 distinct models are configured, or every council voice fails to
    answer."""
    if not plan or len(plan) < 40:
        return plan
    roster, seen = [], set()
    for m in (models or (OMNI_COUNCIL_MODELS if prov_env else COUNCIL_MODELS)):
        if m and m not in seen:
            seen.add(m)
            roster.append(m)
    if len(roster) < 2:
        return plan

    critique_prompt = (
        "Below is a draft implementation PLAN for a task. Critique it: gaps, "
        "wrong assumptions, missing edge cases, better approaches. Bullet "
        "points only, no restated plan, no code.\n\n"
        f"TASK:\n{task}\n\nDRAFT PLAN:\n{plan}"
    )
    end = time.monotonic() + _plan_timeout()
    critiques = []
    for m in roster:
        left = end - time.monotonic()
        if left <= 0:
            break
        out = _headless(m, critique_prompt, cwd, prov_env, cfgdir, prof, timeout=left)
        if out:
            critiques.append((m, out))
    if not critiques:
        return plan

    synth_prompt = (
        "Merge the draft plan below with the council critiques that follow "
        "into ONE improved, concise implementation plan. Keep numbered "
        "steps, file/function names, edge cases, and a verify step. Output "
        "only the final plan as markdown, nothing else, no tools.\n\n"
        + WEAK_MODEL_PLAN_INSTRUCTIONS +
        f"\n\nTASK:\n{task}\n\nDRAFT PLAN:\n{plan}\n\n"
        + "\n\n".join(f"CRITIQUE ({m}):\n{c}" for m, c in critiques)
    )
    left = end - time.monotonic()
    merged = (_headless(roster[0], synth_prompt, cwd, prov_env, cfgdir, prof, timeout=left)
              if left > 0 else '')
    return merged or plan


def write_plan_file(project_path, task, plan):
    """Write the approved plan to <project>/.archeus/plan-latest.md. Returns
    the absolute path, or '' on failure. Shared by the TUI and GUI flows so
    there's exactly one plan-file format."""
    plan_path = os.path.join(project_path, PLAN_FILE)
    try:
        if not _c.write_atomic(plan_path, f"# Plan: {task}\n\n{plan}\n"):
            return ''
        return plan_path
    except Exception:
        return ''


def replan(task, feedback):
    """Re-generate plan with feedback appended to the original task prompt."""
    prompt = task + "\n\nFeedback/constraints based on prior review:\n" + feedback
    plan = _plan(prompt, _c.load_settings().get('plan_model', 'claude-opus-5'),
                 os.getcwd())
    if plan and save_plan(plan, plan_store_path()) is False:
        return ''
    return plan


def replan_from_plan(plan_text, feedback, plan_model, cwd, effort='', cfgdir=''):
    """Regenerate plan keeping original content + feedback."""
    revised = _plan(f"Original plan:\n{plan_text}\n\nFeedback:\n{feedback}",
                    plan_model, cwd, effort, cfgdir)
    if revised and save_plan(revised, plan_store_path()) is False:
        return ''
    return revised


def context_bytes(project_path, plan):
    """Rough size of the always-on context the exec session will carry.
    Measurement only — whether that is too much is omniroute.context_warning's
    call, because only it knows the target model's window."""
    n = 0
    try:
        md = os.path.join(project_path, 'CLAUDE.md')
        if os.path.isfile(md):
            n += os.path.getsize(md)
        rules = os.path.join(project_path, '.claude', 'rules')
        if os.path.isdir(rules):
            for f in os.listdir(rules):
                fp = os.path.join(rules, f)
                if f.endswith('.md') and os.path.isfile(fp):
                    n += os.path.getsize(fp)
    except OSError:
        pass
    return n + len(plan or '') * 3


def build_exec_launch(project_path, proj_folder, task, exec_model, prov_env=None, cfgdir=''):
    """Assemble (args, env) for the Plan→Execute *execute* session — the ONE
    place both the TUI (run(), below) and the GUI (gui_api's `plan_launch`
    job kind) build this, so they can't drift apart.

    Sets CLAUDE_CONFIG_DIR, merges the project's own system-prompt.txt with a
    short plan-file pointer (avoids the Windows argv length cap — the model
    reads the full plan from disk with its own tools), and adds --add-dir /
    extra PATH entries. This — plus `cwd=project_path` at launch — is also
    what makes the execute session auto-discover whatever agents/skills are
    selected for this project: Claude Code reads .claude/agents/ and
    .claude/skills/ from cwd, and both are already synced there at selection
    time (agents.py/skills.py); nothing else needs to be threaded through.

    cfgdir: resolved config dir of the account to launch under ('' = current
    active account, same as every other launch path in the app).

    Returns (None, None) if claude.exe can't be found.
    """
    # waiver: config_dir is the baseline the chosen account is compared against —
    # 'is this the active one?' is exactly what it should answer.
    from .config import get_claude_exe
    from .sessions import prepend_path, read_extra_paths
    from .launch import project_add_dirs, project_settings_args
    from .system_prompt import merged_system_prompt

    exe = get_claude_exe()
    if not exe:
        return None, None

    env = _c.account_env(cfgdir)
    env['CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC'] = '1'
    extra = read_extra_paths(proj_folder)
    if prov_env:
        env.update(prov_env)
    if extra:
        env['PATH'] = prepend_path(extra, env.get('PATH', ''))

    pointer = (f"An approved implementation plan for this task is saved at "
               f"{PLAN_FILE.replace(os.sep, '/')}. Read it first, then execute it "
               f"step by step. Task: {task[:200]}")
    sp_file = os.path.join(proj_folder, 'system-prompt.txt') if proj_folder else ''
    merged_path = store.workfile(project_path, 'plan-system-prompt.txt')
    merged_system_prompt(sp_file, pointer, merged_path)

    args = [exe, '--append-system-prompt-file', merged_path]
    if exec_model:
        from .launch import _value
        args += ['--model', _value('model', exec_model)]
    args += project_settings_args(proj_folder)
    add_dirs = project_add_dirs(proj_folder)
    if add_dirs:
        args += ['--add-dir', *add_dirs]
    return args, env


def plan_review_loop(plan, title=''):
    """Show the plan, let the user approve/reject/edit. Returns the (possibly
    modified) plan on approve, or None on reject.

    Edit opens a step picker: choose a step, then pick edit/delete/insert/move.
    This is the TUI path; the GUI bridges the same edit_plan function via
    gui_api.py (parity)."""
    from .ui import text_input, pager, flash, _cls, menu, confirm
    from . import diffview

    while True:
        if not diffview.confirm('', plan, title):
            # ESC: offer edit or discard
            choice = menu([('Edit plan', 'edit'), ('Discard plan', 'discard')],
                          'PLAN REJECTED')
            if choice == 'edit':
                plan = _edit_plan_ui(plan)
                if plan is None:
                    return None
                continue
            return None
        return plan


def _edit_plan_ui(plan):
    """Interactive step editor. Returns modified plan or None if cancelled."""
    from .ui import text_input, _cls, menu, confirm, flash
    while True:
        idx, steps = _step_lines(plan)
        if not steps:
            flash("No numbered steps to edit", ok=False, secs=1.5)
            return plan
        items = [(f"{i + 1}. {ln.split('. ', 1)[-1] if '. ' in ln else ln}", i)
                 for i, ln in enumerate(steps)]
        items += [('─' * 30, None), ('Done editing', '__done__')]
        sel = menu(items, "EDIT PLAN — pick step")
        if sel is None or sel == '__done__':
            return plan
        step_idx = sel
        action = menu([('Edit step text', 'edit'),
                       ('Delete step', 'delete'),
                       ('Insert step before', 'insert'),
                       ('Move step', 'move'),
                       ('Cancel', 'cancel')],
                      f"STEP {step_idx + 1}")
        if action == 'cancel':
            continue
        if action in ('edit', 'insert'):
            prompt = 'New step text:' if action == 'edit' else 'Text for new step:'
            text = text_input(prompt)
            if not text:
                continue
        elif action == 'move':
            text = text_input(f'Move to position (1-{len(steps)}):')
            if not text:
                continue
            try:
                dst = int(text) - 1
            except ValueError:
                flash("Enter a number", ok=False, secs=1)
                continue
            text = str(dst)
        else:
            if not confirm(f"Delete step {step_idx + 1}?", danger=True):
                continue
            text = ''
        try:
            plan = edit_plan(plan, action, step_idx, text)
        except ValueError as e:
            flash(str(e), ok=False, secs=1.8)


def run(project_path, proj_folder, project_name, plan=None, per_step=False, should_cancel=None):
    """Interactive Plan→Execute flow. Returns True if an execution session was
    launched, False if cancelled.

    plan: pre-generated plan text (skip headless generation).
    per_step: confirm each step before executing.
    should_cancel: zero-arg callable checked before exec launch."""
    from .ui import text_input, pager, flash, _cls, menu, confirm
    # waiver: the account picker below lists all_config_dirs and marks which row
    # is the ACTIVE one — that comparison is what config_dir is for here.
    from .config import load_settings, EFFORTS, EFFORT_LABELS, all_config_dirs, config_dir
    from . import diffview

    if should_cancel and should_cancel():
        return False

    s = load_settings()
    plan_model = s.get('plan_model', 'claude-opus-5')
    prof = _c.active_provider(s)
    # model='_' forces the env for a profile that names no model (as gui_api does):
    # the exec model falls back to the router's auto model, not to Anthropic direct
    prov_env = _c.provider_env(prof, model='_')
    if prov_env:
        from . import omniroute
        exec_model = prof.get('model') or omniroute.AUTO_MODEL
        exec_via = prof.get('name') or prof.get('base_url') or 'provider'
    else:
        exec_model = s.get('exec_model', 'claude-sonnet-5')
        exec_via = 'Anthropic'

    # effort matters most right here -- this is the one expensive reasoning
    # call in the whole flow, worth dialing up for a hard task
    effort = menu([(lbl, val) for val, lbl in zip(EFFORTS, EFFORT_LABELS)],
                  f"PLAN EFFORT  /  {plan_model}") or ''

    council_enabled = confirm("Optimize plan with a model council before executing? "
                              "(runs the draft past extra models, costs more tokens)")

    accounts = all_config_dirs()
    cfgdir = ''
    if len(accounts) > 1:
        items = [(f"{name}{'  (active)' if d == config_dir else ''}", d) for name, d in accounts]
        picked = menu(items, "ACCOUNT TO EXECUTE UNDER")
        if picked is None:
            return False
        cfgdir = picked if picked != config_dir else ''
    # the folder of the account the plan runs under: the menu may be showing another one
    account = cfgdir or config_dir
    if os.path.normcase(os.path.dirname(proj_folder or '')) != os.path.normcase(store.projects_root(account)):
        from .paths import encode_component
        proj_folder = store.project_folder(account, encode_component(project_path))

    task = text_input(f"Task to plan ({plan_model} · {effort or 'default'} effort) "
                       f"then execute ({exec_model} via {exec_via}):")
    if not task:
        return False

    if plan:
        pass  # use the pre-supplied plan
    else:
        plan = _plan(task, plan_model, project_path, effort, cfgdir)
        if not plan:
            flash("Planning failed or cancelled", ok=False, secs=1.8)
            return False

        if council_enabled:
            _cls()
            via_note = ' via OmniRoute (free tier)' if prov_env else ''
            roster = OMNI_COUNCIL_MODELS if prov_env else COUNCIL_MODELS
            print(f"\n  Optimizing plan with model council ({', '.join(roster)}){via_note}...\n")
            plan = optimize_plan_council(task, plan, project_path, prov_env=prov_env,
                                         cfgdir=cfgdir, prof=prof)

    # per-step approval: show each step and let user approve/skip
    if per_step and plan:
        accepted = []
        for step_no, line in enumerate(_plan_lines(plan), 1):
            if not line.strip() or not line.strip()[0].isdigit():
                continue
            if should_cancel and should_cancel():
                flash("Cancelled", ok=False, secs=1)
                return False
            ok = confirm(f"Step {step_no}: {line.strip()}")
            if ok:
                accepted.append(line)
        if not accepted:
            flash("No steps approved", ok=False, secs=1.5)
            return False
        plan = '\n'.join(accepted)
    elif should_cancel and should_cancel():
        return False

    # review / approve / edit loop (skip if plan was pre-supplied and per-step was done)
    if not per_step:
        plan = plan_review_loop(plan, f"PLAN ({plan_model}) — approve to execute")
        if plan is None:
            return False

    plan_path = write_plan_file(project_path, task, plan)
    if not plan_path:
        flash("Could not save plan", ok=False, secs=2)
        return False

    if should_cancel and should_cancel():
        return False

    if prov_env:
        from . import omniroute
        # Every check the hand-rolled block above used to do — daemon up,
        # failover proxy up, model still in the catalogue, context-window
        # advisory — now lives in prepare_launch, which is the seam an
        # interactive launch goes through too.
        try:
            _pv_env, warn = omniroute.prepare_launch(
                exec_model, prof, ctx_bytes=context_bytes(project_path, plan))
        except (RuntimeError, ValueError) as e:
            flash(f"Cannot prepare the launch: {e}", ok=False, secs=3)
            return False
        prov_env.update(_pv_env)
        if warn:
            flash(warn, ok=False, secs=3)

    try:
        args, env = build_exec_launch(project_path, proj_folder, task, exec_model, prov_env, cfgdir)
    except (OSError, RuntimeError) as e:
        flash(f"Cannot prepare the launch: {e}", ok=False, secs=3)
        return False
    if not args:
        flash("claude.exe not found", ok=False, secs=1.8)
        return False
    from .proc import _CMD_REFUSED, _cmd_unsafe
    if _cmd_unsafe(args):
        flash(_CMD_REFUSED, ok=False, secs=3)
        return False

    # Leave the alt screen before anything else owns the console (same as
    # main.py's _direct_launch) -- without this the exec session runs nested
    # inside the TUI's alternate screen buffer and comes back broken/blank.
    from . import render
    render.screen_restore()

    _cls()
    print(f"  Plan saved: {plan_path}")
    print(f"  Executing with {exec_model} via {exec_via} (planned by {plan_model})")
    print(f"  {'-' * 42}\n")
    launched = True
    try:
        subprocess.call(args, cwd=project_path, env=env)
    except Exception as e:
        print(f"\n  Execution launch failed: {e}")
        import time
        time.sleep(2)
        launched = False
    finally:
        # Back to the TUI loop -- re-enter the alt screen even when Ctrl+C ends the exec.
        render.screen_init()
    return launched
