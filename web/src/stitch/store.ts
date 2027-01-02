// Shared state for the embroidery: the pointer, sound on/off, whether the opening is on screen and has finished,
// and the live threads (one per drawing that is sewing). Threads change every frame, so they live in a
// plain map the overlay reads in its rAF loop, not in React state.
import { create } from 'zustand';
import type { Pt } from './math';

type State = {
  mouse: Pt | null;
  sound: boolean;
  introDone: boolean;
  /** The opening is under way (its first line is sewn, or there is no opening): what it covers may load now. */
  opened: boolean;
  setSound: (on: boolean) => void;
  open: () => void;
  finishIntro: () => void;
};

export const useStitchStore = create<State>(set => ({
  mouse: null,
  sound: false,
  introDone: false,
  opened: false,
  setSound: on => set({ sound: on }),
  open: () => set({ opened: true }),
  finishIntro: () => set({ introDone: true, opened: true }),
}));

if (typeof window !== 'undefined') {
  // One listener for the whole page; the store is read with getState() in the animation loop.
  addEventListener('mousemove', e => useStitchStore.setState({ mouse: { x: e.clientX, y: e.clientY } }), { passive: true });
}

export type Thread = {
  /** Where the thread hangs from right now (cursor, or a shuttle edge for the loader). */
  anchor: () => Pt;
  /** The needle point on screen, written by the drawing's tween. */
  needle: Pt;
  color: string;
  /** Set when the drawing completes: the overlay lets the thread go. */
  done: boolean;
  /** Needle only, no rope: a touch screen's thread would hang from the top edge across the text. */
  bare: boolean;
};

/** key -> live thread. One drawing per key: starting a drawing again replaces its thread. */
export const threads = new Map<string, Thread>();

const wakers = new Set<() => void>();
/** Put up (or refresh) a live thread and wake whatever draws threads: their loops sleep while none are live. */
export function liveThread(key: string, t: Thread) {
  threads.set(key, t);
  for (const wake of wakers) wake();
}
/** Be called whenever a thread goes up; returns the unsubscribe. */
export function onThread(wake: () => void) {
  wakers.add(wake);
  return () => void wakers.delete(wake);
}
