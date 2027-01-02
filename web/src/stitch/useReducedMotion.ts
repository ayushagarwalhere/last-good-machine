import { useSyncExternalStore } from 'react';

const query = '(prefers-reduced-motion: reduce)';
const subscribe = (fn: () => void) => {
  const m = matchMedia(query);
  m.addEventListener('change', fn);
  return () => m.removeEventListener('change', fn);
};

/** True when the visitor asked for less motion: every drawing is then shown finished, with no thread and no loader. */
export const prefersReducedMotion = () => typeof matchMedia !== 'undefined' && matchMedia(query).matches;

export function useReducedMotion() {
  // The prerendered page assumes motion; the client corrects it on hydration.
  return useSyncExternalStore(subscribe, prefersReducedMotion, () => false);
}
