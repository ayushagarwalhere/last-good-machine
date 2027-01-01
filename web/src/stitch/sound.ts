// Soft machine-stitch ticks, synthesized (no audio files). Off by default; the header toggle turns them on.
import { useStitchStore } from './store';

let ctx: AudioContext | null = null;
let last = 0;

/** One tick, as the needle changes direction; at most one every 30 ms. */
export function tick() {
  if (!useStitchStore.getState().sound) return;
  const now = performance.now();
  if (now - last < 30) return;
  last = now;
  ctx ??= new AudioContext();
  const t = ctx.currentTime,
    len = 0.018;
  const buf = ctx.createBuffer(1, Math.ceil(ctx.sampleRate * len), ctx.sampleRate),
    data = buf.getChannelData(0);
  for (let i = 0; i < data.length; i++) data[i] = (Math.random() * 2 - 1) * Math.exp(-i / (data.length / 5));
  const src = ctx.createBufferSource(),
    filter = ctx.createBiquadFilter(),
    gain = ctx.createGain();
  filter.type = 'bandpass';
  filter.frequency.value = 2400 + Math.random() * 600;
  filter.Q.value = 2.5;
  gain.gain.value = 0.16;
  src.buffer = buf;
  src.connect(filter).connect(gain).connect(ctx.destination);
  src.start(t);
}
