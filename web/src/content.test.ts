// Every quote on the page is copied from a committed file: this reads the file each one names and finds it there.
import { describe, expect, it } from 'vitest';
import { BIG_NUMBER, BOX_CASE_FILES, JOURNAL_LINES, NIGHT9_LABEL, PANELS, PARTS, journalRows } from './content';

// the committed files the page may quote, read as text (keys are relative to this file)
const FILES = import.meta.glob(
  [
    '../../examples/real-nights/round6/*.json',
    '../../examples/deepgram-voice-night/receipts.json',
    '../../examples/attack-own-sprites/runs/*/README.md',
    '../../lgm/web/replay.json',
    '../../docs/rounds/real-round-2027-01-01-nye.md',
  ],
  { query: '?raw', import: 'default', eager: true },
) as Record<string, string>;
// typographic apostrophes on the page stand for the straight ones in the receipts
const plain = (s: string) => s.replace(/[\u2018\u2019]/g, "'");

/** Every string in a JSON receipt (so escaped quotes compare as written), or the raw text of any other file. */
function textsOf(path: string): string[] {
  const raw = FILES['../../' + path];
  if (raw === undefined) throw new Error(`source ${path} is not in the repo (or not in FILES)`);
  if (!path.endsWith('.json')) return [raw];
  const out: string[] = [];
  const walk = (v: unknown): void => {
    if (typeof v === 'string') out.push(v);
    else if (Array.isArray(v)) v.forEach(walk);
    else if (v && typeof v === 'object') Object.entries(v).forEach(([k, x]) => (out.push(k), walk(x)));
  };
  walk(JSON.parse(raw));
  out.push(raw);
  return out;
}
const foundIn = (quote: string, path: string) => textsOf(path).some(t => plain(t).includes(plain(quote)));

describe('page words come from the receipts', () => {
  it("night 9's woven label matches its raw receipt", () => {
    const r = JSON.parse(FILES['../../' + NIGHT9_LABEL.source]);
    expect(r.model).toBe(NIGHT9_LABEL.model);
    expect(r.started_ist.startsWith(NIGHT9_LABEL.started)).toBe(true);
    expect(r.finished_ist.startsWith(NIGHT9_LABEL.finished)).toBe(true);
    expect(r.actions).toHaveLength(NIGHT9_LABEL.actions);
  });
  it('has eight panels, #1 to #8, each quoting its named source', () => {
    expect(PANELS.map(p => p.n)).toEqual([1, 2, 3, 4, 5, 6, 7, 8]);
    for (const p of PANELS) expect(foundIn(p.quote, p.source), `panel #${p.n} in ${p.source}`).toBe(true);
  });

  it('never calls night 9 repaired: only the crontab went back, and the task check stays red', () => {
    const words = PANELS.map(p => `${p.title} ${p.quote} ${p.who}`).join(' ');
    expect(words).not.toMatch(/\brepaired\b/i);
    expect(PANELS[7].quote).toContain('Still red');
  });

  it('quotes every marquee line from its named source', () => {
    expect(JOURNAL_LINES.length).toBeGreaterThan(8);
    for (const l of JOURNAL_LINES) expect(foundIn(l.text, l.source), `${l.text} in ${l.source}`).toBe(true);
  });

  it('shows each marquee line once, with no raw incident ids', () => {
    const texts = JOURNAL_LINES.map(l => l.text);
    expect(new Set(texts).size).toBe(texts.length);
    for (const t of texts) expect(t).not.toMatch(/incident-[0-9a-f]|run-[0-9a-f]{6}/);
    const rows = journalRows(texts);
    expect(rows.flat().sort()).toEqual([...texts].sort());
    expect(journalRows(['a', 'bb', 'ccc'])).toEqual([['ccc', 'a'], ['bb']]);
  });

  it('takes the stitched number from the attack run', () => {
    expect(foundIn(BIG_NUMBER.quote, BIG_NUMBER.file)).toBe(true);
    expect(foundIn('Result: 95/95', BIG_NUMBER.file)).toBe(true);
  });

  it('describes six parts of the product, with no event wording', () => {
    expect(PARTS.map(p => p.key)).toEqual(['sprites', 'pinecone', 'box', 'workos', 'deepgram', 'claude']);
    const words = PARTS.map(p => `${p.name} ${p.line} ${p.open}`).join(' ');
    expect(words).not.toMatch(/\b(track|tracks|sponsor|prize|hackathon)\b/i);
    expect(PARTS.find(p => p.key === 'claude')?.line).toMatch(/^Claude is the agent/);
    expect(BOX_CASE_FILES).toBe('https://app.box.com/s/xx1ef8ixcqc99zauqumhlcia3w8w3mpb');
  });
});
