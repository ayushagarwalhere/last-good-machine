// Small SVG helpers the desk's data drawings use (the night walk, the fork tree, the Try-it progress line).
// The page's embroidered art (lettering, portraits, borders) is src/stitch/, drawn from build-time art.
import { gsap } from 'gsap';

const NS = 'http://www.w3.org/2000/svg';
export const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
/** gsap when motion is allowed, otherwise null (every caller then draws the finished state). */
export const motion = () => (reduced() ? null : gsap);
export const sv = (tag, attrs = {}, content) => {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (content !== undefined) n.textContent = content;
  return n;
};
let uid = 0;
/** A path revealed through a mask whose dashoffset is tweened; `drawn` starts it finished. */
export function maskedPath(parent, d, cls, drawn) {
  const id = 'sm' + ++uid,
    mask = sv('mask', { id, maskUnits: 'userSpaceOnUse', x: -20, y: -20, width: 99999, height: 99999 });
  const m = sv('path', { d, class: 'mask-line' });
  mask.append(m);
  const p = sv('path', { d, class: cls, mask: `url(#${id})` });
  parent.append(mask, p);
  const L = Math.ceil(m.getTotalLength ? m.getTotalLength() : 1000) + 2;
  m.dataset.len = L;
  m.style.strokeDasharray = `${L} ${L}`;
  m.style.strokeDashoffset = drawn ? '0' : String(L);
  return { mask: m, path: p, len: L };
}
/** Reveal a masked path stitch by stitch (the dashoffset steps one 14-unit stitch at a time). */
export function sewTween(tl, maskPath, at, speed = 700) {
  const L = +maskPath.dataset.len,
    g = motion();
  if (!g) {
    maskPath.style.strokeDashoffset = '0';
    return;
  }
  tl.to(maskPath, { strokeDashoffset: 0, duration: Math.max(0.15, L / speed), ease: `steps(${Math.max(1, Math.ceil(L / 14))})` }, at);
}
