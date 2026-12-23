// GET /v1/models in words (ADR-0036). Core decides every state and reason;
// nothing here judges whether a model can run.
import type { CatalogueModel, ModelList, ModelOffer } from '../api/generated.ts';
import { ago } from './present.ts';

const WORDS: Record<ModelOffer['state'], string> = {
  AVAILABLE: 'Ready',
  NOT_CONFIGURED: 'Not set up',
  DISABLED: 'Turned off',
  HARNESS_UNSUPPORTED: 'Cannot run here',
  AUTH_REQUIRED: 'Sign-in needed',
  HEALTH_CHECK_FAILED: 'Not responding',
  UNAVAILABLE: 'At its limit',
};

const SOURCES: Record<CatalogueModel['source'], string> = {
  bundled: 'built-in list',
  cache: 'list saved from the provider',
  pi_package: 'list shipped with pi',
};

export function offerWords(o: ModelOffer): string {
  if (o.state === 'AVAILABLE') {
    const said = `Ready · ${o.served_at ? `last answered ${ago(o.served_at)}` : 'unproven, no answer from it recorded yet'}`;
    return o.reason ? `${said}. ${o.reason}` : said;
  }
  const until = o.until ? ` until ${o.until.slice(0, 16).replace('T', ' ')} UTC` : '';
  return `${WORDS[o.state]}${until}: ${o.reason}`;
}

export function catalogueNote(rows: CatalogueModel[]): string {
  const { source, observed_at } = rows[0]!;
  return `${rows.length} ${rows.length === 1 ? 'model' : 'models'} in its catalogue (${SOURCES[source]}${observed_at ? `, ${ago(observed_at)}` : ''})`;
}

export function byTool(l: ModelList) {
  return l.tools.map((tool) => ({
    tool,
    offers: l.offers.filter((o) => o.harness_id === tool.harness_id),
    catalogue: l.catalogue.filter((c) => c.harness_id === tool.harness_id),
  }));
}
