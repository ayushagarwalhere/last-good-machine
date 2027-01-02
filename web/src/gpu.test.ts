import { describe, expect, it } from 'vitest';
import { isSoftwareRenderer, median } from './gpu';

describe('the linen GPU gate', () => {
  it('names the software renderers', () => {
    for (const name of [
      'ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)',
      'llvmpipe (LLVM 15.0.7, 256 bits)',
      'Microsoft Basic Render Driver',
      'Software Rasterizer',
    ])
      expect(isSoftwareRenderer(name), name).toBe(true);
  });
  it('lets a real GPU through', () => {
    for (const name of ['ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0, D3D11)', 'Apple M2', 'Mali-G78'])
      expect(isSoftwareRenderer(name), name).toBe(false);
  });
  it('takes the median of the probe frames', () => {
    expect(median([16, 17, 300])).toBe(17);
    expect(median([10, 20, 30, 40])).toBe(25);
  });
});
