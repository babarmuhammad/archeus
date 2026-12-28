// A project's defaults (ADR-0041 §4): what its new missions prefer and avoid,
// and what New session starts with. Nothing is started from here.
import { useState } from 'react';
import { api, paths, type AccountList, type HarnessList, type Project, type SetProjectDefaultsRequest } from '../api/generated.ts';
import { useRead } from '../data/cache.ts';
import { tupleKey } from '../data/commands.ts';
import { send } from '../data/core.ts';
import { chosen, modeName, startable, type Choice, type Defaults } from '../state/newsession.ts';
import { AccountName, ActionButton, Empty, KV, Section, useMe } from '../components/ui.tsx';
import { listed, PrefsFields, PrefsText, type Prefs, type PrefsForm } from './Mission.tsx';
import { ToolFields } from './NewSession.tsx';

type Body = Pick<SetProjectDefaultsRequest, 'resource_preferences' | 'session_defaults'>;

/** Saving and clearing are one command: clearing sends both parts empty. */
function Write({ project, clear, body, done }: { project: Project; clear?: boolean; body: Body; done: () => void }) {
  return (
    <ActionButton
      label={clear ? 'Clear' : 'Save defaults'}
      scope="admin"
      kind={clear ? 'secondary' : 'primary'}
      confirm={clear ? 'Clear this project’s defaults? Missions that already exist keep theirs.' : undefined}
      stepUp
      run={(key, pin) => api.setProjectDefaults(send(), project.id, { ...body, expected_version: project.version, idempotency_key: key, step_up: pin })}
      sig={tupleKey(...Object.values({ ...body.resource_preferences, ...body.session_defaults }).map(String))}
      reread={[paths.getProject(project.id)]}
      onDone={done}
    />
  );
}

/** The private switch (fyq1837): the same command as the defaults, with only `private`. */
export function ProjectPrivacy({ project }: { project: Project }) {
  const { can } = useMe();
  const on = !!project.private;
  return (
    <Section title="Privacy">
      <div data-private={on ? 'on' : 'off'}>
        <p>{on ? 'Private project: on.' : 'Private project: off.'}</p>
        <p className="hint">
          {on
            ? 'Archeus gives nothing from this project to work or chat about another one, and nothing another project taught reaches this one. What you typed for all projects still arrives.'
            : 'A chat about another project, or about none, may use what Archeus records here.'}
        </p>
        <p className="hint">
          A chat is about a private project in its mission threads, or when your message names it and no other. What was shared before stays shared. Your own screens and search still show everything, and what a coding tool loads by itself is not covered.
        </p>
        {can('admin') ? (
          <ActionButton
            label={on ? 'Turn private off' : 'Make private'}
            scope="admin"
            confirm={on ? 'Turn private off? What is recorded in this project may then be used outside it.' : undefined}
            stepUp
            run={(key, pin) => api.setProjectDefaults(send(), project.id, { private: !on, expected_version: project.version, idempotency_key: key, step_up: pin })}
            sig={String(on)}
            reread={[paths.getProject(project.id)]}
          />
        ) : null}
      </div>
    </Section>
  );
}

export function ProjectDefaults({ project }: { project: Project }) {
  const { can } = useMe();
  const [open, setOpen] = useState(false);
  const prefs = (project.resource_preferences ?? {}) as Prefs;
  const session = (project.session_defaults ?? {}) as Defaults;
  // the form starts from what still applies: a saved choice that is gone is not sent again
  const usable = (project.session_defaults_now ?? {}) as Defaults;
  const hs = useRead<HarnessList>(paths.listHarnesses());
  const mode = session.permission_mode;
  const modeSaid = mode ? (modeName(hs.data?.harnesses.find((h) => h.id === session.harness_id), mode) ?? mode) : 'the account’s own';
  const set = !!(project.resource_preferences || project.session_defaults);
  return (
    <Section title="Defaults">
      <div data-defaults="">
        <p className="hint">New missions and new sessions of this project start with these. A change here does not reach missions that already exist.</p>
        {set ? (
          <KV
            rows={[
              ['Missions', <PrefsText p={prefs} />],
              [
                'Sessions',
                session.harness_id ? (
                  <>
                    {session.harness_id} · account {session.account_id ? <AccountName id={session.account_id} /> : 'the tool’s own'} · model {session.model ?? 'the tool’s default'} · effort{' '}
                    {session.effort ?? 'the tool’s default'} · permission mode {modeSaid}
                  </>
                ) : (
                  'none'
                ),
              ],
            ]}
          />
        ) : (
          <Empty>Nothing is set: Archeus chooses as usual.</Empty>
        )}
        {[...(project.defaults_notes ?? []), ...(project.session_notes ?? [])].map((why, i) => (
          <p key={i} className="warn">
            {why}
          </p>
        ))}
        {!can('admin') ? null : open ? (
          <Form project={project} prefs={prefs} session={usable} done={() => setOpen(false)} />
        ) : null}
        {can('admin') ? (
          <div className="row">
            {open ? null : (
              <button type="button" className="btn link" onClick={() => setOpen(true)}>
                Change defaults…
              </button>
            )}
            {set ? <Write project={project} clear body={{ resource_preferences: {}, session_defaults: {} }} done={() => setOpen(false)} /> : null}
          </div>
        ) : null}
      </div>
    </Section>
  );
}

function Form({ project, prefs, session, done }: { project: Project; prefs: Prefs; session: Defaults; done: () => void }) {
  const hs = useRead<HarnessList>(paths.listHarnesses());
  const as = useRead<AccountList>(paths.listAccounts());
  const [f, setF] = useState<PrefsForm>({
    preferred_harnesses: (prefs.preferred_harnesses ?? []).join(', '),
    forbidden_harnesses: (prefs.forbidden_harnesses ?? []).join(', '),
    preferred_accounts: (prefs.preferred_accounts ?? []).join(', '),
    forbidden_accounts: (prefs.forbidden_accounts ?? []).join(', '),
    max_cost_band: prefs.max_cost_band ?? '',
    session_policy: prefs.session_policy === 'new' ? 'new' : '',
  });
  const [picked, setPicked] = useState<Partial<Choice>>({});
  const choice = chosen(picked, session, '');
  const lists = {
    preferred_harnesses: listed(f.preferred_harnesses),
    forbidden_harnesses: listed(f.forbidden_harnesses),
    preferred_accounts: listed(f.preferred_accounts),
    forbidden_accounts: listed(f.forbidden_accounts),
  };
  const sessions = choice.harness ? { harness_id: choice.harness, account_id: choice.account || null, model: choice.model || null, effort: choice.effort || null, permission_mode: choice.mode || null } : {};
  return (
    <form className="form" onSubmit={(e) => e.preventDefault()}>
      <p className="hint">A ceiling here can only be low or medium. A mission’s own preferences can change what it starts with.</p>
      <PrefsFields f={f} setF={setF} bands={['low', 'medium']} />
      <ToolFields choice={choice} set={(p) => setPicked(p.harness === undefined ? { ...picked, ...p } : { harness: p.harness })} tools={startable(hs.data?.harnesses ?? [])} accounts={as.data?.accounts ?? []} noTool="not set" />
      <Write project={project} body={{ resource_preferences: { ...lists, max_cost_band: (f.max_cost_band || null) as 'low' | 'medium' | null, session_policy: (f.session_policy || null) as 'new' | null }, session_defaults: sessions }} done={done} />
    </form>
  );
}
