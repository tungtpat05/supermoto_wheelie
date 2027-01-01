import * as THREE from 'three';
import { LIMIT } from './ManualBike.ts';

export interface TftTelemetryInput {
  engineRunning: boolean;
  speedKmh: number;
  gear: number;
  rpm: number;
  rpmLimit?: number;
}

export interface TftDisplayState {
  active: boolean;
  speedText: string;
  unitText: string;
  gearText: string;
  rpmText: string;
  rpmRatio: number;
  zone: 'normal' | 'high' | 'limiter';
}

export const TFT_CANVAS_WIDTH = 512;
export const TFT_CANVAS_HEIGHT = 228; // matches 158mm x 70mm active panel (~2.257:1)
export const TFT_REDRAW_INTERVAL_SEC = 1 / 30; // ~30 Hz max while RPM is actively changing

/** Approved KTM EXC-F 450 POV V2 framing constants (bodyGroup meters, radians). */
export const KTM_F_POV = {
  eyeOffset: [0, 1.24, -0.06] as const,
  baseFovDeg: 80,
  minFovDeg: 78,
  maxFovDeg: 96,
  referenceAspect: 16 / 9,
  basePitchRad: -0.33,
  wheelieCompensation: 0.49,
  rollCompensation: 0.32,
  near: 0.06,
  speedFovGain: 0.06,
} as const;

/** Aspect-aware vertical FOV for KTM EXC-F 450 POV V2 (80 deg at 16:9, wider on narrow screens). */
export function computeKtmFPovFov(aspect: number, speed = 0): number {
  const safeAspect = Math.max(0.5, Number.isFinite(aspect) ? aspect : KTM_F_POV.referenceAspect);
  let targetDeg: number = KTM_F_POV.baseFovDeg;
  if (safeAspect < KTM_F_POV.referenceAspect) {
    const baseHalfTan = Math.tan(THREE.MathUtils.degToRad(KTM_F_POV.baseFovDeg) * 0.5);
    const scale = KTM_F_POV.referenceAspect / safeAspect;
    targetDeg = THREE.MathUtils.radToDeg(2 * Math.atan(baseHalfTan * scale));
  }
  const speedBoost = Math.max(0, Math.min(3.5, speed * KTM_F_POV.speedFovGain));
  return THREE.MathUtils.clamp(targetDeg + speedBoost, KTM_F_POV.minFovDeg, KTM_F_POV.maxFovDeg);
}

/** Wheelie-compensated cockpit camera pitch with subtle engine vibration & landing pulse. */
export function computeKtmFPovPitch(
  bikePitch: number,
  terrainPitch: number,
  vibPitch = 0,
  landingBob = 0,
): number {
  return (
    KTM_F_POV.basePitchRad +
    bikePitch * KTM_F_POV.wheelieCompensation +
    terrainPitch +
    vibPitch -
    landingBob
  );
}

/** Pure formatting & zone calculation shared between Canvas renderer and Node tests. */
export function computeTftState(input: TftTelemetryInput): TftDisplayState {
  const limit = Math.max(1000, input.rpmLimit ?? LIMIT);
  if (!input.engineRunning) {
    return {
      active: false,
      speedText: '',
      unitText: '',
      gearText: '',
      rpmText: '',
      rpmRatio: 0,
      zone: 'normal',
    };
  }
  const speed = Math.max(0, Math.round(Number.isFinite(input.speedKmh) ? input.speedKmh : 0));
  const rpm = Math.max(0, Math.round(Number.isFinite(input.rpm) ? input.rpm : 0));
  const gear = Math.max(1, Math.min(6, Math.round(Number.isFinite(input.gear) ? input.gear : 1)));
  const rpmRatio = Math.max(0, Math.min(1, rpm / limit));
  const zone: TftDisplayState['zone'] =
    rpmRatio >= 0.90 ? 'limiter' : rpmRatio >= 0.78 ? 'high' : 'normal';
  return {
    active: true,
    speedText: String(speed),
    unitText: 'km/h',
    gearText: String(gear),
    rpmText: `${rpm.toLocaleString('en-US')} RPM`,
    rpmRatio,
    zone,
  };
}

/** Draw the minimalist motorsport TFT layout onto any 2D canvas context. */
export function drawTftCanvas(
  ctx: CanvasRenderingContext2D,
  state: TftDisplayState,
  w = TFT_CANVAS_WIDTH,
  h = TFT_CANVAS_HEIGHT,
): void {
  // Screen off: flat dark unlit panel
  if (!state.active) {
    ctx.fillStyle = '#05070a';
    ctx.fillRect(0, 0, w, h);
    return;
  }

  // Near-black OLED background
  ctx.fillStyle = '#070b10';
  ctx.fillRect(0, 0, w, h);

  // --- RPM horizontal bar across top (18px tall, cyan/white -> orange -> red near limiter) ---
  const barX = 20;
  const barY = 16;
  const barW = w - 40;
  const barH = 18;
  const segs = 32;
  const gap = 3;
  const segW = (barW - gap * (segs - 1)) / segs;
  const litSegs = Math.round(state.rpmRatio * segs);

  for (let i = 0; i < segs; i++) {
    const sx = barX + i * (segW + gap);
    const frac = (i + 1) / segs;
    if (i < litSegs) {
      if (frac >= 0.90) {
        ctx.fillStyle = '#ff3b30';
      } else if (frac >= 0.78) {
        ctx.fillStyle = state.zone === 'limiter' ? '#ff453a' : '#ff9f43';
      } else if (frac >= 0.45) {
        ctx.fillStyle = '#f0f7fc';
      } else {
        ctx.fillStyle = '#38d9f5';
      }
    } else {
      ctx.fillStyle = frac >= 0.90 ? 'rgba(255, 59, 48, 0.18)' : 'rgba(255, 255, 255, 0.09)';
    }
    ctx.fillRect(sx, barY, segW, barH);
  }

  // Large legible numeric RPM label + number in bright white directly below the RPM bar (37px)
  ctx.textBaseline = 'top';
  ctx.textAlign = 'center';
  ctx.font = '700 37px "Segoe UI", "Inter", Arial, sans-serif';
  ctx.fillStyle = state.zone === 'limiter' ? '#ff5f56' : '#f8fafc';
  ctx.fillText(state.rpmText, w * 0.5, 42);

  // Subtle vertical divider between speed area and gear area
  const divX = Math.round(w * 0.71);
  ctx.fillStyle = 'rgba(255, 255, 255, 0.14)';
  ctx.fillRect(divX, 92, 2, 118);

  // --- Speed + km/h centered together as one balanced group in the left area ---
  const leftStart = 18;
  const leftEnd = divX - 12;
  const leftCenter = (leftStart + leftEnd) * 0.5;
  const unitGap = 10;
  const speedFont = '700 116px "Segoe UI", "Inter", Arial, sans-serif';
  const unitFont = '600 31px "Segoe UI", "Inter", Arial, sans-serif';

  ctx.textBaseline = 'alphabetic';
  ctx.font = speedFont;
  const speedW = ctx.measureText(state.speedText).width;
  ctx.font = unitFont;
  const unitW = ctx.measureText(state.unitText).width;
  const groupW = speedW + unitGap + unitW;
  const groupLeft = leftCenter - groupW * 0.5;

  ctx.textAlign = 'left';
  ctx.font = speedFont;
  ctx.fillStyle = '#f8fafc';
  ctx.fillText(state.speedText, groupLeft, 206);

  ctx.font = unitFont;
  ctx.fillStyle = 'rgba(218, 234, 246, 0.88)';
  ctx.fillText(state.unitText, groupLeft + speedW + unitGap, 204);

  // --- Gear indicator (right: 25px GEAR label + large cyan digit) ---
  const gearCx = divX + (w - 18 - divX) * 0.5;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  ctx.font = '700 25px "Segoe UI", "Inter", Arial, sans-serif';
  ctx.fillStyle = state.zone === 'limiter' ? '#ff8a80' : 'rgba(205, 228, 242, 0.82)';
  ctx.fillText('GEAR', gearCx, 90);

  ctx.textBaseline = 'alphabetic';
  ctx.font = '700 100px "Segoe UI", "Inter", Arial, sans-serif';
  ctx.fillStyle = state.zone === 'limiter' ? '#ff5f56' : '#38d9f5';
  ctx.fillText(state.gearText, gearCx, 208);
}

/**
 * Steering-mounted live minimalist TFT display controller.
 * Safe in headless Node tests (skips DOM canvas creation cleanly when unavailable).
 */
export class CockpitTFT {
  private readonly mesh: THREE.Mesh;
  private readonly originalMaterial: THREE.Material | THREE.Material[];
  private ctx: CanvasRenderingContext2D | null = null;
  private texture: THREE.CanvasTexture | null = null;
  private material: THREE.MeshStandardMaterial | null = null;
  private lastKey = '';
  private lastDrawTime = -Infinity;
  private drawCount = 0;
  private lastState: TftDisplayState = computeTftState({
    engineRunning: false,
    speedKmh: 0,
    gear: 1,
    rpm: 0,
  });
  private disposed = false;

  constructor(mesh: THREE.Mesh) {
    this.mesh = mesh;
    this.originalMaterial = mesh.material;

    if (typeof document !== 'undefined' && typeof document.createElement === 'function') {
      const canvas = document.createElement('canvas');
      canvas.width = TFT_CANVAS_WIDTH;
      canvas.height = TFT_CANVAS_HEIGHT;
      const ctx = canvas.getContext('2d');
      if (ctx) {
        this.ctx = ctx;
        const texture = new THREE.CanvasTexture(canvas);
        texture.flipY = false;
        texture.colorSpace = THREE.SRGBColorSpace;
        texture.minFilter = THREE.LinearFilter;
        texture.magFilter = THREE.LinearFilter;
        texture.generateMipmaps = false;
        this.texture = texture;

        this.material = new THREE.MeshStandardMaterial({
          color: 0x050709,
          emissive: 0xffffff,
          emissiveMap: texture,
          emissiveIntensity: 0.0,
          roughness: 0.14,
          metalness: 0.08,
          envMapIntensity: 0.7,
        });
        this.mesh.material = this.material;
        this.mesh.castShadow = false;
        this.mesh.receiveShadow = false;
        drawTftCanvas(ctx, this.lastState);
        texture.needsUpdate = true;
      }
    }
    this.lastKey = 'off';
  }

  getDisplayState(): TftDisplayState {
    return this.lastState;
  }

  getDrawCount(): number {
    return this.drawCount;
  }

  update(input: TftTelemetryInput, nowSec?: number): void {
    if (this.disposed) return;
    const state = computeTftState(input);
    const key = state.active
      ? `on:${state.speedText}:${state.gearText}:${state.rpmText}:${state.zone}`
      : 'off';
    if (key === this.lastKey) return;

    const now =
      nowSec !== undefined && Number.isFinite(nowSec)
        ? nowSec
        : typeof performance !== 'undefined'
          ? performance.now() * 0.001
          : this.lastDrawTime + TFT_REDRAW_INTERVAL_SEC;
    const immediate =
      state.active !== this.lastState.active ||
      state.speedText !== this.lastState.speedText ||
      state.gearText !== this.lastState.gearText ||
      state.zone !== this.lastState.zone;
    if (!immediate && now - this.lastDrawTime < TFT_REDRAW_INTERVAL_SEC) return;

    this.lastKey = key;
    this.lastDrawTime = now;
    this.lastState = state;
    this.drawCount++;

    if (this.ctx && this.texture && this.material) {
      drawTftCanvas(this.ctx, state);
      this.material.emissiveIntensity = state.active ? 1.15 : 0.0;
      this.texture.needsUpdate = true;
    }
  }

  reset(): void {
    this.update({ engineRunning: false, speedKmh: 0, gear: 1, rpm: 0 });
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.mesh.material = this.originalMaterial;
    this.texture?.dispose();
    this.material?.dispose();
    this.texture = null;
    this.material = null;
    this.ctx = null;
  }
}
