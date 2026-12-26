"""The real adapters' `call()` — Archeus's own tool-less calls (ADR-0022).

Two harnesses declare `headless` today, as on main (94b90f9): Claude Code and
pi. Each keeps the call read-only and ephemeral in its own flags and asks for
structured output its own way; both run on the shared P0.5 runner
(`llmcall.run_headless`). Codex declares no `headless`: `codex exec` logs
progress on stderr, which the runner merges into the answer.

Nothing here decides whether a call may happen. The provider-terms gate
(ADR-0021) and the election are Core's (archeus/core/calls.py), and a real
adapter never enters the P1 AdapterRegistry, whose gate refuses real
tool-using execution (`start()`) until P9. These adapters have no `start()`.
"""

import json
import math
import re

from claude_sessions import config, llmcall

from ..core.redact import redact
from . import base


def _env(home, harness):
    # T-053 P6: nothing of Core's own process reaches an own call - no ARCHEUS_*
    # (HOME locates run/, the hook names carry credentials) and nothing of a pytest
    # running Core; the prefixes run_check drops (archeus/node/local.py)
    return {k: v for k, v in config.account_env(home, harness).items()
            if not k.startswith(base.CORE_ENV_PREFIXES)}

_MODEL_REFUSED = re.compile(r'model', re.I)
_MODEL_WHY = re.compile(r'not found|does not exist|invalid|ambiguous|unknown|not available', re.I)


def is_count(v):
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def is_cost(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v) and v >= 0
    except OverflowError:   # an int past float range is no cost
        return False


def _usage(envelope):
    """The figures the envelope reports; an absent one is absent, never 0
    (ADR-0048 D-25.3)."""
    u = envelope.get('usage') if isinstance(envelope, dict) else None
    if not isinstance(u, dict):
        return {}
    names = {'input_tokens': 'tokens_in', 'output_tokens': 'tokens_out',
             'cache_read_input_tokens': 'cache_read',
             'cache_creation_input_tokens': 'cache_write'}
    return {ours: u[theirs] for theirs, ours in names.items() if is_count(u.get(theirs))}


def _took_part(envelope):
    """Every model the call used, small helper calls included: nothing in the envelope says
    which of them wrote the answer. Empty when it names none."""
    used = envelope.get('modelUsage') if isinstance(envelope, dict) else None
    return tuple(m for m in used if m) if isinstance(used, dict) else ()


def _failed(r):
    """A CallResult for a run that did not succeed."""
    if r.timed_out:
        return base.CallResult(error='timeout', detail=redact(r.error or ''))
    if r.returncode is None:
        return base.CallResult(error='unavailable', detail=redact(r.error or ''))
    why = r.reason or r.error or ('' if r.returncode else 'the call produced no output')
    if _MODEL_REFUSED.search(why or '') and _MODEL_WHY.search(why or ''):
        return base.CallResult(error='model_unavailable', detail=redact(why))
    return base.CallResult(error='failed', detail=redact(why))


class ClaudeCodeCaller:
    """`claude -p` with the write tools disallowed, `--max-turns`, the budget
    cap and, for a schema, `--output-format json --json-schema` (native). The
    prompt leaves with HEADLESS_MARK, so the transcript Claude Code writes is
    never listed back to the user as a session they had."""
    id = 'claude_code'

    def discover(self):
        exe = config.get_claude_exe()
        return base.HarnessInfo(self.id, bool(exe), None, exe)

    def capabilities(self, account=None):
        # a cost figure is reported, but what it means differs by auth kind, so
        # no cost is declared and a cost budget is refused (ADR-0048 §3)
        return base.Capabilities(
            frozenset({'headless', 'structured_output', 'interactive', 'resume', 'code_edit',
                       'shell', 'no_tools'}), 'hook', claude_models(), structured_output='native',
            usage_measures=frozenset({'tokens'}))

    def model_catalogue(self):
        """The models that exist, from the cached catalogue else the bundled table
        (both on disk: nothing is fetched)."""
        from claude_sessions import models
        held = models.catalogue()
        rows = [r for r in held.get('models') or () if isinstance(r.get('id'), str) and r['id']]
        if rows:
            at = _stamp_iso(held.get('fetched'))
            return [_row(r['id'], r.get('display') or r['id'], r.get('family'), 'anthropic',
                         r.get('context'), r.get('efforts'), 'cache', at) for r in rows]
        return [_row(i, label, models.family(i), 'anthropic', None, (), 'bundled', None)
                for i, label in zip(config.MODELS, config.MODEL_LABELS) if i]

    def known_models(self, home_ref=None):
        """(model ids this account is offered, why the answer is missing)."""
        return [m.id for m in claude_models()], None

    def authenticate(self, account):
        """Cheap, no inference: the home holds a Claude login."""
        from claude_sessions import usage
        ok = bool(usage._creds(account.home_ref))
        return base.AuthStatus(ok, '' if ok else 'no Claude login for %s' % account.account_id)

    def default_account(self):
        """The active Claude config dir, fixed: no election here, because choosing
        among accounts is the router's, over registered ones (ADR-0048 D-25.1)."""
        return base.default_ref(self.id, config.resolve_config_dir(None))

    def why_not(self, account):
        """`quota.reason()`: non-empty when that account cannot be spent."""
        from claude_sessions import quota
        return quota.reason(account.home_ref)

    def call(self, spec):
        exe = self.discover().executable
        if not exe:
            return base.CallResult(error='unavailable', detail='Claude Code is not installed')
        extra = () if spec.schema is None else (
            '--output-format', 'json', '--json-schema', json.dumps(spec.schema, sort_keys=True))
        env = _env(spec.account.home_ref, self.id)
        if spec.no_tools:
            # empty, never left out: no `--tools` at all means every tool
            # (claude_code/tools.py relies on the same form). `--tools` covers
            # built-ins only, so MCP servers, skills, project/local settings
            # (their hooks) and every ancestor's CLAUDE.md go too (T-086).
            # --safe-mode also drops the user's plugins, hooks, agents and auto
            # memory while auth still works; --bare would too, but never reads OAuth
            extra = ('--tools', '', '--strict-mcp-config', '--disable-slash-commands',
                     '--setting-sources', 'user', '--safe-mode') + extra
            env.update(CLAUDE_CODE_DISABLE_CLAUDE_MDS='1', CLAUDE_CODE_DISABLE_AUTO_MEMORY='1')
        args, stdin = llmcall.build_headless_args(exe, spec.prompt, spec.model or '',
                                                  llmcall.budget_args(), extra)
        r = llmcall.run_headless(args, stdin, cwd=spec.workdir, env=env,
                                 timeout=spec.limits.get('timeout_s', 600))
        if r.returncode != 0 or not r.stdout.strip():
            return _failed(r)
        try:
            envelope = json.loads(r.stdout)
        except (ValueError, RecursionError):
            # stderr is merged into stdout (llmcall.run_headless): a warning line ahead of the
            # envelope must not cost its usage and cost
            envelope = llmcall.parse_json(r.stdout) if spec.schema is not None else None
        if isinstance(envelope, dict) and envelope.get('is_error') is True:
            return base.CallResult(error='failed', detail=redact(str(envelope.get('result') or
                                                                     'the call reported an error')[:500]))
        raw = json.dumps(envelope) if isinstance(envelope, dict) else r.stdout
        parsed = llmcall.unwrap_structured(raw)[0] if spec.schema is not None else None
        usage = _usage(envelope)
        cost = envelope.get('total_cost_usd') if isinstance(envelope, dict) else None
        if is_cost(cost):
            usage['cost_usd'] = float(cost)
        return base.CallResult(text=r.stdout, parsed=parsed, usage=usage, models=_took_part(envelope))


class PiCaller:
    """`pi -p --no-session --tools read,grep,find,ls [--model provider/id]`
    (`--no-tools --no-extensions` for a call with no tools),
    the schema in the prompt (pi has no schema flag), on pi's own home. A model
    is pi's vocabulary or nothing: Core never hands it Claude Code's."""
    id = 'pi'

    def discover(self):
        from claude_sessions import harnesses
        exe = None if 'pi' in harnesses.disabled() else harnesses.exe('pi')
        return base.HarnessInfo(self.id, bool(exe), None, exe)

    def capabilities(self, account=None):
        models, note = pi_offers(account)
        return base.Capabilities(frozenset({'headless', 'structured_output', 'interactive',
                                            'no_tools'}),
                                 'none', models, structured_output='prompted',
                                 models_note=note)

    def model_catalogue(self):
        """pi's shipped provider files, read from its package: nothing runs."""
        import os

        from claude_sessions import pi
        rows = pi.catalogue()
        if not rows:
            return []
        data = pi._data_dir()
        at = _stamp_iso(max((os.path.getmtime(os.path.join(data, f)) for f in os.listdir(data)
                             if f.endswith('.json')), default=None)) if data else None
        return [_row(r['id'], r['label'], None, r['provider'], r.get('context'),
                     r.get('thinking'), 'pi_package', at) for r in rows]

    def known_models(self, home_ref=None):
        """Only what `pi --list-models` already answered for this home (ADR-0036
        §2): a read never runs it."""
        held = _pi_held(home_ref)
        if held is None:
            return [], ('pi has not yet asked which models this account can run. Archeus asks '
                        'it when it next chooses where to run work.')
        if not held['ok']:
            return [], held['why']
        ids = [m['id'] for m in held['models']]
        return ids, None if ids else 'pi lists no model this account can run.'

    def authenticate(self, account):
        import os
        ok = bool(account.home_ref) and os.path.isdir(account.home_ref)
        return base.AuthStatus(ok, '' if ok else 'no pi home for %s' % account.account_id)

    def default_account(self):
        from claude_sessions import harnesses
        return base.default_ref(self.id, harnesses.home_dir('pi'))

    def why_not(self, account):
        return ''

    def call(self, spec):
        exe = self.discover().executable
        if not exe:
            return base.CallResult(error='unavailable', detail='pi is not installed')
        prompt = spec.prompt if spec.schema is None else base.prompted(spec.prompt, spec.schema)
        args, stdin = llmcall.build_headless_args(exe, prompt, spec.model or '', harness='pi',
                                                  no_tools=spec.no_tools)
        r = llmcall.run_headless(args, stdin, cwd=spec.workdir,
                                 env=_env(spec.account.home_ref, self.id),
                                 timeout=spec.limits.get('timeout_s', 600))
        if r.returncode != 0 or not r.stdout.strip():
            return _failed(r)
        return base.CallResult(text=r.stdout,
                               parsed=llmcall.parse_json(r.stdout) if spec.schema is not None else None)


#: Claude model families by tier (resource-router §5 tier fit: plan authoring
#: and review large, well-specified implementation mid, mechanical small)
CLAUDE_TIERS = {'haiku': 'small', 'sonnet': 'mid', 'opus': 'large', 'fable': 'large'}


def claude_models():
    """Claude Code's offers, in its own vocabulary: the family aliases it
    accepts as `--model`, and the newest id of each family from the cached
    catalogue (a disk read, `models.roster`), each with the window and the
    efforts the catalogue says it has (an alias is its family's newest)."""
    from claude_sessions import models
    try:
        roster = models.roster()
    except Exception:           # a malformed cache offers the aliases only, never crashes routing
        return tuple(base.ModelInfo(f, t) for f, t in CLAUDE_TIERS.items())
    facts = {r.get('family'): {
        'context_window': (r.get('context') or None) if is_count(r.get('context')) else None,
        'efforts': tuple(r.get('efforts') or ())} for r in roster}
    out = [base.ModelInfo(f, t, **facts.get(f, {})) for f, t in CLAUDE_TIERS.items()]
    for r in roster:
        t = CLAUDE_TIERS.get(r.get('family'))
        if t is not None and r.get('id'):
            out.append(base.ModelInfo(models.alias(r['id']), t, **facts[r['family']]))
    return tuple(out)


def pi_models(home=None):
    """pi's offers for ONE pi home, in its own vocabulary (`provider/id`): the
    models pi itself lists as runnable there (`pi.configured`), never the
    catalogue it ships (C-22; domain-model §8.3: an offer is an account's).
    pi states no tier, so every one is unknown — the smallest (ADR-0022)."""
    return pi_offers(base.AccountRef('pi', home) if home else None)[0]


def pi_offers(account=None):
    """(offers, note) for *account*'s pi home, or the default home without one.
    A failed discovery is ((), why): nothing is offered and nothing is guessed."""
    from claude_sessions import pi
    try:
        got = pi.configured(account.home_ref if account is not None else None)
    except Exception as e:     # an unreadable pi state offers nothing, never crashes routing
        return (), 'pi model discovery failed: %s: %s' % (type(e).__name__, e)
    if not got['ok']:
        return (), got['why']
    offers = tuple(base.ModelInfo(m['id'], None, m['context']) for m in got['models'])
    return offers, None if offers else 'pi lists no model this home can run'


class CodexCatalogue:
    """Codex has a catalogue and no adapter: listed, never run by Archeus."""
    id = 'codex'
    runs = False

    def discover(self):
        from claude_sessions import harnesses
        exe = None if 'codex' in harnesses.disabled() else harnesses.exe('codex')
        return base.HarnessInfo(self.id, bool(exe), None, exe)

    def model_catalogue(self):
        from claude_sessions import codex
        return [_row(r['id'], r['label'], None, r['provider'], r.get('context'),
                     r.get('thinking'), 'pi_package', None) for r in codex.catalogue()]

    def known_models(self, home_ref=None):
        return [r['id'] for r in self.model_catalogue()], None


def tool_name(harness_id):
    from claude_sessions import harnesses
    # the legacy table calls Claude Code `claude`; Core's id is the adapter's
    legacy = harnesses.DEFAULT if harness_id == ClaudeCodeCaller.id else harness_id
    return (harnesses.HARNESSES.get(legacy) or {}).get('label') or harness_id


def _row(mid, name, family, provider, context, efforts, source, observed_at):
    return {'id': str(mid), 'name': str(name), 'family': str(family) if family else None,
            'provider': str(provider) if provider else None,
            'context_window': context if is_count(context) and context else None,
            'efforts': [str(e) for e in efforts or ()], 'source': source,
            'observed_at': observed_at}


def _stamp_iso(epoch):
    from datetime import datetime, timezone
    try:
        return datetime.fromtimestamp(float(epoch), timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _pi_held(home):
    """pi's configured answer for *home* if this process already holds a current one,
    else None. The key is `pi.configured`'s own, made of stats only."""
    import os

    from claude_sessions import harnesses, pi
    home = home or harnesses.home_dir('pi')
    exe = harnesses.exe('pi')
    if not exe or not home:
        return None
    held = pi._CONFIGURED.get(os.path.normcase(os.path.abspath(home)))
    key = (exe, pi._version(exe), pi._stamp(exe)) + tuple(
        pi._stamp(os.path.join(home, f)) for f in pi._CONFIG_FILES)
    return held[1] if held is not None and held[0] == key else None


def real_callers():
    """The adapters a Core offers for own calls when its ports name none."""
    return [ClaudeCodeCaller(), PiCaller()]
