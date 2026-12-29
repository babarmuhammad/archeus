// Control > Help (inventory row 55): where each thing is, what each place is
// for and which keys work. Places, sections and keys come from the tables the
// navigation and the handlers read, so this page cannot fall behind them.
import { destinationKey, keyGroups, LINUX } from '../nav/keys.ts';
import { CONTROL_SECTIONS, DESTINATIONS, href } from '../nav/destinations.ts';
import { Section } from '../components/ui.tsx';

const FIRST = [
  { what: 'Add a project', to: href({ view: 'world' }), how: 'open “New project” on World.' },
  { what: 'Start a mission', to: href({ view: 'now' }), how: 'write what you want on Now and press Send.' },
  { what: 'Answer what needs you', to: href({ view: 'attention' }), how: 'everything waiting on you is on Attention.' },
  { what: 'Find a session', to: href({ view: 'control', section: 'sessions' }), how: 'search and filter under Control, Sessions.' },
];

export function Help() {
  return (
    <>
      <Section title="First things">
        <ul className="help-first">
          {FIRST.map((f) => (
            <li key={f.what}>
              <a href={f.to}>{f.what}</a>: {f.how}
            </li>
          ))}
          <li>
            Open the terminal screen: run <code>archeus tui</code> in a terminal and press <kbd>?</kbd> there. <code>archeus --help</code> lists the command-line commands.
          </li>
        </ul>
      </Section>
      <Section title="Places">
        <dl className="help-list">
          {DESTINATIONS.map((d) => (
            <div key={d.id}>
              <dt>
                <a href={href(d.id === 'control' ? { view: 'control', section: 'autonomy' } : { view: d.id })}>{d.label}</a>
              </dt>
              <dd>
                {d.blurb}
                {destinationKey(d, LINUX) ? (
                  <>
                    {' '}
                    <kbd>{destinationKey(d, LINUX)}</kbd>
                  </>
                ) : null}
              </dd>
            </div>
          ))}
        </dl>
      </Section>
      <Section title="In Control">
        <dl className="help-list">
          {CONTROL_SECTIONS.map((s) => (
            <div key={s.id}>
              <dt>
                <a href={href({ view: 'control', section: s.id })}>{s.label}</a>
              </dt>
              <dd>{s.blurb}</dd>
            </div>
          ))}
        </dl>
      </Section>
      <Section title="Keys">
        <p className="hint">Tab moves on, Enter presses what is focused and Esc closes a dialog. Shift F10 opens the menu of a mission row on Work.</p>
        <div className="help-keys">
          {keyGroups(LINUX).map((g) => (
            <div key={g.where}>
              <h3>{g.where}</h3>
              <dl className="help-list">
                {g.rows.map((r) => (
                  <div key={r.show + r.does}>
                    <dt>
                      <kbd>{r.show}</kbd>
                    </dt>
                    <dd>{r.does}</dd>
                  </div>
                ))}
              </dl>
            </div>
          ))}
        </div>
      </Section>
    </>
  );
}
