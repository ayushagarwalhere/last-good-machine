// Every drawing with a phone and a desktop version keeps its phone shape in index.css, so the prerendered
// desktop drawing never shifts the page when a phone swaps the phone drawing in after hydration.
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const read = path => readFileSync(new URL(path, import.meta.url), 'utf8');
const ART = JSON.parse(read('../src/art/index.json'));
const css = read('../src/styles/index.css');

describe('phone drawing shapes', () => {
  const pairs = Object.keys(ART).filter(id => id.endsWith('-pc') && ART[id.replace(/-pc$/, '-sp')]);
  it('covers every phone/desktop pair', () => expect(pairs.length).toBeGreaterThan(0));
  it.each(pairs)('%s takes its phone shape before hydration', id => {
    const sp = ART[id.replace(/-pc$/, '-sp')];
    const m = css.match(new RegExp(`\\.stitch\\[data-art='${id}'\\][^{]*\\{\\s*aspect-ratio:\\s*(\\d+)\\s*/\\s*(\\d+)`));
    expect(m, `no aspect-ratio rule for ${id} in index.css`).not.toBeNull();
    expect(+m[1] / +m[2]).toBeCloseTo(sp.w / sp.h, 6);
  });
});
