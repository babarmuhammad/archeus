// Starting a session: what Core reports as possible, and the launch body. An
// empty choice is sent as not chosen, so Core takes its own default.
import type { Account, CreateSessionRequest, Harness, Project } from '../api/generated.ts';

export interface Choice {
  harness: string;
  account: string;
  model: string;
  effort: string;
  folder: string;
}

/** The project's session defaults as Core says they apply now. */
export type Defaults = Partial<Record<'harness_id' | 'account_id' | 'model' | 'effort', string>>;

/** The form's choice: what the person picked, else the project's default. The
 * default account, model and effort belong to the default tool only. */
export function chosen(touched: Partial<Choice>, now: Defaults, firstTool: string): Choice {
  const harness = touched.harness ?? now.harness_id ?? firstTool;
  const own = harness === now.harness_id ? now : {};
  return { harness, account: touched.account ?? own.account_id ?? '', model: touched.model ?? own.model ?? '', effort: touched.effort ?? own.effort ?? '', folder: touched.folder ?? '' };
}

export const startable = (l: Harness[]) => l.filter((h) => h.installed && h.capabilities.includes('interactive'));

export const accountsFor = (l: Account[], harness: string) => l.filter((a) => a.harness_id === harness && a.health !== 'DISABLED');

export function effortsFor(h: Harness | undefined, model: string): string[] {
  const all = (h?.efforts ?? []) as string[];
  const own = h?.models.find((m) => m.id === model)?.efforts as string[] | undefined;
  return own ? all.filter((e) => own.includes(e)) : all;
}

export function whyNot(project: Place | undefined, tool: Harness | undefined): string | null {
  if (!project) return 'Choose a project.';
  if (!project.root_paths.length) return 'This project has no folder, so a session has nowhere to start.';
  return tool ? null : 'No coding tool that Archeus can start is installed.';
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
    idempotency_key: key,
  };
}

export function launchProblem(error: unknown): string | null {
  if (!error) return null;
  return `Launch failed: ${error === 'launch_expired' ? 'Core restarted before the window was opened.' : String(error)}`;
}
