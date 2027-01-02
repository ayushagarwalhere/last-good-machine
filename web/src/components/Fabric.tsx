// The linen as a lit surface (React Three Fiber): the same woven tile as the CSS background, with a
// normal taken from the weave so the light shifts a little with the cursor, and a small pucker where
// the needle pierces the cloth. It scrolls with the page, like the cloth it replaces.
// It draws only when something it shows has changed (the scroll, the cursor, a live needle), and it gives
// itself up, leaving the static linen, if its first frames show the GPU cannot keep up.
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { useEffect, useMemo, useRef, useState } from 'react';
import { NoColorSpace, RepeatWrapping, ShaderMaterial, TextureLoader, Vector2 } from 'three';
import { median, SLOW_FRAME_MS } from '../gpu';
import { onThread, threads, useStitchStore } from '../stitch/store';

/** How many frames the slow-GPU probe times once the cloth's texture is in. */
const PROBE_FRAMES = 12;

const TILE = 336; // CSS px: the size of art/linen.jpg

const vertex = /* glsl */ `
void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }
`;
const fragment = /* glsl */ `
precision highp float;
uniform sampler2D map;
uniform vec2 res;      // CSS px
uniform float dpr;
uniform float scrollY;
uniform vec2 light;    // cursor, CSS px from the top left
uniform vec2 needle;   // the needle point, CSS px
uniform float needleOn;
float lum(vec2 p) { return dot(texture2D(map, p).rgb, vec3(0.299, 0.587, 0.114)); }
void main() {
  vec2 px = vec2(gl_FragCoord.x, res.y * dpr - gl_FragCoord.y) / dpr; // CSS px, y down
  // pucker: the cloth is pulled a little towards the needle within ~26 px
  vec2 toN = needle - px; float dn = length(toN);
  float pull = needleOn * exp(-dn * dn / (2.0 * 13.0 * 13.0));
  vec2 p = px + toN * pull * 0.18;
  vec2 uv = (p + vec2(0.0, scrollY)) / ${TILE.toFixed(1)};
  vec3 col = texture2D(map, uv).rgb;
  // the weave's height is its brightness; its slope gives the surface normal
  float e = 1.0 / ${TILE.toFixed(1)};
  float hx = lum(uv + vec2(e, 0.0)) - lum(uv - vec2(e, 0.0));
  float hy = lum(uv + vec2(0.0, e)) - lum(uv - vec2(0.0, e));
  vec3 n = normalize(vec3(-hx * 6.0, -hy * 6.0, 1.0));
  vec3 L = normalize(vec3((light - px) / max(res.x, res.y), 0.9));
  float lit = 0.955 + 0.09 * dot(n, L);
  // the dimple's soft ring: brighter at the lip, darker inside
  lit += needleOn * (0.05 * exp(-pow(dn - 9.0, 2.0) / 18.0) - 0.06 * exp(-dn * dn / 30.0));
  gl_FragColor = vec4(col * lit, 1.0);
}
`;

function Cloth({ onSlow }: { onSlow: () => void }) {
  const { size, viewport, gl, invalidate } = useThree();
  const [loaded, setLoaded] = useState(false);
  // frame times while probing, then null once the GPU has passed
  const probe = useRef<number[] | null>([]);
  const last = useRef(0);
  const material = useMemo(() => {
    // the cloth fades in only once its texture is here (an unloaded texture samples black)
    const map = new TextureLoader().load('art/linen.jpg', () => setLoaded(true));
    map.wrapS = map.wrapT = RepeatWrapping;
    // the shader writes the JPEG's own sRGB values straight out, so no decode on the way in
    map.colorSpace = NoColorSpace;
    return new ShaderMaterial({
      vertexShader: vertex,
      fragmentShader: fragment,
      uniforms: {
        map: { value: map },
        res: { value: new Vector2() },
        dpr: { value: 1 },
        scrollY: { value: 0 },
        light: { value: new Vector2() },
        needle: { value: new Vector2() },
        needleOn: { value: 0 },
      },
    });
  }, []);
  useEffect(
    () => () => {
      material.uniforms.map.value.dispose();
      material.dispose();
    },
    [material],
  );
  // Draw on demand: a scroll, a cursor move or a needle going up asks for one frame (none while the tab is hidden).
  useEffect(() => {
    const ask = () => {
      if (!document.hidden) invalidate();
    };
    const opts = { passive: true } as const;
    addEventListener('scroll', ask, opts);
    addEventListener('mousemove', ask, opts);
    document.addEventListener('visibilitychange', ask);
    const off = onThread(ask);
    return () => {
      removeEventListener('scroll', ask);
      removeEventListener('mousemove', ask);
      document.removeEventListener('visibilitychange', ask);
      off();
    };
  }, [invalidate]);
  // the texture is in: draw, and start the probe
  useEffect(() => {
    if (loaded) invalidate();
  }, [loaded, invalidate]);
  // three.js uniforms (and the canvas's ready flag) are mutable by design: written every frame, outside render
  /* eslint-disable react-hooks/immutability */
  useFrame(() => {
    if (loaded && probe.current) {
      // the probe: time back-to-back frames; a GPU that cannot hold ~25 fps here would drag every scroll
      const now = performance.now();
      if (last.current) probe.current.push(now - last.current);
      last.current = now;
      if (probe.current.length < PROBE_FRAMES) invalidate();
      else if (median(probe.current) > SLOW_FRAME_MS) return onSlow();
      else probe.current = null;
    }
    const u = material.uniforms;
    u.res.value.set(size.width, size.height);
    u.dpr.value = viewport.dpr;
    u.scrollY.value = scrollY;
    const m = useStitchStore.getState().mouse;
    u.light.value.set(m?.x ?? size.width * 0.3, m?.y ?? -size.height * 0.2);
    // the newest live thread's needle (the overlay draws the needle itself)
    let on = 0;
    for (const t of threads.values())
      if (!t.done) {
        u.needle.value.set(t.needle.x, t.needle.y);
        on = 1;
      }
    u.needleOn.value += (on - u.needleOn.value) * 0.2;
    // a live needle, or its dimple still easing out, keeps the frames coming
    if (on || u.needleOn.value > 0.002) invalidate();
    if (loaded && !probe.current) gl.domElement.dataset.ready = '1';
  });
  /* eslint-enable react-hooks/immutability */
  return (
    <mesh material={material} frustumCulled={false}>
      <planeGeometry args={[2, 2]} />
    </mesh>
  );
}

export default function Fabric({ onSlow }: { onSlow: () => void }) {
  return (
    <Canvas className="fabric" dpr={[1, 1.5]} gl={{ antialias: false, powerPreference: 'low-power' }} aria-hidden="true" frameloop="demand">
      <Cloth onSlow={onSlow} />
    </Canvas>
  );
}
