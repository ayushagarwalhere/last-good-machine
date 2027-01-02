// Whether the WebGL linen is worth mounting. A software renderer (SwiftShader, llvmpipe, Microsoft Basic
// Render) composites the canvas by reading its pixels back on the main thread, which made every scroll
// frame a long task; those visitors get the static linen the stylesheet already paints.

const SOFTWARE = /swiftshader|llvmpipe|softpipe|software|basic render/i;

/** True for a renderer string that names a software rasteriser. */
export const isSoftwareRenderer = (name: string) => SOFTWARE.test(name);

/** The slow-GPU probe: the linen gives up if its first frames take longer than this at the median. */
export const SLOW_FRAME_MS = 40;

/** The median of a run of frame times (the probe's verdict ignores one-off hitches). */
export function median(xs: number[]) {
  const s = [...xs].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

/** A hardware WebGL context is available: no caveat, and the renderer is not a software one. */
export function hardwareGL(): boolean {
  try {
    const gl = document.createElement('canvas').getContext('webgl', { failIfMajorPerformanceCaveat: true });
    if (!gl) return false;
    const info = gl.getExtension('WEBGL_debug_renderer_info');
    const name = String(gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER));
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    return !isSoftwareRenderer(name);
  } catch {
    return false;
  }
}
