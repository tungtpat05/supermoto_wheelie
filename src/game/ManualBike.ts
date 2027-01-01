import { Slalom } from './Routes.ts';
import { MathUtils as M } from 'three';
import type { PhysicsEngine } from './PhysicsEngine';

export interface Controls {
  throttle: boolean;
  rearBrake: boolean;
  steerLeft: boolean;
  steerRight: boolean;
  frontBrake?: boolean;
  clutch?: boolean;
  leanBack?: boolean;
  leanForward?: boolean;
  stand?: boolean;
}

export const TICK = 1 / 120;
export const PAD = { left: -48, right: 48, start: -38, end: 362 };
export { GATES } from './Routes.ts';
export const FANTIC_ID = 'fantic_xxf_450';
export const KTM_ID = 'ktm_exc_450';
export const KTM_F_ID = 'ktm_exc_f_450';
export const PINK_ID = 'pink_thunder_23';
export const NONAME1_ID = 'noname_1';
export const NONAME2_ID = 'noname_2';
export const usesManualGearbox = (id: string) =>
  id === FANTIC_ID || id === KTM_ID || id === KTM_F_ID
  || id === PINK_ID || id === NONAME1_ID || id === NONAME2_ID;
export const wheelbase = (id: string) =>
  id === FANTIC_ID ? 1.3021
  : id === KTM_ID ? 1.3047
  : id === KTM_F_ID ? 1.3011
  : id === PINK_ID ? 1.3304
  : id === NONAME1_ID ? 1.3033
  : id === NONAME2_ID ? 1.2886
  : 1.3021;
export const LIMIT = 11900;
export const IDLE = 1850;
// Gameplay tuning for the compact scan. Road speed in m/s at the limiter.
const speeds = [11.8, 16.7, 21.3, 25.5, 29.3, 33.5];
const band = [.36, .38, .42, .48, .54, .64, .82, .97, 1, .93, .68];
const damp = M.damp;
const clamp = M.clamp;
const approach = (a: number, b: number, rate: number, dt: number) =>
  a + clamp(b - a, -rate * dt, rate * dt);

export function torqueAt(rpm: number) {
  const sample = clamp(rpm / LIMIT * 10, 0, 9.9999);
  const index = Math.floor(sample);
  return M.lerp(band[index], band[index + 1], sample - index);
}

export class ManualBike extends Slalom {
  gear = 1;
  rpm = 0;
  gas = 0;
  coupling = 1;
  lean = 0;
  standing = 0;
  heading = 0;
  fork = 0;
  shock = 0;
  rearSlip = 0;
  balance = .94;
  contactSpeed = 0;
  points = 0;
  lastScore = 0;
  bestHold = 0;
  hold = 0;
  feedback = '';
  messageTime = 0;
  private cut = 0;
  private impulse = 0;
  private forkRate = 0;
  private shockRate = 0;
  private qualified = false;
  private gateBonus = 0;

  shift(direction: number) {
    if (this.cut > 0) return;
    const next = clamp(this.gear + Math.sign(direction), 1, 6);
    if (this.gear !== next) {
      this.gear = next;
      this.cut = .105;
      this.impulse = 0;
    }
  }

  private message(text: string) {
    this.feedback = text;
    this.messageTime = 2.1;
  }

  step(b: PhysicsEngine, dt: number, keys: Controls, running: boolean, slope: number) {
    this.messageTime = Math.max(0, this.messageTime - dt);
    this.cut = Math.max(0, this.cut - dt);
    this.gas = approach(this.gas, running && keys.throttle ? 1 : 0, keys.throttle ? 4.5 : 7, dt);
    this.lean = damp(this.lean, Number(!!keys.leanBack) - Number(!!keys.leanForward), 9, dt);
    this.standing = damp(this.standing, Number(!!keys.stand), 6, dt);
    const max = speeds[this.gear - 1];
    const wheelRpm = b.speed / max * LIMIT;
    const open = !!keys.clutch || this.cut > 0;
    const prev = this.coupling;
    this.coupling = approach(prev, Number(!open), open ? 16 : 8, dt);
    // The excess revs on clutch engagement decay as load catches the engine.
    if (running && prev < .2 && this.coupling >= .2 && this.cut === 0) {
      this.impulse = clamp((this.rpm - Math.max(wheelRpm, 3700)) / 6650, 0, 1)
        * this.gas * (11.8 / max);
    }
    const freeRpm = IDLE + this.gas * (LIMIT + 400 - IDLE);
    const engagedRpm = Math.max(IDLE + this.gas * 3200, wheelRpm);
    const rpmTarget = M.lerp(freeRpm, engagedRpm, this.coupling);
    this.rpm = damp(this.rpm, running ? Math.min(LIMIT + 160, rpmTarget) : 0, running ? 9 : 5, dt);
    if (this.rpm < 1) this.rpm = 0;
    const limiter = 1 - M.smoothstep(Math.max(this.rpm, wheelRpm), LIMIT - 540, LIMIT + 80);
    const drive = running ? this.gas * this.coupling * torqueAt(this.rpm) * limiter * 8.9 * 11.8 / max : 0;
    const kick = running && !open ? this.impulse : 0;
    this.impulse *= Math.exp(-dt * 5.5);
    const traction = b.map === 'field' ? 7.6 : 10.8;
    const force = drive + kick * 8;
    this.rearSlip = clamp((force - traction) / 6, 0, 1);
    const frontBrake = keys.frontBrake && b.pitch < .015 ? 7.3 : 0;
    const rearBrake = keys.rearBrake ? 5.1 : 0;
    const engineDrag = this.coupling * (1 - this.gas) * Math.min(1.45, b.speed * .3);
    const acc = Math.min(traction, force) - engineDrag - .32 - .004 * b.speed ** 2
      - frontBrake - rearBrake - 9.81 * Math.sin(slope);
    const oldZ = b.positionZ;
    const oldSpeed = b.speed;
    b.speed = clamp(b.speed + acc * dt, 0, 36);
    const netAcc = (b.speed - oldSpeed) / dt;
    const steer = Number(keys.steerLeft) - Number(keys.steerRight);
    b.steering = damp(b.steering, steer, 8, dt);
    const yawRate = b.steering * Math.min(b.speed * .27, 1.45, 7.8 / Math.max(1, b.speed))
      * (1 - .64 * M.smoothstep(b.pitch, .02, .78));
    this.heading += yawRate * dt;
    const distance = b.speed * dt;
    b.positionX += distance * Math.sin(this.heading);
    b.positionZ += distance * Math.cos(this.heading);
    const rollTarget = -Math.atan2(b.speed * yawRate, 9.81);
    b.rollVelocity += ((rollTarget - b.roll) * 65 - b.rollVelocity * 12) * dt;
    b.roll += b.rollVelocity * dt;

    // Continuous moment around the rear axle. Braking can recover an overshoot.
    const previousPitch = b.pitch;
    this.balance = .955 - .13 * this.lean - .05 * this.standing - slope;
    const thrust = (Math.min(drive, traction) * .417 + kick * 9.5)
      * (1 + this.lean * .55 + this.standing * .12);
    const gravity = 5.12 * Math.sin(b.pitch - this.balance);
    const scrape = Math.min(.82, 6.8 * Math.max(0, b.pitch - b.scrapeAngle));
    const angularAcc = gravity + thrust - rearBrake * 1.43 - scrape
      - .74 * (1 - this.gas) * this.coupling - 2.35 * b.pitchVelocity;
    b.pitchVelocity += angularAcc * dt;
    b.pitch = Math.max(0, b.pitch + b.pitchVelocity * dt);
    if (!b.pitch) {
      if (previousPitch > 0) {
        this.contactSpeed = -b.pitchVelocity;
        this.forkRate += Math.min(1.8, this.contactSpeed * .9);
      }
      b.pitchVelocity = 0;
    }
    const forkTarget = b.pitch > .01 ? -.024 : clamp(-netAcc * .003, -.016, .042);
    const shockTarget = clamp(.0025 * netAcc + .021 * b.pitch, -.016, .052);
    this.forkRate += (480 * (forkTarget - this.fork) - 26 * this.forkRate) * dt;
    this.shockRate += (325 * (shockTarget - this.shock) - 20 * this.shockRate) * dt;
    this.fork = clamp(this.fork + this.forkRate * dt, -.025, .064);
    this.shock = clamp(this.shock + this.shockRate * dt, -.02, .056);

    if (b.slalom) {
      const hit = this.cross(b.map,b.positionX,oldZ,b.positionZ,b.speed,dt);
      if (hit && b.pitch >= .22) this.gateBonus += 150;
      if (hit !== undefined) this.message(!hit ? 'Gate missed' :
        b.pitch >= .22 ? 'Wheelie gate +150' : 'Gate cleared');
    }
    if (b.pitch >= .22 && b.speed > 1) this.qualified = true;
    if (b.pitch > 0 && this.qualified) {
      b.wheelieDistance += distance;
      const steady = b.speed > .8 && Math.abs(b.pitch - this.balance) < .095 && Math.abs(b.pitchVelocity) < .55;
      this.hold = steady ? this.hold + dt : 0;
      this.bestHold = Math.max(this.bestHold, this.hold);
      this.points += (distance * 4 + dt * (steady ? 125 : 0)) * (1 + this.standing * .4);
    } else if (!b.pitch) {
      if (this.qualified) {
        const clean = this.contactSpeed < 1.45;
        this.lastScore = Math.round((this.points + this.gateBonus) * (clean ? 1.5 : 1));
        this.message((clean ? 'Clean landing ×1.5' : 'Landed') + '  +' + this.lastScore);
      }
      this.qualified = false;
      this.hold = this.gateBonus = this.points = b.wheelieDistance = 0;
    }
  }

  telemetry() {
    return {
      rpm: Math.round(this.rpm), gear: this.gear, gas: this.gas, clutch: 1 - this.coupling,
      balance: M.radToDeg(this.balance), gates: this.gates, missed: this.missed,
      nextGate: this.nextGate, elapsed: this.elapsed, score: Math.round(this.points + this.gateBonus),
      hold: this.hold, bestHold: this.bestHold, lastScore: this.lastScore,
      feedback: this.messageTime > 0 ? this.feedback : '',
    };
  }
}
