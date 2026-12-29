// Starting a session: what Core reports as possible, and the launch body. An
// empty choice is sent as not chosen, so Core takes its own default.
import type { Account, CreateSessionRequest, Harness, Project } from '../api/generated.ts';
import { CoreError } from '../api/transport.ts';

export interface Choice {
  harness: string;
  account: string;
  model: string;
  effort: string;
  /** how it asks for permission; '' is the account's own */
  mode: string;
  folder: string;
}

/** The project's session defaults as Core says they apply now. */
export type Defaults = Partial<Record<'harness_id' | 'account_id' | 'model' | 'effort' | 'permission_mode', string>>;

/** The form's choice: what the person picked, else the project's default. The
 * default account, model and effort belong to the default tool only. */
export function chosen(touched: Partial<Choice>, now: Defaults, firstTool: string): Choice {
  const harness = touched.harness ?? now.harness_id ?? firstTool;
  const own = harness === now.harness_id ? now : {};
  return { harness, account: touched.account ?? own.account_id ?? '', model: touched.model ?? own.model ?? '', effort: touched.effort ?? own.effort ?? '', mode: touched.mode ?? own.permission_mode ?? '', folder: touched.folder ?? '' };
}

export const startable = (l: Harness[]) => l.filter((h) => h.installed && h.capabilities.includes('interactive'));

export const accountsFor = (l: Account[], harness: string) => l.filter((a) => a.harness_id === harness && a.health !== 'DISABLED');

export function effortsFor(h: Harness | undefined, model: string): string[] {
  const all = (h?.efforts ?? []) as string[];
  const own = h?.models.find((m) => m.id === model)?.efforts as string[] | undefined;
  return own ? all.filter((e) => own.includes(e)) : all;
}

type Mode = NonNullable<Harness['permission_modes']>[number];

/** The modes to pick from, as Core lists them for the tool; the account's own
 * (`account`) is the empty choice. */
export const pickableModes = (h: Harness | undefined): Mode[] => (h?.permission_modes ?? []).filter((m) => m.id !== 'account');

/** Core's name for a session's mode; null for a tool that has none. */
export function modeName(h: Harness | undefined, id: string | null | undefined): string | null {
  const all = h?.permission_modes ?? [];
  if (!all.length) return null;
  return all.find((m) => m.id === (id || 'account'))?.name ?? String(id);
}

/** Why Core will refuse this pair, said before the press. */
export function modeProblem(h: Harness | undefined, mode: string, model: string): string | null {
  const m = pickableModes(h).find((x) => x.id === mode);
  return m && m.not_for.includes(model) ? `${m.name} mode does not work with ${model}: choose another mode or another model.` : null;
}

export function whyNot(project: Place | undefined, tool: Harness | undefined): string | null {
  if (!project) return 'Choose a project.';
  if (!project.root_paths.length) return 'This project has no folder, so a session has nowhere to start.';
  return tool ? null : 'No coding tool that Archeus can start is installed.';
}

/** A press before the defaults are read, or when they cannot be, would start without them. */
export function defaultsProblem(project: Place | undefined, read: { data?: unknown; error?: unknown }): string | null {
  if (!project || read.data) return null;
  return read.error ? 'The project’s defaults could not be read. Reload the page to try again.' : 'Reading the project’s defaults…';
}

type Place = Pick<Project, 'id' | 'root_paths'>;

export function launchBody(project: Place, pick: Choice, key: string): CreateSessionRequest {
  return {
    harness_id: pick.harness,
    cwd: pick.folder || project.root_paths[0]!,
    launch: true,
    project_id: project.id,
    account_id: pick.account || null,
    model: pick.model || null,
    effort: pick.effort || null,
    permission_mode: pick.mode || null,
    idempotency_key: key,
  };
}

export function launchProblem(error: unknown): string | null {
  if (!error) return null;
  return `Launch failed: ${error === 'launch_expired' ? 'Core restarted before the window was opened.' : String(error)}`;
}

/** The modes Core's refusal offers instead (owner Q502); none for any other failure. */
export const offeredModes = (e: unknown): string[] =>
  e instanceof CoreError && Array.isArray(e.detail.pick) ? (e.detail.pick as string[]) : [];
