import React from "react";
import { Easing, Img, OffthreadVideo, staticFile, interpolate } from "remotion";
import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadFont as loadMono } from "@remotion/google-fonts/IBMPlexMono";
import words from "./words.json";
import timeline from "./timeline.json";

export const FPS = 30;
export const W = 1920, H = 1080;
export const inter = loadInter("normal", { weights: ["400", "500", "600", "700"], subsets: ["latin"] }).fontFamily;
export const mono = loadMono("normal", { weights: ["400", "500"], subsets: ["latin"] }).fontFamily;
export const pixel = "Silkscreen";
export const C = { red: "#C8102E", green: "#1F7A45", gold: "#FFD23F", cream: "#FFFAF0", night: "#151826", ink: "#1b1418", pink: "#ff5fa2", lime: "#c6f432" };

export const TL = timeline as { duration: number; scenes: { id: string; start: number; end: number; voiceStart: number | null; voiceEnd: number | null }[]; chunks: { id: string; start: number; end: number }[] };
export const scene = (id: string) => TL.scenes.find((s) => s.id === id)!;
export const chunk = (id: string) => TL.chunks.find((c) => c.id === id)!;

type Word = { text: string; startMs: number; endMs: number };
const WORDS = words as Word[];
/** Film time (s) of the first spoken word starting with `w` at or after `after` s. Cues follow the voice. */
export const at = (w: string, after = 0): number => {
  const k = w.toLowerCase();
  const hit = WORDS.find((x) => x.startMs / 1000 >= after - 0.05 && x.text.toLowerCase().replace(/[^a-z0-9.:'-]/g, "").startsWith(k));
  if (!hit) throw new Error("cue word not found: " + w + " after " + after);
  return hit.startMs / 1000;
};

export const ez = Easing.bezier(0.45, 0, 0.2, 1);
export const clamp01 = (x: number) => Math.max(0, Math.min(1, x));
/** 0→1 ramp between a and b (eased). */
export const ramp = (t: number, a: number, b: number, e = ez) => e(clamp01((t - a) / (b - a)));
export const lerp = (a: number, b: number, p: number) => a + (b - a) * p;

export type Key = { t: number; x: number; y: number; w: number };
/** Camera over a source image/video: keys give the source-pixel centre and the source width shown. */
export const view = (t: number, keys: Key[]) => {
  if (t <= keys[0].t) return keys[0];
  for (let i = 0; i < keys.length - 1; i++) {
    const a = keys[i], b = keys[i + 1];
    if (t <= b.t) {
      const p = ez(clamp01((t - a.t) / (b.t - a.t)));
      return { t, x: lerp(a.x, b.x, p), y: lerp(a.y, b.y, p), w: Math.exp(lerp(Math.log(a.w), Math.log(b.w), p)) };
    }
  }
  return keys[keys.length - 1];
};

export const Cam: React.FC<{
  src: string; sw: number; sh: number; keys: Key[]; t: number; fw?: number; fh?: number;
  video?: boolean; startFrom?: number; rate?: number; filter?: string; drift?: number; children?: React.ReactNode;
}> = ({ src, sw, sh, keys, t, fw = W, fh = H, video, startFrom = 0, rate = 1, filter, drift = 0.006, children }) => {
  const v = view(t, keys);
  const w = v.w * (1 - drift * (t - keys[0].t)); // a slow, continuous push so no frame is ever still
  const s = fw / w;
  const st: React.CSSProperties = { position: "absolute", width: sw * s, height: sh * s, left: fw / 2 - v.x * s, top: fh / 2 - v.y * s, filter };
  return (
    <div style={{ position: "absolute", width: fw, height: fh, overflow: "hidden" }}>
      {video ? <OffthreadVideo src={staticFile(src)} muted startFrom={Math.round(startFrom * FPS)} playbackRate={rate} style={st} />
        : <Img src={staticFile(src)} style={st} />}
      {/* overlays drawn in source pixels move with the camera */}
      <div style={{ position: "absolute", left: fw / 2 - v.x * s, top: fh / 2 - v.y * s, width: sw * s, height: sh * s, transform: `scale(${1})` }}>
        <div style={{ position: "absolute", left: 0, top: 0, width: sw, height: sh, transform: `scale(${s})`, transformOrigin: "0 0" }}>{children}</div>
      </div>
    </div>
  );
};

/** A box drawn round a source-pixel rect (inside <Cam> children): strokes on from p=0 to 1. */
export const Mark: React.FC<{ x: number; y: number; w: number; h: number; p: number; color?: string; fill?: string; r?: number; sw?: number }> = ({ x, y, w, h, p, color = C.gold, fill = "transparent", r = 10, sw = 6 }) => {
  const per = 2 * (w + h);
  return (
    <svg style={{ position: "absolute", left: x - 12, top: y - 12, overflow: "visible" }} width={w + 24} height={h + 24}>
      <rect x={6} y={6} width={w + 12} height={h + 12} rx={r} fill={fill} opacity={p > 0 ? 1 : 0} stroke={color} strokeWidth={sw}
        strokeDasharray={per + 60} strokeDashoffset={(per + 60) * (1 - p)} style={{ filter: `drop-shadow(0 0 10px ${color}88)` }} />
    </svg>
  );
};

/** Underline stroke under a source rect. */
export const Under: React.FC<{ x: number; y: number; w: number; p: number; color?: string }> = ({ x, y, w, p, color = C.gold }) => (
  <div style={{ position: "absolute", left: x, top: y, width: w * p, height: 7, borderRadius: 4, background: color, boxShadow: `0 0 12px ${color}` }} />
);

export const Chip: React.FC<{ children: React.ReactNode; t: number; a: number; b?: number; x?: number; y?: number; tone?: "dark" | "light"; align?: "left" | "right" }> = ({ children, t, a, b = 1e9, x = 64, y = 56, tone = "dark", align = "left" }) => {
  const o = ramp(t, a, a + 0.35) * (1 - ramp(t, b - 0.3, b));
  const dark = tone === "dark";
  return (
    <div style={{ position: "absolute", top: y, [align]: x, opacity: o, transform: `translateY(${(1 - o) * -8}px)`, fontFamily: inter, fontWeight: 600, fontSize: 26,
      letterSpacing: 0.4, color: dark ? "#f6efe2" : "#2a1f22", background: dark ? "rgba(16,14,20,.72)" : "rgba(255,250,240,.9)", padding: "9px 18px",
      borderRadius: 999, border: `1.5px solid ${dark ? "rgba(255,210,63,.55)" : "rgba(200,16,46,.35)"}`, backdropFilter: "blur(6px)", whiteSpace: "nowrap" } as React.CSSProperties}>
      {children}
    </div>
  );
};

export const Foot: React.FC<{ children: React.ReactNode; t: number; a: number; b?: number; dark?: boolean; y?: number }> = ({ children, t, a, b = 1e9, dark = true, y = 50 }) => {
  const o = ramp(t, a, a + 0.4) * (1 - ramp(t, b - 0.3, b));
  return (
    <div style={{ position: "absolute", left: 64, right: 64, bottom: y, opacity: o, fontFamily: inter, fontSize: 26, lineHeight: 1.35, color: dark ? "rgba(250,244,232,.92)" : "#3a2c30",
      textShadow: dark ? "0 2px 8px rgba(0,0,0,.7)" : "none" }}>{children}</div>
  );
};

export const Card: React.FC<{ children: React.ReactNode; x?: number; y?: number; w?: number; h?: number; style?: React.CSSProperties }> = ({ children, x = 160, y = 90, w = 1600, h = 900, style }) => (
  <div style={{ position: "absolute", left: x, top: y, width: w, height: h, borderRadius: 22, overflow: "hidden",
    boxShadow: "0 40px 90px rgba(0,0,0,.55), 0 0 0 1.5px rgba(255,230,180,.25)", ...style }}>{children}</div>
);

export const fade = (t: number, a: number, b: number, d = 0.4) => ramp(t, a, a + d) * (1 - ramp(t, b - d, b));
export const num = (t: number, a: number, b: number, v: number, dec = 0) => (lerp(0, v, ramp(t, a, b, Easing.out(Easing.cubic)))).toFixed(dec);
export { interpolate };
