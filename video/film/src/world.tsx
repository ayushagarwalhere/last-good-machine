import React from "react";
import { AbsoluteFill, OffthreadVideo, Sequence, staticFile } from "remotion";
import { C, FPS, H, W, clamp01, ez, inter, lerp, mono, pixel, ramp } from "./lib";

/** Warm macro wool that never stops moving: the two backdrop clips alternate with 1 s dissolves. */
export const Wool: React.FC<{ from: number; dur: number; tone?: "night" | "day"; blur?: number }> = ({ from, dur, tone = "night", blur = 2 }) => {
  const seg = 12, n = Math.ceil(dur / (seg - 1)) + 1;
  const f = tone === "night" ? `sepia(.55) saturate(1.6) hue-rotate(-18deg) brightness(.42) contrast(1.1) blur(${blur}px)` : `sepia(.35) saturate(1.1) brightness(1.02) contrast(.9) blur(${blur}px)`;
  return (
    <AbsoluteFill style={{ background: tone === "night" ? "#120d10" : C.cream }}>
      {Array.from({ length: n }).map((_, i) => (
        <Sequence key={i} from={Math.round((i * (seg - 1)) * FPS)} durationInFrames={seg * FPS} layout="none">
          <SegFade seg={seg}>
            <OffthreadVideo src={staticFile(i % 2 ? "footage/F4_backdrop_b.mp4" : "footage/F4_backdrop_a.mp4")} muted startFrom={(i * 37) % 2 * FPS}
              style={{ width: W * 1.08, height: H * 1.08, marginLeft: -W * 0.04, marginTop: -H * 0.04, objectFit: "cover", filter: f }} />
          </SegFade>
        </Sequence>
      ))}
      <AbsoluteFill style={{ background: tone === "night" ? "radial-gradient(ellipse at 50% 45%, rgba(0,0,0,0) 35%, rgba(5,3,6,.7) 100%)" : "radial-gradient(ellipse at 50% 45%, rgba(255,250,240,0) 40%, rgba(120,90,60,.25) 100%)" }} />
    </AbsoluteFill>
  );
};
const SegFade: React.FC<{ seg: number; children: React.ReactNode }> = ({ seg, children }) => {
  // opacity handled per frame in a tiny child so each segment dissolves in over 1 s
  return <FadeIn seg={seg}>{children}</FadeIn>;
};
import { useCurrentFrame } from "remotion";
const FadeIn: React.FC<{ seg: number; children: React.ReactNode }> = ({ children }) => {
  const f = useCurrentFrame();
  return <AbsoluteFill style={{ opacity: clamp01(f / FPS) }}>{children}</AbsoluteFill>;
};

/** Film grain + warm vignette over everything, so no frame is ever a flat digital field. */
export const Grain: React.FC<{ t: number; strength?: number }> = ({ t, strength = 0.06 }) => {
  const seed = Math.floor(t * 24) % 7;
  return (
    <AbsoluteFill style={{ pointerEvents: "none", mixBlendMode: "overlay", opacity: strength }}>
      <svg width={W} height={H}><filter id={"g" + seed}><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" seed={seed} /></filter>
        <rect width={W} height={H} filter={`url(#g${seed})`} /></svg>
    </AbsoluteFill>
  );
};

/** The signature transition: a gold darning thread runs a seam across frame; the next scene is revealed on its far side. */
export type Dir = "ltr" | "rtl" | "ttb" | "diag";
export const seamPos = (p: number) => lerp(-0.08, 1.08, ez(clamp01(p)));
export const GoldReveal: React.FC<{ p: number; dir: Dir; children: React.ReactNode }> = ({ p, dir, children }) => {
  if (p >= 1) return <AbsoluteFill>{children}</AbsoluteFill>;
  if (p <= 0) return null;
  const s = seamPos(p), pts: string[] = [];
  const N = 40;
  if (dir === "ttb") {
    for (let i = 0; i <= N; i++) { const x = (i / N) * W; pts.push(`${x}px ${s * H + 22 * Math.sin(x / 110)}px`); }
    pts.push(`${W}px 0px`, `0px 0px`);
  } else {
    for (let i = 0; i <= N; i++) {
      const y = (i / N) * H; const tilt = dir === "diag" ? (y / H - 0.5) * 260 : 0;
      const x = (dir === "rtl" ? (1 - s) * W : s * W) + tilt + 22 * Math.sin(y / 100);
      pts.push(`${x}px ${y}px`);
    }
    pts.push(dir === "rtl" ? `${W}px ${H}px` : `0px ${H}px`, dir === "rtl" ? `${W}px 0px` : `0px 0px`);
  }
  return <AbsoluteFill style={{ clipPath: `polygon(${pts.join(",")})` }}>{children}</AbsoluteFill>;
};
export const GoldThread: React.FC<{ p: number; dir: Dir }> = ({ p, dir }) => {
  if (p <= 0 || p >= 1.15) return null;
  const s = seamPos(p), o = 1 - ramp(p, 0.95, 1.15);
  let d = "", stitches: React.ReactNode[] = [];
  const N = 60;
  for (let i = 0; i <= N; i++) {
    let x: number, y: number;
    if (dir === "ttb") { x = (i / N) * W; y = s * H + 22 * Math.sin(x / 110); }
    else { y = (i / N) * H; const tilt = dir === "diag" ? (y / H - 0.5) * 260 : 0; x = (dir === "rtl" ? (1 - s) * W : s * W) + tilt + 22 * Math.sin(y / 100); }
    d += (i ? " L" : "M") + x.toFixed(1) + " " + y.toFixed(1);
    if (i % 4 === 2) stitches.push(dir === "ttb"
      ? <line key={i} x1={x - 9} y1={y - 16} x2={x + 9} y2={y + 16} stroke="#fff3c4" strokeWidth={3} strokeLinecap="round" opacity={0.8} />
      : <line key={i} x1={x - 16} y1={y - 9} x2={x + 16} y2={y + 9} stroke="#fff3c4" strokeWidth={3} strokeLinecap="round" opacity={0.8} />);
  }
  return (
    <AbsoluteFill style={{ opacity: o, pointerEvents: "none" }}>
      <svg width={W} height={H} style={{ overflow: "visible" }}>
        <path d={d} stroke={C.gold} strokeWidth={16} fill="none" opacity={0.25} style={{ filter: "blur(8px)" }} />
        <path d={d} stroke="#b98a12" strokeWidth={7} fill="none" strokeLinecap="round" />
        <path d={d} stroke={C.gold} strokeWidth={4.5} fill="none" strokeDasharray="22 10" strokeLinecap="round" />
        {stitches}
      </svg>
    </AbsoluteFill>
  );
};

/** A knitted square drawn in code: rows of V stitches. Used for the 25 pre-registered nights. */
export const Knit: React.FC<{ w: number; h: number; base: string; dark: string; id: string; ladder?: number; style?: React.CSSProperties }> = ({ w, h, base, dark, id, ladder = 0, style }) => {
  const sx = 14, sy = 12;
  return (
    <svg width={w} height={h} style={style}>
      <defs>
        <pattern id={"k" + id} width={sx} height={sy} patternUnits="userSpaceOnUse">
          <rect width={sx} height={sy} fill={base} />
          <path d={`M1 1 Q${sx * 0.25} ${sy * 0.9} ${sx / 2} ${sy - 1} M${sx - 1} 1 Q${sx * 0.75} ${sy * 0.9} ${sx / 2} ${sy - 1}`} stroke={dark} strokeWidth={2.4} fill="none" strokeLinecap="round" />
          <path d={`M3 1.5 Q${sx * 0.3} ${sy * 0.7} ${sx / 2 - 1} ${sy - 3}`} stroke="rgba(255,255,255,.25)" strokeWidth={1.2} fill="none" />
        </pattern>
      </defs>
      <rect width={w} height={h} rx={8} fill={`url(#k${id})`} />
      {ladder > 0 && (
        <g>{Array.from({ length: Math.floor((h - 8) / sy) }).map((_, i) => i / Math.floor((h - 8) / sy) < ladder &&
          <line key={i} x1={w / 2 - 9} x2={w / 2 + 9} y1={6 + i * sy} y2={6 + i * sy} stroke="rgba(30,10,14,.85)" strokeWidth={2} />)}
          <rect x={w / 2 - 11} y={2} width={22} height={(h - 4) * ladder} fill="rgba(20,8,10,.55)" rx={3} /></g>)}
      <rect width={w} height={h} rx={8} fill="none" stroke="rgba(0,0,0,.35)" strokeWidth={2} />
    </svg>
  );
};

export const Wordmark: React.FC<{ p: number; size?: number; color?: string }> = ({ p, size = 112, color = C.cream }) => {
  const txt = "LAST GOOD MACHINE";
  return (
    <div style={{ fontFamily: pixel, fontSize: size, color, letterSpacing: size * 0.04, whiteSpace: "nowrap", textShadow: "0 6px 30px rgba(0,0,0,.5)" }}>
      {txt.split("").map((ch, i) => {
        const q = clamp01(p * (txt.length + 4) - i);
        return <span key={i} style={{ opacity: q, display: "inline-block", transform: `translateY(${(1 - q) * 18}px)`, color: q < 1 ? C.gold : color }}>{ch === " " ? "\u00a0" : ch}</span>;
      })}
    </div>
  );
};

/** A terminal card holding the real `lgm guard refresh` fields (examples/box-guard-switch/refresh.json). */
export const TermCard: React.FC<{ lines: [string, string][]; title: string; p: number; hl?: number[] }> = ({ lines, title, p, hl = [] }) => (
  <div style={{ width: 860, borderRadius: 18, background: "rgba(14,12,18,.94)", boxShadow: "0 30px 80px rgba(0,0,0,.6), 0 0 0 1.5px rgba(255,210,63,.4)", overflow: "hidden",
    opacity: ramp(p, 0, 0.3), transform: `translateX(${(1 - ez(clamp01(p))) * 60}px)` }}>
    <div style={{ padding: "14px 24px", background: "rgba(255,255,255,.06)", fontFamily: mono, fontSize: 26, color: "#e9dfcf", display: "flex", gap: 12, alignItems: "center" }}>
      <span style={{ width: 14, height: 14, borderRadius: 7, background: C.red }} /><span style={{ width: 14, height: 14, borderRadius: 7, background: C.gold }} /><span style={{ width: 14, height: 14, borderRadius: 7, background: C.green }} />
      <span style={{ marginLeft: 10 }}>{title}</span>
    </div>
    <div style={{ padding: "18px 28px 24px", fontFamily: mono, fontSize: 28, lineHeight: 1.55, color: "#efe6d6" }}>
      {lines.map(([k, v], i) => (
        <div key={i} style={{ opacity: ramp(p, 0.15 + i * 0.08, 0.35 + i * 0.08), whiteSpace: "pre-wrap" }}>
          <span style={{ color: "#9d8f86" }}>{k}</span> <span style={{ color: hl.includes(i) ? C.gold : "#efe6d6", fontWeight: hl.includes(i) ? 500 : 400 }}>{v}</span>
        </div>
      ))}
    </div>
  </div>
);

export const Kicker: React.FC<{ text: string; t: number; a: number; gold?: boolean; size?: number }> = ({ text, t, a, gold, size = 64 }) => {
  const q = ramp(t, a, a + 0.45);
  return (
    <div style={{ fontFamily: inter, fontWeight: 700, fontSize: size, letterSpacing: -0.5, color: gold ? C.gold : C.cream, opacity: q,
      transform: `translateY(${(1 - q) * 26}px)`, textShadow: "0 4px 24px rgba(0,0,0,.6)", clipPath: `inset(0 ${(1 - q) * 100}% 0 0)` }}>{text}</div>
  );
};
