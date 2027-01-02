// Shared state for the embroidery: the pointer, sound on/off, whether the loader has finished,
// and the live threads (one per drawing that is sewing). Threads change every frame, so they live in a
// plain map the overlay reads in its rAF loop, not in React state.
import { create } from 'zustand';
import type { Pt } from './math';

type State = {
  mouse: Pt | null;
  sound: boolean;
  introDone: boolean;
  setSound: (on: boolean) => void;
  finishIntro: () => void;
};

export const useStitchStore = create<State>(set => ({
  mouse: null,
  sound: false,
  introDone: false,
  setSound: on => set({ sound: on }),
  finishIntro: () => set({ introDone: true }),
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
};

/** key -> live thread. One drawing per key: starting a drawing again replaces its thread. */
export const threads = new Map<string, Thread>();
