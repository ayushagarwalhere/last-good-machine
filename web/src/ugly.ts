// Ugly sweater mode: the visitor's choice, off by default, remembered in localStorage. It only sets
// <html data-ugly="on|off">; every change it makes is CSS (styles/ugly.css) plus the desk's jingle on
// the snag, so no island is re-rendered and nothing moves under the scroll code.
import { useSyncExternalStore } from 'react';

const KEY = 'lgm-ugly';
const listeners = new Set<() => void>();
let chosen: boolean | null = null; // this page's choice, kept even when storage is blocked

export function uglyOn(): boolean {
  if (chosen !== null) return chosen;
  try {
    return localStorage.getItem(KEY) === 'on';
  } catch {
    return false; // storage blocked: the strict page
  }
}

export function applyUgly(on: boolean) {
  document.documentElement.dataset.ugly = on ? 'on' : 'off';
}

export function setUgly(on: boolean) {
  chosen = on;
  try {
    localStorage.setItem(KEY, on ? 'on' : 'off');
  } catch {
    // storage blocked: the choice lasts for this page only
  }
  applyUgly(on);
  listeners.forEach(l => l());
}

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => listeners.delete(l);
};

/** false on the prerendered page and on the first client render, then the stored choice. */
export const useUgly = () => useSyncExternalStore(subscribe, uglyOn, () => false);
