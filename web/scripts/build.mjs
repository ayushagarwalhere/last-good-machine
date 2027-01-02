// npm run build: type-check, build the client into ../lgm/web, then prerender the page into its
// index.html (static generation at build time: the Sprite serves plain files, no render server).
import { rmSync, readFileSync, writeFileSync, existsSync, readdirSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'vite';

const root = fileURLToPath(new URL('..', import.meta.url));
const out = root + '../lgm/web/';
const tmp = root + 'node_modules/.cache/lgm-ssr/';

// The committed art in lgm/web/art is the one source (npm run art writes it); the page build must not
// change a byte of it. web/public may hold no art folder, or Vite would copy it over the committed one.
if (existsSync(root + 'public/art')) throw new Error('web/public/art exists: delete it, the art lives in lgm/web/art');
const artHash = () => {
  const h = createHash('sha256');
  for (const f of readdirSync(out + 'art', { recursive: true, withFileTypes: true })
    .filter(d => d.isFile())
    .map(d => `${d.parentPath}/${d.name}`)
    .sort())
    h.update(f.slice(out.length)).update(readFileSync(f));
  return h.digest('hex');
};
const artBefore = artHash();

// hashed bundles from the last build would pile up: the assets folder is ours alone
rmSync(out + 'assets', { recursive: true, force: true });
await build({ root, logLevel: 'warn' });
// Stylesheets name the art as /art/… (it lives beside the build, outside Vite's root, so Vite leaves it as written).
// The built CSS sits in assets/, so ../art/ reaches it at the desk's root and under the replay site's sub-path alike.
for (const f of readdirSync(out + 'assets').filter(n => n.endsWith('.css'))) {
  const css = readFileSync(out + 'assets/' + f, 'utf8');
  writeFileSync(out + 'assets/' + f, css.replaceAll('url(/art/', 'url(../art/'));
}
if (artHash() !== artBefore) throw new Error('the page build changed lgm/web/art: the committed art must stay as it is');
await build({ root, logLevel: 'warn', build: { ssr: 'src/entry-server.tsx', outDir: tmp, emptyOutDir: true, copyPublicDir: false } });

const entry = tmp + 'entry-server.js';
if (!existsSync(entry)) throw new Error(`prerender bundle missing: ${entry}`);
const { render } = await import(pathToFileURL(entry).href);
const html = readFileSync(out + 'index.html', 'utf8');
if (!html.includes('<!--app-->')) throw new Error('index.html has no <!--app--> slot');
const page = render();
// the server's CSP forbids inline styles: fail the build rather than ship a page the browser half-blocks
if (/\sstyle="/.test(page)) throw new Error('prerendered HTML contains an inline style attribute');
writeFileSync(out + 'index.html', html.replace('<!--app-->', page));
rmSync(tmp, { recursive: true, force: true });
console.log(`built ${out}index.html (${(page.length / 1024).toFixed(0)} KB of prerendered HTML)`);
