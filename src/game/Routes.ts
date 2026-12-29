import { terrainHeight } from './SteppeTerrain.ts';

export const MAPS = { park: 'Industrial Stunt Park', mountain: 'Mountain Road', field: 'Grassland' };
export type RideMap = keyof typeof MAPS;
export const MODES = {
  free: 'Freeride', school: 'Training School', endless: 'Endless Wheelie',
  slow: 'Slow Race', stunt: 'Stunt Challenge', landing: 'Precision Landing',
  slalom: 'Slalom', ghost: 'Ghost Replay', online: 'Online Free Roam',
};
export type Mode = keyof typeof MODES;

// Start on a straight so the short drills share the same approach on every map.
export function roadX(z: number) {
  const d = Math.max(0, Math.abs(z) - 30);
  return (1 - Math.exp(-d*d/1600)) * (10*Math.sin(d*.023) - 4*Math.sin(d*.046));
}
export function pathX(map: RideMap, z: number) {
  if (map === 'mountain') return roadX(z);
  if (map === 'field') return 16*Math.sin(z*.008) + 4*Math.sin(z*.023);
  return 0;
}
export function surface(map: RideMap) {
  if (map === 'park') return () => 0;
  if (map === 'field') return terrainHeight;
  return (_x: number, z: number) => 3.6*Math.sin(z*.014) + 1.1*Math.sin(z*.031);
}
export const DRILLS = { slowStart: 10, slowFinish: 22, target: 18, radius: 3, finish: 250 };
export const GATES = [0, 3, -3, 3, -3, 0].map((x, i) => ({ x, z: 35 + 30 * i }));
export function gateX(map: RideMap, gate: typeof GATES[number]) {
  return pathX(map,gate.z) + gate.x * (map === 'park' ? 1 : .62);
}

export class Slalom {
  gates = 0;
  missed = 0;
  nextGate = 0;
  elapsed = 0;

  cross(map: RideMap, x: number, oldZ: number, z: number, speed: number, dt: number) {
    const gate = GATES[this.nextGate];
    if (!gate) return;
    if (speed > .1 || this.elapsed > 0) this.elapsed += dt;
    if (oldZ < gate.z && z >= gate.z) {
      this.nextGate++;
      const hit = Math.abs(x - gateX(map,gate)) <= 2.45;
      if (hit) this.gates++;
      else this.missed++;
      return hit;
    }
  }
}
