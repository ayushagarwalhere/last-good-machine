// The stitching's length and position math, kept free of the DOM so it is unit-tested.

export type Pt = { x: number; y: number };
export type Box = { left: number; top: number; width: number; height: number };

/** Default needle speed, in artboard units per second: every stitch moves at the same pace. */
export const DRAW_SPEED = 8150;

/** Seconds a path of `length` units takes at `speed` units per second. */
export const durationFor = (length: number, speed = DRAW_SPEED) => (speed > 0 ? length / speed : 0);

/** The needle's distance along a path, from the tween's current dashoffset. */
export const sewnLength = (length: number, dashoffset: number) => Math.min(length, Math.max(0, length - dashoffset));

/** An artboard point (viewBox units) to a screen point, given the SVG's on-screen box. */
export function toScreen(p: Pt, box: Box, viewW: number, viewH: number): Pt {
  return { x: box.left + (p.x * box.width) / viewW, y: box.top + (p.y * box.height) / viewH };
}

/**
 * Where the thread hangs from: the cursor; before any mouse move, the bottom centre of the
 * viewport; on a touch screen, the top centre.
 */
export function anchorFor(mouse: Pt | null, vw: number, vh: number, touch: boolean): Pt {
  if (touch) return { x: vw / 2, y: 0 };
  return mouse ?? { x: vw / 2, y: vh };
}

/** Which artboard a width uses: the 375-wide phone art below 768 px, the 1366-wide desktop art above. */
export const layoutFor = (width: number) => (width < 768 ? 'sp' : 'pc');

/** Number of straight segments in an "M x y L x y ..." path: one satin swing each. */
export const swingsIn = (d: string) => (d.match(/L/g) || []).length;
