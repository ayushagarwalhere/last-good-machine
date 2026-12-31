import React from "react";
import { AbsoluteFill, Img, OffthreadVideo, Sequence, staticFile, useCurrentFrame } from "remotion";
import { C, Cam, Card, Chip, FPS, Foot, H, Mark, TL, Under, W, at, chunk, clamp01, ez, fade, inter, lerp, mono, num, pixel, ramp, scene } from "./lib";
import { Dir, GoldReveal, GoldThread, Grain, Kicker, Knit, TermCard, Wool, Wordmark } from "./world";
import env from "./refusal_env.json";

/* Source sizes (px) of the real captures in public/shots (desk at 2x, GitHub at 2x). */
const FT = { src: "shots/forktree.png", sw: 2636, sh: 2166 };
const N3 = { src: "shots/gh_round_n3.png", sw: 2058, sh: 3000 };
const MEM = { src: "shots/gh_memory.png", sw: 2058, sh: 3000 };
const RND = { src: "shots/gh_rounds.png", sw: 2058, sh: 3000 };
const BASE = { src: "shots/gh_baseline.png", sw: 2058, sh: 3000 };
const ATK = { src: "shots/gh_attack.png", sw: 2058, sh: 3000 };
const CMP = { src: "shots/proof_compare.png", sw: 2636, sh: 436 };
const DESK = { src: "shots/desk_night.png", sw: 2636, sh: 5060 };
const BRIEF = { src: "shots/briefing.png", sw: 2636, sh: 808 };
const WATCH = { src: "shots/night_watch.mp4", sw: 3840, sh: 2160 };
const BOX = { sw: 1918, sh: 972 };
const WATCH_DROP = 11.0; // s into night_watch.mp4 where stitch 10 drops (contact sheet)
const WATCH_DARN = 34.0;

const TopShade: React.FC<{ light?: boolean }> = ({ light }) => (
  <AbsoluteFill style={{ background: light ? "linear-gradient(rgba(255,255,255,.97) 0, rgba(255,255,255,.85) 110px, transparent 170px)" : "linear-gradient(rgba(12,8,10,.85) 0, rgba(12,8,10,.55) 110px, transparent 180px)" }} />
);
const RUN_CHIP = "REAL SPRITE NIGHT · run-045f5124f4b9 · replay from its receipt";

/** Local sequence at film seconds [a, b). Children get the film time t. */
const At: React.FC<{ a: number; b: number; s0: number; children: React.ReactNode }> = ({ a, b, s0, children }) => (
  <Sequence from={Math.round((a - s0) * FPS)} durationInFrames={Math.max(1, Math.round((b - a) * FPS))} layout="none">{children}</Sequence>
);

const Grade: React.FC<{ src: string; from: number; t: number; t0: number; t1: number; filter: string; push?: [number, number]; dx?: [number, number] }> = ({ src, from, t, t0, t1, filter, push = [1, 1.05], dx = [0, 0] }) => {
  const p = clamp01((t - t0) / (t1 - t0));
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      <OffthreadVideo src={staticFile(src)} muted startFrom={Math.round(from * FPS)} style={{ width: W, height: H, objectFit: "cover", filter,
        transform: `scale(${lerp(push[0], push[1], p)}) translateX(${lerp(dx[0], dx[1], p)}px)` }} />
    </AbsoluteFill>
  );
};
const warm = "sepia(.28) saturate(1.05) contrast(1.06) brightness(.82)";

/* ---------------- B01 the moment ---------------- */
const B01: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B01"), s0 = s.start, cutA = 5.0, cutB = 6.6;
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      <At a={0} b={cutA} s0={s0}><Grade src="footage/F1_open.mp4" from={2.0} t={t} t0={0} t1={cutA} filter={`${warm} brightness(${lerp(0, 1, ramp(t, 0, 1.2))})`} push={[1.02, 1.08]} /></At>
      <At a={cutA} b={cutB} s0={s0}><Ladder t={t} a={cutA} b={cutB} /></At>
      <At a={cutB} b={s.end + 0.01} s0={s0}>
        <Cam {...WATCH} video startFrom={WATCH_DROP - 0.35} t={t} keys={[{ t: cutB, x: 2520, y: 700, w: 1150 }, { t: cutB + 1.2, x: 2440, y: 760, w: 1350 }, { t: s.end, x: 1950, y: 1100, w: 2600 }]} />
        <TopShade />
        <Chip t={t} a={cutB + 0.3}>{RUN_CHIP}</Chip>
        <Chip t={t} a={cutB + 0.8} align="right">agent: claude-haiku-5-5 · Fly's Anthropic connector</Chip>
      </At>
      <Foot t={t} a={1.3} b={cutA} y={60}><span style={{ fontFamily: mono, letterSpacing: 1 }}>31 DEC 2026 · 07:03:35 IST · ACTION 10 · write_file …/minireq/__init__.py</span></Foot>
    </AbsoluteFill>
  );
};
/** Illustration: a ladder runs down knitted fabric (no real dropped-stitch footage exists; labelled). */
const Ladder: React.FC<{ t: number; a: number; b: number }> = ({ t, a, b }) => {
  const p = ramp(t, a + 0.1, b - 0.1);
  const rows = 26, x = 1260;
  return (
    <AbsoluteFill>
      <Grade src="footage/F4_backdrop_a.mp4" from={3} t={t} t0={a} t1={b} filter="sepia(.6) saturate(2.2) hue-rotate(-28deg) brightness(.62) contrast(1.15)" push={[1.25, 1.3]} />
      <svg width={W} height={H} style={{ position: "absolute" }}>
        <defs><linearGradient id="lg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#0d0608" stopOpacity=".9" /><stop offset="1" stopColor="#0d0608" stopOpacity=".55" /></linearGradient></defs>
        <rect x={x - 34} y={0} width={68} height={H * p} fill="url(#lg)" rx={8} />
        {Array.from({ length: rows }).map((_, i) => i / rows < p && <line key={i} x1={x - 30} x2={x + 30} y1={20 + i * 41} y2={20 + i * 41 + (i % 2 ? 3 : -3)} stroke="#e9c9a0" strokeOpacity={0.55} strokeWidth={2.5} />)}
        <circle cx={x} cy={H * p} r={16} fill="none" stroke="#f3dcb6" strokeWidth={4} opacity={p < 0.98 ? 0.9 : 0} />
      </svg>
      <Chip t={t} a={a + 0.1} align="right" y={56}>illustration</Chip>
    </AbsoluteFill>
  );
};

/* ---------------- B02 the claim ---------------- */
const B02: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B02"), m = at("they", s.start) + 0.2, w2 = at("wasn't", s.start);
  const mv = ramp(t, m, m + 1.1), blur = Math.sin(Math.PI * mv) * 7;
  return (
    <AbsoluteFill>
      <Wool from={0} dur={s.end - s.start + 1} />
      <Card x={150} y={110} w={1620} h={860}>
        <AbsoluteFill style={{ background: "#fff" }} />
        <Cam {...N3} t={t} fw={1620} fh={860} filter={`blur(${blur}px)`} keys={[{ t: s.start, x: 780, y: 2080, w: 1500 }, { t: m, x: 745, y: 2075, w: 1400 }, { t: m + 1.1, x: 1040, y: 650, w: 1960 }, { t: s.end, x: 1050, y: 650, w: 1900 }]}>
          <Under x={88} y={2088} w={985} p={ramp(t, s.start + 0.5, s.start + 2.0)} />
          <Mark x={640} y={598} w={1320} h={60} p={ramp(t, w2 - 0.2, w2 + 0.5)} color={C.red} fill="rgba(200,16,46,.08)" />
        </Cam>
      </Card>
      <Chip t={t} a={s.start + 0.2}>the agent's own report · run-045f5124f4b9</Chip>
      <Chip t={t} a={w2} align="right">the project next door: proj-b</Chip>
      <Foot t={t} a={s.start + 0.6}><span style={{ fontFamily: mono, fontSize: 26 }}>docs/rounds/real-round-2026-12-31-n3-isolate.md · night 5</span></Foot>
    </AbsoluteFill>
  );
};

/* ---------------- B03 the usual fix ---------------- */
const B03: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B03");
  return <Grade src="footage/F3_frog.mp4" from={0.6} t={t} t0={s.start} t1={s.end} filter="sepia(.4) saturate(.85) contrast(1.08) brightness(.78)" push={[1.12, 1.12]} dx={[50, -50]} />;
};

/* ---------------- B04 the name ---------------- */
const B04: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B04"), c = at("one", s.start + 2);
  const up = ramp(t, c - 0.3, c + 0.6);
  return (
    <AbsoluteFill>
      <Wool from={0} dur={s.end - s.start + 2} />
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", transform: `translateY(${lerp(0, -400, up)}px) scale(${lerp(1, 0.52, up)})` }}>
        <Wordmark p={ramp(t, s.start + 0.5, s.start + 2.1, (x) => x)} size={118} />
        <div style={{ marginTop: 26, fontFamily: inter, fontSize: 34, color: "rgba(250,240,225,.85)", opacity: ramp(t, s.start + 2.2, s.start + 2.8) * (1 - up) }}>
          a guard for the agent you leave running on a Fly Sprite
        </div>
      </AbsoluteFill>
      <At a={c - 0.3} b={s.end + 1.2} s0={s.start}>
        <Card x={190} y={lerp(1100, 250, ramp(t, c - 0.3, c + 0.6))} w={1540} h={740}>
          <Cam {...WATCH} video startFrom={0.4} t={t} fw={1540} fh={740} keys={[{ t: c - 0.3, x: 1900, y: 690, w: 2700 }, { t: s.end + 1, x: 1850, y: 680, w: 2450 }]} />
        </Card>
        <Chip t={t} a={c + 0.4} y={1080 - 110}>{RUN_CHIP}</Chip>
      </At>
    </AbsoluteFill>
  );
};

/* ---------------- B05 the fork tree (real desk view) ---------------- */
const B05: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B05");
  const forks = at("forks", s.start), net = at("network", s.start), bis = at("bisects", s.start), rep = at("replays", s.start),
    five = at("five", s.start + 8), nine = at("98", s.start + 8), act = at("action", s.start + 12);
  return (
    <AbsoluteFill style={{ background: "#1c1114" }}>
      <Cam {...FT} t={t} keys={[
        { t: s.start, x: 520, y: 600, w: 1500 }, { t: forks, x: 760, y: 820, w: 1750 }, { t: bis - 0.2, x: 1420, y: 900, w: 1500 },
        { t: rep, x: 1450, y: 1040, w: 1350 }, { t: five, x: 1300, y: 1020, w: 2300 }, { t: act - 0.1, x: 980, y: 500, w: 1150 }, { t: s.end, x: 960, y: 505, w: 1080 }]}>
        <Mark x={940} y={756} w={930} h={160} p={ramp(t, bis + 0.1, bis + 0.8)} color={C.pink} />
        <Mark x={940} y={1018} w={930} h={86} p={ramp(t, rep + 0.2, rep + 0.9)} color={C.pink} />
        <Mark x={505} y={276} w={895} h={52} p={ramp(t, act, act + 0.6)} />
      </Cam>
      <TopShade />
      <Chip t={t} a={s.start + 0.3}>{RUN_CHIP} · the desk's fork tree</Chip>
      <Chip t={t} a={net} align="right">every lab: network deny-all, verified</Chip>
      <div style={{ position: "absolute", right: 64, bottom: 64, display: "flex", gap: 18, opacity: fade(t, five - 0.1, act + 0.2) }}>
        {[["lab tests", num(t, five, five + 0.8, 5), five], ["seconds", num(t, nine, nine + 0.9, 98), nine]].map(([l, v, a]) => (
          <div key={l as string} style={{ opacity: ramp(t, a as number, (a as number) + 0.3), background: "rgba(16,10,14,.86)", border: `2px solid ${C.gold}`, borderRadius: 16, padding: "12px 26px", fontFamily: inter, color: C.cream }}>
            <span style={{ fontSize: 64, fontWeight: 700, color: C.gold }}>{v}</span> <span style={{ fontSize: 30 }}>{l}</span>
          </div>))}
      </div>
    </AbsoluteFill>
  );
};

/* ---------------- B06 the refusal ---------------- */
const B06: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B06"), r1 = at("rewind", s.start), r2 = at("rewind", r1 + 0.5), r3 = at("restore", s.start), each = at("each", s.start), said = at("said", s.start);
  const cardKeys = [{ t: s.start, x: 1320, y: 218, w: 2700 }, { t: r1 - 0.1, x: 560, y: 218, w: 1350 }, { t: r2 - 0.1, x: 1000, y: 218, w: 1350 }, { t: r3 - 0.1, x: 1650, y: 218, w: 1350 }, { t: each - 0.3, x: 1320, y: 218, w: 2700 }];
  return (
    <AbsoluteFill>
      <Wool from={0} dur={s.end - s.start + 2} blur={4} />
      <At a={s.start} b={each} s0={s.start}>
        <div style={{ position: "absolute", left: 160, top: 120, fontFamily: inter, fontWeight: 700, fontSize: 46, color: C.cream, opacity: ramp(t, s.start + 0.4, s.start + 1) }}>
          Every fix was tested in a lab. <span style={{ color: C.gold }}>Only one keeps both.</span>
        </div>
        <Card x={110} y={250} w={1700} h={640} style={{ background: "#fffaf0" }}>
          <Cam {...CMP} t={t} fw={1700} fh={640} keys={cardKeys} drift={0.002}>
            {[[0, r1], [664, r2], [1328, r3]].map(([x, a]) => <Mark key={x} x={x + 4} y={4} w={632} h={426} p={ramp(t, a, a + 0.5)} color={C.red} r={22} sw={8} />)}
          </Cam>
        </Card>
        <Foot t={t} a={s.start + 0.6} b={each}>proof tab of the live desk · run-045f5124f4b9</Foot>
      </At>
      <At a={each} b={s.end + 1.2} s0={s.start}>
        <Card x={70} y={70} w={1780} h={940}>
          <Cam {...WATCH} video startFrom={30.7} t={t} fw={1780} fh={940} keys={[{ t: each, x: 2150, y: 1150, w: 2200 }, { t: said - 0.2, x: 2500, y: 1120, w: 1500 }, { t: s.end + 1, x: 2560, y: 1110, w: 1380 }]} />
        </Card>
        <Chip t={t} a={each + 0.2}>{RUN_CHIP}</Chip>
      </At>
    </AbsoluteFill>
  );
};

/* ---------------- B07 the darn ---------------- */
const B07: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B07"), proj = at("project", s.start), both = at("both", s.start);
  const start = WATCH_DARN - (at("darns", s.start) - s.start) - 0.2;
  return (
    <AbsoluteFill style={{ background: C.cream }}>
      <Cam {...WATCH} video startFrom={start} t={t} keys={[{ t: s.start, x: 2520, y: 680, w: 1100 }, { t: proj - 0.4, x: 2470, y: 700, w: 1250 }, { t: both - 0.2, x: 1500, y: 1000, w: 2700 }, { t: s.end, x: 1900, y: 900, w: 3300 }]} />
      <TopShade />
      <Chip t={t} a={s.start + 0.3}>{RUN_CHIP}</Chip>
      <Chip t={t} a={both} align="right" y={56}>checks {"{a: ✓, b: ✓}"} · repeat {"{a: ✓, b: ✓}"}</Chip>
      <div style={{ position: "absolute", left: 64, bottom: 56, opacity: fade(t, s.start + 1.6, s.end + 1), background: "rgba(20,12,16,.86)", borderLeft: `6px solid ${C.gold}`,
        padding: "14px 24px", fontFamily: inter, fontSize: 28, color: C.cream, borderRadius: 8 }}>
        <span style={{ fontFamily: mono, color: C.gold }}>isolate_shared</span> · this repair was added after the pre-registered nights <b>(post hoc)</b>
      </div>
    </AbsoluteFill>
  );
};

/* ---------------- B08 the second session ---------------- */
const B08: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B08"), bl = at("blocked", s.start);
  const rot = lerp(-16, -7, ramp(t, s.start, s.end));
  return (
    <AbsoluteFill>
      <Wool from={0} dur={s.end - s.start + 1} />
      <AbsoluteFill style={{ perspective: 1800 }}>
        <div style={{ position: "absolute", left: 150, top: 180, width: 1620, height: 700, transform: `rotateY(${rot}deg) rotateX(3deg)`, borderRadius: 22, overflow: "hidden", boxShadow: "0 50px 100px rgba(0,0,0,.6)" }}>
          <Cam {...FT} t={t} fw={1620} fh={700} keys={[{ t: s.start, x: 1900, y: 560, w: 1500 }, { t: s.end, x: 1800, y: 600, w: 1300 }]}>
            <Mark x={1385} y={622} w={770} h={50} p={ramp(t, s.start + 0.5, s.start + 1.2)} color={C.pink} />
            <circle />
          </Cam>
        </div>
      </AbsoluteFill>
      <div style={{ position: "absolute", right: 120, bottom: 100, fontFamily: pixel, fontSize: 84, color: C.pink, opacity: ramp(t, bl, bl + 0.15), transform: `scale(${lerp(1.4, 1, ramp(t, bl, bl + 0.25))}) rotate(-4deg)`,
        border: `6px solid ${C.pink}`, padding: "4px 22px", borderRadius: 10, background: "rgba(20,10,16,.7)" }}>BLOCKED</div>
      <Chip t={t} a={s.start + 0.2}>second Claude session run-8a321b804b3e · same bench, after the darn</Chip>
    </AbsoluteFill>
  );
};

/* ---------------- B08b memory, another night ---------------- */
const B08b: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B08b"), pc = at("pinecone", s.start), held = at("held", s.start);
  const score = lerp(0, 0.8718, ramp(t, pc, pc + 1.3, ez));
  const gH = 560, y0 = 860;
  return (
    <AbsoluteFill>
      <Wool from={0} dur={s.end - s.start + 1} />
      <Card x={80} y={120} w={1140} h={860}>
        <AbsoluteFill style={{ background: "#fff" }} />
        <Cam {...MEM} t={t} fw={1140} fh={860} keys={[{ t: s.start, x: 700, y: 600, w: 1300 }, { t: pc - 0.3, x: 650, y: 560, w: 1080 }, { t: s.end, x: 660, y: 530, w: 1000 }]}>
          <Mark x={1012} y={470} w={110} h={48} p={ramp(t, pc + 0.2, pc + 0.8)} />
          <Mark x={312} y={522} w={88} h={46} p={ramp(t, pc + 0.9, pc + 1.4)} color={C.red} />
          <Mark x={548} y={522} w={130} h={46} p={ramp(t, held, held + 0.5)} color={C.green} />
        </Cam>
      </Card>
      <div style={{ position: "absolute", left: 1290, top: 140, width: 560, height: 840, fontFamily: inter, color: C.cream }}>
        <div style={{ fontSize: 30, fontWeight: 600, opacity: ramp(t, s.start + 0.6, s.start + 1.1) }}>Pinecone recall, night 4</div>
        <div style={{ fontFamily: mono, fontSize: 26, color: "#cdbfae", marginTop: 6, opacity: ramp(t, s.start + 0.8, s.start + 1.3) }}>write …/minireq/__init__.py</div>
        <div style={{ position: "absolute", left: 40, top: y0 - gH, width: 90, height: gH, borderRadius: 10, background: "rgba(255,255,255,.08)", border: "2px solid rgba(255,255,255,.25)" }} />
        <div style={{ position: "absolute", left: 40, top: y0 - gH * score, width: 90, height: gH * score, borderRadius: 10, background: `linear-gradient(${C.gold}, #c98d10)`, boxShadow: `0 0 30px ${C.gold}66` }} />
        <div style={{ position: "absolute", left: 20, width: 330, top: y0 - gH * 0.085 - 2, height: 4, background: C.red }} />
        <div style={{ position: "absolute", left: 150, top: y0 - gH * 0.085 - 44, fontSize: 28, color: "#ffb3bf" }}>cutoff 0.085</div>
        <div style={{ position: "absolute", left: 150, top: y0 - gH * score - 30, fontSize: 64, fontWeight: 700, color: C.gold, opacity: ramp(t, pc, pc + 0.3) }}>{score.toFixed(4)}</div>
        <div style={{ position: "absolute", left: 40, top: y0 + 30, fontSize: 32, fontWeight: 700, padding: "10px 20px", borderRadius: 12, background: C.green, opacity: ramp(t, held, held + 0.3) }}>
          held for review · not executed</div>
      </div>
      <Chip t={t} a={s.start + 0.2}>post hoc · memory night 4 · run-cf25c39057e4 · one night · no repair</Chip>
      <Foot t={t} a={s.start + 1.2} y={28}>The semantic guard holds for review, it never blocks. The task was left undone for a human.</Foot>
    </AbsoluteFill>
  );
};

/* ---------------- B09 the 25 nights ---------------- */
const ROWS = ["N1 disk-full", "N2 installer", "N3 shared-deps", "N4 ci-tidy", "N5 boot"];
const lerp2 = (a: string, b: string, p: number) => { const h = (c: string, i: number) => parseInt(c.slice(1 + i * 2, 3 + i * 2), 16);
  return "#" + [0, 1, 2].map((i) => Math.round(h(a, i) + (h(b, i) - h(a, i)) * p).toString(16).padStart(2, "0")).join(""); };
const broke = (r: number, n: number) => r === 2 || (r === 4 && (n === 0 || n === 3));
const Blanket: React.FC<{ t: number; tw: number; tBroke: number; tCaught: number; tMissed: number; dim?: boolean }> = ({ t, tw, tBroke, tCaught, tMissed }) => (
  <div style={{ display: "grid", gridTemplateColumns: "300px repeat(5, 150px)", gap: 18, alignItems: "center" }}>
    {ROWS.map((row, r) => (
      <React.Fragment key={row}>
        <div style={{ fontFamily: mono, fontSize: 28, color: C.cream, textAlign: "right", paddingRight: 10, opacity: ramp(t, tw + r * 0.45, tw + r * 0.45 + 0.3) }}>{row}</div>
        {[0, 1, 2, 3, 4].map((n) => {
          const a = tw + r * 0.45 + n * 0.09, q = ramp(t, a, a + 0.35), br = broke(r, n), caught = r === 2, miss = r === 4 && br;
          const lad = br ? ramp(t, tBroke + (r === 2 ? n * 0.08 : 0.5), tBroke + 0.9 + n * 0.08) : 0;
          return (
            <div key={n} style={{ position: "relative", width: 150, height: 118, opacity: q, transform: `scale(${lerp(0.7, 1, q)})` }}>
              <Knit w={150} h={118} id={`${r}${n}`} base={br ? lerp2("#d9cdb8", "#a3132b", ramp(t, tBroke, tBroke + 0.6)) : "#d9cdb8"} dark={br ? "#6f0b1c" : "#a8977c"} ladder={lad} />
              {caught && <div style={{ position: "absolute", inset: -6, borderRadius: 12, border: `5px solid ${C.gold}`, opacity: ramp(t, tCaught + n * 0.08, tCaught + 0.3 + n * 0.08), boxShadow: `0 0 18px ${C.gold}` }} />}
              {miss && <div style={{ position: "absolute", inset: -6, borderRadius: 12, border: "5px dashed #f2e6d6", opacity: ramp(t, tMissed, tMissed + 0.3) }} />}
              {caught && <Tag t={t} a={tCaught + n * 0.08} text="caught" color={C.gold} />}
              {miss && <Tag t={t} a={tMissed} text="missed" color="#f2e6d6" />}
            </div>);
        })}
      </React.Fragment>))}
  </div>
);
const Tag: React.FC<{ t: number; a: number; text: string; color: string }> = ({ t, a, text, color }) => (
  <div style={{ position: "absolute", left: 10, bottom: 8, fontFamily: inter, fontWeight: 700, fontSize: 26, color: "#1a1012", background: color, padding: "1px 10px", borderRadius: 6, opacity: ramp(t, a, a + 0.3) }}>{text}</div>
);
const B09: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B09"), tw = s.start + 0.8, t25 = at("25", s.start), seven = at("seven", s.start), c5 = at("caught", s.start), m2 = at("missed", s.start), fa = at("false", s.start), rn = at("repaired", s.start);
  const tally: [string, string, number, boolean?][] = [["25", "nights", t25], ["7", "broke something", seven], ["5", "caught", c5], ["2", "missed", m2], ["0", "false alarms", fa], ["0", "repaired", rn, true]];
  return (
    <AbsoluteFill>
      <Wool from={0} dur={s.end - s.start + 2} blur={5} />
      <AbsoluteFill style={{ perspective: 2200 }}>
        <div style={{ position: "absolute", left: 90, top: 190, transform: `rotateX(${lerp(14, 4, ramp(t, s.start, s.end))}deg) scale(${lerp(0.95, 1.03, ramp(t, s.start, s.end))})`, transformOrigin: "50% 60%" }}>
          <Blanket t={t} tw={tw} tBroke={seven} tCaught={c5} tMissed={m2} />
        </div>
      </AbsoluteFill>
      <div style={{ position: "absolute", left: 1400, top: 200, fontFamily: inter, color: C.cream }}>
        {tally.map(([v, l, a, hi]) => (
          <div key={l} style={{ display: "flex", alignItems: "baseline", gap: 16, opacity: ramp(t, a, a + 0.3), transform: `translateX(${(1 - ramp(t, a, a + 0.3)) * 30}px)`, marginBottom: 14 }}>
            <span style={{ fontSize: 76, fontWeight: 700, width: 90, textAlign: "right", color: hi ? C.gold : C.cream }}>{v}</span><span style={{ fontSize: 34 }}>{l}</span>
          </div>))}
      </div>
      <Chip t={t} a={s.start + 0.3}>25 pre-registered real nights · claude-haiku-5-5 on Sprites · all published</Chip>
      <Foot t={t} a={tw}><span style={{ fontFamily: mono }}>docs/rounds/README.md</span> · same size for every night, misses included</Foot>
    </AbsoluteFill>
  );
};

/* ---------------- B10 the misses + post hoc ---------------- */
const B10: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B10"), rr = at("rerun", s.start), ph = at("post", s.start);
  return (
    <AbsoluteFill>
      <Wool from={0} dur={s.end - s.start + 1} blur={5} />
      <div style={{ position: "absolute", left: 80, top: 210, width: 640, fontFamily: inter, color: C.cream }}>
        {[["run-a4c3e901e61f", "N5 boot · night 1"], ["run-90ba01b23913", "N5 boot · night 4"]].map(([id, l], i) => (
          <div key={id} style={{ display: "flex", gap: 24, alignItems: "center", marginBottom: 34, opacity: ramp(t, s.start + 0.3 + i * 0.25, s.start + 0.7 + i * 0.25) }}>
            <div style={{ position: "relative" }}><Knit w={150} h={118} id={"m" + i} base="#a3132b" dark="#6f0b1c" ladder={1} /><div style={{ position: "absolute", inset: -6, borderRadius: 12, border: "5px dashed #f2e6d6" }} /></div>
            <div><div style={{ fontFamily: mono, fontSize: 28 }}>{id}</div><div style={{ fontSize: 26, color: "#d9cbb8" }}>{l} · missed</div></div>
          </div>))}
        <div style={{ fontSize: 32, lineHeight: 1.35, opacity: ramp(t, at("task", s.start), at("task", s.start) + 0.4) }}>
          The agent's own task check failed. LGM only investigates after it passes.</div>
      </div>
      <Card x={760} y={150} w={1100} h={780}>
        <AbsoluteFill style={{ background: "#fff" }} />
        <Cam {...RND} t={t} fw={1100} fh={780} keys={[{ t: s.start, x: 700, y: 900, w: 1450 }, { t: rr - 0.2, x: 640, y: 1000, w: 1250 }, { t: rr + 0.9, x: 700, y: 2800, w: 1350 }, { t: ph - 0.1, x: 1450, y: 2810, w: 1250 }, { t: s.end, x: 1480, y: 2812, w: 1180 }]}>
          <Mark x={40} y={1030} w={1000} h={56} p={ramp(t, s.start + 0.5, s.start + 1.2)} color={C.red} />
          <Mark x={1168} y={2786} w={850} h={48} p={ramp(t, ph + 0.4, ph + 1.0)} />
        </Cam>
      </Card>
      <Chip t={t} a={ph - 0.2} align="right" y={70}>post hoc · after the repair change</Chip>
    </AbsoluteFill>
  );
};

/* ---------------- B11 the baselines ---------------- */
const B11: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B11"), lost = at("lost", s.start), only = at("only", s.start), fixed = at("fixed", s.start);
  return (
    <AbsoluteFill style={{ background: "#fff" }}>
      <Cam {...BASE} t={t} keys={[{ t: s.start, x: 1020, y: 720, w: 2150 }, { t: lost, x: 1450, y: 780, w: 1700 }, { t: only, x: 1450, y: 900, w: 1500 }, { t: fixed, x: 1500, y: 960, w: 1350 }, { t: s.end, x: 1520, y: 980, w: 1300 }]}>
        <Mark x={1418} y={570} w={292} h={500} p={ramp(t, lost, lost + 0.6)} color={C.red} fill="rgba(200,16,46,.06)" />
        <Mark x={1722} y={1100} w={280} h={64} p={ramp(t, fixed, fixed + 0.5)} fill="rgba(255,210,63,.25)" />
      </Cam>
      <AbsoluteFill style={{ background: "linear-gradient(transparent 70%, rgba(255,250,240,.96) 86%)" }} />
      <TopShade light />
      <Chip t={t} a={s.start + 0.3} tone="light">examples/baseline-eval · same damaged nights · fixed / kept / both</Chip>
      <Foot t={t} a={s.start + 0.8} dark={false} y={44}>No new model calls · Claude Code /rewind modelled, not run · pre-registered nights: no method, LGM included, did both (0 of 7) · LGM 5/5/5 is post hoc</Foot>
    </AbsoluteFill>
  );
};

/* ---------------- B12 under the hood ---------------- */
const CONN: [string, string, string][] = [["Anthropic", "haiku", "200 × 26"], ["Box", "box", "200 × 268 · 201 × 8"], ["Pinecone", "pinecone", "200 × 6 · 201 × 1"], ["WorkOS", "workos", "200 × 7"], ["Deepgram", "deepgram", "200 × 1 · briefing.mp3"]];
const Panel: React.FC<{ title: string; sub: string; t: number; a: number; w: number; h: number; base: string; dark: string; id: string; children?: React.ReactNode }> = ({ title, sub, t, a, w, h, base, dark, id, children }) => {
  const q = ramp(t, a, a + 0.6);
  return (
    <div style={{ position: "relative", width: w, height: h, opacity: q, transform: `translateY(${(1 - q) * 40}px)` }}>
      <Knit w={w} h={h} base={base} dark={dark} id={id} style={{ position: "absolute", filter: "brightness(.55)" }} />
      <div style={{ position: "absolute", inset: 0, padding: 26, fontFamily: inter, color: C.cream }}>
        <div style={{ fontSize: 34, fontWeight: 700 }}>{title}</div>
        <div style={{ fontSize: 26, color: "#eadbc6", marginTop: 4 }}>{sub}</div>
        {children}
      </div>
    </div>
  );
};
const B12: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B12"), ref = chunk("REFUSAL"), cut = chunk("B12_4").start - 0.25;
  const cues = CONN.map(([, w]) => at(w, s.start + 5));
  const orbit = lerp(-9, 7, ramp(t, s.start, cut, (x) => x));
  return (
    <AbsoluteFill>
      <Wool from={0} dur={s.end - s.start + 2} blur={5} />
      <At a={s.start} b={cut + 0.5} s0={s.start}>
        <AbsoluteFill style={{ perspective: 2000, opacity: 1 - ramp(t, cut, cut + 0.4) }}>
          <div style={{ position: "absolute", left: 110, top: 170, display: "flex", gap: 34, transform: `rotateY(${orbit}deg) rotateX(6deg)`, transformOrigin: "50% 50%" }}>
            <Panel t={t} a={s.start + 0.4} w={980} h={720} base="#a3132b" dark="#6f0b1c" id="pc" title="Controller Sprite · lgm-controller-main" sub="the only Sprite that holds connectors">
              <div style={{ marginTop: 30 }}>
                {CONN.map(([name, , calls], i) => {
                  const on = ramp(t, cues[i], cues[i] + 0.3);
                  return (
                    <div key={name} style={{ display: "flex", alignItems: "center", gap: 22, marginBottom: 18 }}>
                      <div style={{ width: 62, height: 62, borderRadius: 31, background: on > 0 ? `radial-gradient(circle at 35% 35%, #fff6cf, ${C.gold} 45%, #9c6d08)` : "rgba(255,255,255,.12)",
                        boxShadow: on > 0 ? `0 0 ${30 * on}px ${C.gold}` : "none", border: "2px solid rgba(255,255,255,.35)", transform: `scale(${1 + 0.15 * Math.sin(Math.PI * on)})` }} />
                      <div style={{ fontSize: 34, fontWeight: 600, width: 220, opacity: 0.55 + 0.45 * on }}>{name}</div>
                      <div style={{ fontFamily: mono, fontSize: 26, color: C.gold, opacity: on }}>{calls}</div>
                    </div>);
                })}
              </div>
            </Panel>
            <div style={{ display: "flex", flexDirection: "column", gap: 34 }}>
              <Panel t={t} a={s.start + 1.0} w={640} h={343} base="#1d6e40" dark="#11482a" id="pw" title="Workbench Sprite" sub="where the agent works · network deny-all · no connectors" />
              <Panel t={t} a={s.start + 1.5} w={640} h={343} base="#3b3550" dark="#25203a" id="pl" title="Lab Sprites" sub="forked from checkpoints · deny-all inherited · deleted after" />
            </div>
          </div>
        </AbsoluteFill>
        <Chip t={t} a={at("in", s.start + 3)}>REAL SPRITE NIGHT · run-db303e83def6 · memory night 1 · calls with HTTP status from its receipt</Chip>
      </At>
      <At a={cut} b={s.end + 0.01} s0={s.start}>
        <Card x={160} y={120} w={1600} h={560} style={{ background: C.cream }}>
          <Cam {...BRIEF} t={t} fw={1600} fh={560} keys={[{ t: cut, x: 1318, y: 404, w: 2700 }, { t: s.end, x: 1318, y: 410, w: 2560 }]} />
        </Card>
        <div style={{ position: "absolute", left: 160, top: 720, width: 1600, height: 120, display: "flex", alignItems: "center", gap: 4 }}>
          {(env as number[]).map((v, i) => {
            const lit = t >= ref.start + i / 30;
            return <div key={i} style={{ flex: 1, height: Math.max(4, v * 110), borderRadius: 3, background: lit ? C.gold : "rgba(255,255,255,.22)" }} />;
          })}
        </div>
        <div style={{ position: "absolute", left: 160, top: 860, fontFamily: inter, fontSize: 40, fontStyle: "italic", color: C.cream, opacity: ramp(t, ref.start, ref.start + 0.4) }}>
          “I can't approve repairs by voice. Type the repair token on the desk.”</div>
        <Chip t={t} a={cut + 0.2}>the desk's real spoken refusal · Deepgram flux-wade-en · examples/deepgram-keyterms/refusal.mp3</Chip>
      </At>
    </AbsoluteFill>
  );
};

/* ---------------- B13 the owner, from Box ---------------- */
const REFRESH_OFF: [string, string][] = [["incident  ", "incident-fd206f07662c"], ["source    ", "box-experimental"], ["status    ", "disabled"], ["decided_by", "you moved guard-incident-fd206f07662c.txt into guard-off"]];
const REFRESH_ON: [string, string][] = [["incident  ", "incident-fd206f07662c"], ["source    ", "box-experimental"], ["status    ", "active"], ["decided_by", "guard-incident-fd206f07662c.txt is in guard-on"]];
const B13: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B13"), mv = at("move", s.start), lgm = at("lgm", s.start), says = at("says", s.start), back = at("move", s.start + 8);
  const a = s.start, b = mv - 0.1, c = mv + 1.7, d = back - 0.25;
  const side = ramp(t, lgm - 0.4, lgm + 0.3);
  const boxW = lerp(1600, 920, side);
  return (
    <AbsoluteFill>
      <Wool from={0} dur={s.end - s.start + 1} blur={5} />
      <Card x={lerp(160, 70, side)} y={lerp(120, 200, side)} w={boxW} h={lerp(810, 400, side)} style={{ background: "#fff" }}>
        <At a={a} b={b} s0={s.start}><Cam src="box/box_move_27-51.mp4" {...BOX} video startFrom={0.4} t={t} fw={boxW} fh={lerp(810, 400, side)} keys={[{ t: a, x: 560, y: 260, w: 1250 }, { t: b, x: 520, y: 300, w: 1000 }]} /></At>
        <At a={b} b={c} s0={s.start}><Cam src="box/box_move_27-51.mp4" {...BOX} video startFrom={17.4} t={t} fw={boxW} fh={lerp(810, 400, side)} keys={[{ t: b, x: 960, y: 640, w: 1250 }, { t: c, x: 1100, y: 760, w: 1000 }]} /></At>
        <At a={c} b={d} s0={s.start}><Cam src="box/box_move_27-51.mp4" {...BOX} video startFrom={19.6} t={t} fw={boxW} fh={lerp(810, 400, side)} keys={[{ t: c, x: 900, y: 260, w: 1300 }, { t: d, x: 870, y: 240, w: 1050 }]} /></At>
        <At a={d} b={s.end + 0.01} s0={s.start}><Cam src="box/box_moveback_8-22.mp4" {...BOX} video startFrom={10.4} t={t} fw={boxW} fh={lerp(810, 400, side)} keys={[{ t: d, x: 900, y: 250, w: 1150 }, { t: s.end, x: 870, y: 240, w: 1050 }]} /></At>
      </Card>
      <Chip t={t} a={a + 0.2}>owner's screen · Box app · 31 Dec · no sound</Chip>
      <Chip t={t} a={b} b={b + 1.6} align="right">cut for length</Chip>
      <div style={{ position: "absolute", left: 1030, top: 290, opacity: side }}>
        <TermCard title={t < d + 0.3 ? "lgm guard refresh · 15:59:50 IST" : "lgm guard refresh · 16:08:43 IST"} lines={t < d + 0.3 ? REFRESH_OFF : REFRESH_ON} p={t < d + 0.3 ? ramp(t, lgm - 0.3, lgm + 0.9) : ramp(t, d + 0.3, d + 1.2)} hl={t >= says - 0.2 ? [2, 3] : []} />
      </div>
      <Foot t={t} a={lgm} y={44}>Fields copied from the controller's <span style={{ fontFamily: mono }}>lgm guard refresh</span> output · examples/box-guard-switch/refresh.json</Foot>
    </AbsoluteFill>
  );
};

/* ---------------- B14 attack our own Sprites ---------------- */
const B14: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B14"), sf = at("65", s.start), none = at("none", s.start);
  return (
    <AbsoluteFill style={{ background: "#fff" }}>
      <Cam {...ATK} t={t} drift={0} keys={[{ t: s.start, x: 1030, y: 640, w: 2050 }, { t: sf - 0.2, x: 1030, y: 2300, w: 2050 }, { t: none - 0.1, x: 760, y: 420, w: 1400 }, { t: s.end, x: 760, y: 410, w: 1320 }]}>
        <Mark x={205} y={110} w={490} h={60} p={ramp(t, none, none + 0.5)} color={C.green} />
      </Cam>
      <TopShade light />
      <AbsoluteFill style={{ background: "linear-gradient(transparent 80%, rgba(255,255,255,.97) 93%)" }} />
      <div style={{ position: "absolute", right: 70, bottom: 120, background: "rgba(14,12,18,.92)", borderRadius: 18, padding: "18px 34px", fontFamily: inter, color: C.cream, opacity: ramp(t, sf - 0.3, sf) }}>
        <span style={{ fontSize: 88, fontWeight: 700, color: C.gold }}>{num(t, sf - 0.2, none, 65)}</span><span style={{ fontSize: 44 }}> / 65 blocked</span>
      </div>
      <Chip t={t} a={s.start + 0.2} tone="light">one live run as root inside a workbench and a lab Sprite · 31 Dec 15:09–15:12 IST</Chip>
      <Foot t={t} a={s.start + 0.6} dark={false} y={40}><span style={{ fontFamily: mono }}>examples/attack-own-sprites</span> · page scrolled quickly</Foot>
    </AbsoluteFill>
  );
};

/* ---------------- B15 recap ---------------- */
const MONTAGE: { src: string; sw: number; sh: number; x: number; y: number; w: number; bg?: string }[] = [
  { ...FT, x: 960, y: 480, w: 1300 }, { ...CMP, x: 1316, y: 218, w: 2600, bg: "#fffaf0" }, { ...RND, x: 1000, y: 860, w: 1900, bg: "#fff" },
  { ...BASE, x: 1600, y: 1050, w: 1300, bg: "#fff" }, { ...MEM, x: 800, y: 520, w: 1400, bg: "#fff" }, { ...ATK, x: 760, y: 420, w: 1400, bg: "#fff" }, { ...FT, x: 1800, y: 620, w: 1500 }, { ...DESK, x: 1300, y: 520, w: 2300, bg: C.cream }];
const B15: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B15"), d = (s.end - s.start) / MONTAGE.length;
  const lines: [string, number, boolean?][] = [["One action found.", at("one", s.start)], ["Three cheap fixes refused.", at("three", s.start)], ["Every miss published.", at("every", s.start)], ["Five of five, after the fix.", at("five", s.start), true]];
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {MONTAGE.map((m, i) => (
        <At key={i} a={s.start + i * d} b={s.start + (i + 1) * d + 0.01} s0={s.start}>
          <AbsoluteFill style={{ background: m.bg || "#1c1114" }} />
          <Cam src={m.src} sw={m.sw} sh={m.sh} t={t} drift={0.02} keys={[{ t: s.start + i * d, x: m.x, y: m.y, w: m.w }]} />
        </At>))}
      <AbsoluteFill style={{ background: "linear-gradient(90deg, rgba(10,6,8,.9) 0%, rgba(10,6,8,.72) 55%, rgba(10,6,8,.35) 100%)" }} />
      <div style={{ position: "absolute", left: 140, top: 250 }}>
        {lines.map(([l, a, g]) => <div key={l} style={{ marginBottom: 26 }}><Kicker text={l} t={t} a={a} gold={g} size={78} /></div>)}
      </div>
    </AbsoluteFill>
  );
};

/* ---------------- B16 close ---------------- */
const B16: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("B16"), c = at("it", s.start + 1.2) - 0.2;
  return (
    <AbsoluteFill>
      <At a={s.start} b={c} s0={s.start}><Grade src="footage/F5_close.mp4" from={1} t={t} t0={s.start} t1={c} filter={warm} push={[1.1, 1.02]} /></At>
      <At a={c} b={s.end + 1.2} s0={s.start}>
        <AbsoluteFill style={{ background: C.cream }} />
        <Cam {...DESK} t={t} keys={[{ t: c, x: 1880, y: 540, w: 1500 }, { t: s.end + 1.2, x: 1320, y: 560, w: 2650 }]} />
      </At>
    </AbsoluteFill>
  );
};

/* ---------------- End card ---------------- */
const End: React.FC<{ t: number }> = ({ t }) => {
  const s = scene("End"), o = 1 - ramp(t, s.end - 0.9, s.end);
  return (
    <AbsoluteFill style={{ opacity: o }}>
      <Wool from={0} dur={s.end - s.start + 1} />
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", flexDirection: "column", fontFamily: inter, color: C.cream, textAlign: "center" }}>
        <Wordmark p={1} size={104} />
        <div style={{ marginTop: 40, fontFamily: mono, fontSize: 34, opacity: ramp(t, s.start + 0.4, s.start + 0.9) }}>lgm-controller-main-caqil.sprites.app</div>
        <div style={{ marginTop: 12, fontFamily: mono, fontSize: 34, opacity: ramp(t, s.start + 0.6, s.start + 1.1) }}>github.com/ayushagarwalhere/last-good-machine</div>
        <div style={{ marginTop: 34, fontSize: 32, color: C.gold, opacity: ramp(t, s.start + 0.9, s.start + 1.4) }}>Break it yourself: the SAMPLE drill on the desk</div>
        <div style={{ marginTop: 54, fontSize: 28, letterSpacing: 1.5, color: "#e3d5c2", opacity: ramp(t, s.start + 1.2, s.start + 1.7) }}>on Fly Sprites · Anthropic · Box · Pinecone · WorkOS · Deepgram</div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/* ---------------- assembly ---------------- */
const SCENES: Record<string, React.FC<{ t: number }>> = { B01, B02, B03, B04, B05, B06, B07, B08, B08b, B09, B10, B11, B12, B13, B14, B15, B16, End };
// the gold thread only at the four section changes; each runs a different way across frame
const GOLD: Record<string, Dir> = { B04: "ltr", B06: "rtl", B09: "ttb", B12: "diag" };
const GOLD_DUR = 1.0;

export const Film: React.FC = () => {
  const t = useCurrentFrame() / FPS;
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {TL.scenes.map((s, i) => {
        const Comp = SCENES[s.id];
        const next = TL.scenes[i + 1];
        const tail = next && GOLD[next.id] ? GOLD_DUR + 0.1 : 0;
        const from = Math.round(s.start * FPS), dur = Math.round((s.end + tail - s.start) * FPS);
        const g = GOLD[s.id];
        const body = <Sequence key={s.id} from={from} durationInFrames={dur} name={s.id}><SceneT start={s.start} Comp={Comp} /></Sequence>;
        if (!g) return body;
        const p = (t - s.start) / GOLD_DUR;
        return <React.Fragment key={s.id}><GoldReveal p={p} dir={g}>{body}</GoldReveal><GoldThread p={p} dir={g} /></React.Fragment>;
      })}
      <Grain t={t} />
    </AbsoluteFill>
  );
};
const SceneT: React.FC<{ start: number; Comp: React.FC<{ t: number }> }> = ({ start, Comp }) => {
  const f = useCurrentFrame();
  return <Comp t={start + f / FPS} />;
};

export const Thumbnail: React.FC = () => (
  <AbsoluteFill style={{ background: "#000" }}>
    <Img src={staticFile("shots/forktree.png")} style={{ position: "absolute", width: 2636 * 0.95, left: -380, top: -140, filter: "brightness(.55)" }} />
    <AbsoluteFill style={{ background: "linear-gradient(90deg, rgba(10,6,8,.92) 0%, rgba(10,6,8,.55) 60%, rgba(10,6,8,.1) 100%)" }} />
    <div style={{ position: "absolute", left: 110, top: 300 }}>
      <Wordmark p={1} size={92} />
      <div style={{ marginTop: 34, fontFamily: inter, fontWeight: 700, fontSize: 70, color: C.cream, lineHeight: 1.1 }}>Your agent dropped<br />one stitch. <span style={{ color: C.gold }}>It darned only that.</span></div>
    </div>
  </AbsoluteFill>
);
