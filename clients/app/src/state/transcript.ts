// P22: the stored transcript of a session, as the client reads and exports it.
// Core redacts and pages it; this text is untrusted and is only ever shown or
// written as text.
import { api, type Send, type SessionTranscript } from '../api/generated.ts';

export type TranscriptStatus = SessionTranscript['status'];
export type TranscriptMessage = SessionTranscript['messages'][number];

export const transcriptNote = (status: Exclude<TranscriptStatus, 'ok'>): string =>
  ({
    none: 'Core holds no transcript for this session.',
    gone: 'The transcript is gone: the harness no longer has this session’s file.',
    unreadable: 'The transcript could not be read. Nothing about the session was changed.',
    too_large: 'The transcript file is too large to read here.',
  })[status];

/** Every page in order. Any answer but `ok` ends it with no messages: a part
 * of a transcript is never taken for the whole. */
export async function readTranscript(send: Send, id: string): Promise<{ status: TranscriptStatus; omitted: number; messages: TranscriptMessage[] }> {
  const messages: TranscriptMessage[] = [];
  let offset: number | null = 0;
  let omitted: number | null = null;
  while (offset !== null) {
    const p: SessionTranscript = await api.sessionTranscript(send, id, { offset });
    if (p.status !== 'ok') return { status: p.status, omitted: 0, messages: [] };
    messages.push(...p.messages);
    omitted ??= p.omitted;
    offset = p.next_offset;
  }
  return { status: 'ok', omitted: omitted ?? 0, messages };
}

export function transcriptMarkdown(title: string, t: { omitted: number; messages: TranscriptMessage[] }): string {
  const out = [`# ${title}`];
  if (t.omitted) out.push(`${t.omitted} earlier messages are not included.`);
  for (const m of t.messages) {
    // a fence longer than any run inside it: no message can close it and become markup
    const fence = '`'.repeat(Math.max(3, ...(m.text.match(/`+/g) ?? []).map((r) => r.length + 1)));
    out.push(`## ${m.role === 'user' ? 'You' : 'Assistant'}`, `${fence}text\n${m.text}\n${fence}`);
    if (m.cut) out.push('(This message was cut.)');
  }
  return out.join('\n\n') + '\n';
}
