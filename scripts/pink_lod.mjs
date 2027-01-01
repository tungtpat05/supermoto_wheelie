// Input from Blender is a packed position, normal, UV and index stream.
// Preserve borders and UV seams at both distances. No meshopt runtime needed.
import { readFileSync } from 'node:fs';
import { MeshoptSimplifier as meshopt } from 'three/addons/libs/meshopt_simplifier.module.js';

await meshopt.ready;
const count = Number(process.argv[2]);
const bytes = new Uint8Array(readFileSync(0)).buffer;
const positions = new Float32Array(bytes, 0, 3 * count);
const attributes = new Float32Array(bytes, 12 * count, 5 * count);
const indices = new Uint32Array(bytes, 32 * count);
for (const [fraction, error] of [[.46, .00072], [.115, .003]]) {
  const [lod] = meshopt.simplifyWithAttributes(
    indices, positions, 3, attributes, 5, [.002, .002, .002, .09, .09],
    null, 3 * Math.floor(indices.length * fraction / 3), error, ['LockBorder'],
  );
  process.stdout.write(Buffer.from(new Uint32Array([lod.length]).buffer));
  process.stdout.write(Buffer.from(lod.buffer, lod.byteOffset, lod.byteLength));
}
