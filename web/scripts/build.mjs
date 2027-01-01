// npm run build: type-check, build the client into ../lgm/web, then prerender the page into its
// index.html (static generation at build time: the Sprite serves plain files, no render server).
import { rmSync, readFileSync, writeFileSync, existsSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'vite';

const root = fileURLToPath(new URL('..', import.meta.url));
const out = root + '../lgm/web/';
const tmp = root + 'node_modules/.cache/lgm-ssr/';

// hashed bundles from the last build would pile up: the assets folder is ours alone
rmSync(out + 'assets', { recursive: true, force: true });
await build({ root, logLevel: 'warn' });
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
