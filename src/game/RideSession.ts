import { DRILLS, GATES, pathX, type Mode, type RideMap } from './Routes.ts';
import type { PhysicsEngine, PhysicsState } from './PhysicsEngine.ts';
import { TICK, wheelbase } from './YZ125.ts';

export function readSaved(key:string) {
  try { return localStorage.getItem(key); } catch { return null; }
}
export function saveSetting(key:string, value:string) {
  try { localStorage.setItem(key,value); return true; } catch { return false; }
}

export type Pose = [number,number,number,number,number,number,number,number];
export function poseOf(b: PhysicsEngine): Pose {
  return [b.positionX,b.positionZ,b.pitch,b.roll,b.yz?.heading ?? 0,b.speed,b.yz?.standing ?? 0,b.yz?.lean ?? 0];
}
export function interpolate(a:Pose,b:Pose,t:number): Pose {
  return a.map((v,i)=>v+(b[i]-v)*t) as Pose;
}
type Replay = { seconds:number; frames:Pose[] };
const sampleTicks = 12;
const maxSamples = 3000;
function readReplay(key:string): Replay | null {
  try {
    const data = JSON.parse(readSaved(key) ?? 'null');
    if (data?.seconds>0 && data.frames.length>1 && data.frames.length<=maxSamples &&
      data.frames.every((f:Pose)=>Array.isArray(f) && f.length===8 && f.every(Number.isFinite))) return data;
  } catch { /* A stale or invalid recording is ignored. */ }
  return null;
}

export class RideSession {
  readonly wheelbase: number;
  readonly mode: Mode;
  readonly map: RideMap;
  private key: string;
  private best: number | null;
  private finished = '';
  private ticks = 0;
  private stage = 0;
  private oldZ = 0;
  private wasUp = false;
  private started = 0;
  private replay: Replay | null = null;
  private frames: Pose[] = [];
  private score = 0;

  constructor(map: RideMap, mode: Mode, bike: string) {
    this.wheelbase = wheelbase(bike);
    this.map = map;
    this.mode = mode;
    this.key = 'ride.v1.'+bike+'.'+map+'.'+mode;
    const saved = readSaved(this.key);
    this.best = saved!==null && Number.isFinite(Number(saved)) ? Number(saved) : null;
    if (mode==='slalom' && map==='park' && bike==='yamaha_yz_125') this.best ??= Number(readSaved('yz.bestTime')) || null;
    if (mode==='ghost') {
      this.replay = readReplay(this.key+'.ghost');
      this.best = this.replay?.seconds ?? null;
    }
  }

  reset() {
    this.finished = '';
    this.stage = this.ticks = this.started = this.oldZ = this.score = 0;
    this.frames = [];
    this.wasUp = false;
  }

  private get seconds() { return this.ticks*TICK; }

  ghost(): Pose | null {
    if (!this.replay || !this.ticks || this.finished) return null;
    const index = this.ticks/sampleTicks;
    const i = Math.floor(index), f = this.replay.frames;
    if (i>=f.length-1) return f[f.length-1];
    return interpolate(f[i],f[i+1],index-i);
  }

  private complete(value:number, label:string, smaller = false) {
    const record = this.best===null || (smaller ? value<this.best : value>this.best);
    this.finished = label + (record ? ' · New best' : '');
    if (record) {
      this.best = value;
      saveSetting(this.key,String(value));
    }
    return record;
  }

  step(b: PhysicsEngine, f: PhysicsState, touchdown: number|null) {
    if (this.finished || f.isCrashed || this.mode==='online' || this.mode==='free') return;
    const z = f.positionZ, offset = Math.abs(f.positionX-pathX(this.map,z));
    const up = f.isWheelieActive;
    const landed = this.wasUp && f.pitch<=0 && touchdown!==null;
    if (this.ticks || f.speed>.1) this.ticks++;
    switch (this.mode) {
      case 'school':
        if (!this.stage && f.speedKmh>=10) this.stage=1;
        if (this.stage===1 && up) this.stage=2;
        if (this.stage===2 && up && f.wheelieDistance>=3) this.stage=3;
        if (this.stage===3 && landed) this.complete(this.seconds,'School complete · '+this.seconds.toFixed(2)+' s',true);
        else if (this.stage>=2 && !f.pitch) this.stage=1;
        break;
      case 'endless':
        if (landed) this.complete(touchdown,'Landed · '+touchdown.toFixed(1)+' m');
        break;
      case 'slow':
        if (z>=DRILLS.slowStart && !this.started) this.started=this.ticks;
        if (this.started) {
          if (!up || offset>3 || z<DRILLS.slowStart || z<=this.oldZ || f.speed<1)
            this.finished='Keep rolling on one wheel inside the lane';
          else if (z>=DRILLS.slowFinish) {
            const duration = (this.ticks-this.started)*TICK;
            this.complete(duration,'Finish · '+duration.toFixed(2)+' s');
          }
        }
        break;
      case 'stunt':
        if (up) {
          this.stage = Math.max(this.stage,1);
          if (f.isSweetSpot) this.stage = Math.max(this.stage,2);
          if (this.stage===2 && (b.yz ? b.yz.standing>.55 : f.pitchDeg>=60)) this.stage=3;
          this.score = Math.max(this.score, f.yz?.score ?? Math.round(f.wheelieDistance*6));
        }
        if (this.stage && !up && !f.pitch && !landed) this.stage=this.score=0;
        if (landed) {
          if (this.stage>=3) {
            const pts = 3*(f.yz?.lastScore ?? this.score);
            this.complete(pts,'Combo ×3 · '+pts+' pts');
          } else this.finished='Combo incomplete';
        }
        break;
      case 'landing': {
        const contactZ = z + (b.yz ? this.wheelbase*Math.cos(b.yz.heading) : .85);
        const contactX = f.positionX + (b.yz ? this.wheelbase*Math.sin(b.yz.heading) : 0);
        const error = Math.abs(contactZ-DRILLS.target);
        if (landed && Math.abs(contactX-pathX(this.map,contactZ))<=3 && error<=DRILLS.radius) {
          this.complete(error,'Landed · '+error.toFixed(2)+' m from centre',true);
        } else if (z>DRILLS.target+DRILLS.radius) this.finished='Missed landing zone';
        break;
      }
      case 'slalom':
        if (b.course.nextGate===GATES.length) {
          if (b.course.missed) this.finished=b.course.gates+'/6 gates · Missed '+b.course.missed;
          else this.complete(b.course.elapsed,'6/6 · '+b.course.elapsed.toFixed(2)+' s',true);
        }
        break;
      case 'ghost':
        if (!this.ticks) break;
        if (this.ticks===1 || this.ticks%sampleTicks===0 || z>=DRILLS.finish) {
          this.frames.push(poseOf(b).map(v=>Math.round(v*1000)/1000) as Pose);
        }
        if (this.frames.length>=maxSamples) this.finished='Time limit reached';
        else if (z>=DRILLS.finish) {
          if (offset>5) this.finished='Finish between the flags';
          else if (this.complete(this.seconds,'250 m · '+this.seconds.toFixed(2)+' s',true)) {
            this.replay={seconds:this.seconds,frames:this.frames};
            if (!saveSetting(this.key+'.ghost',JSON.stringify(this.replay))) this.finished+=' · Session only';
          }
        }
        break;
    }
    this.wasUp = up || (this.wasUp && f.pitch>0);
    this.oldZ = z;
  }

  describe(b:PhysicsEngine) {
    if (this.finished) return this.finished+' · R retry';
    const z = b.positionZ, yz = b.yz;
    const unit = this.mode==='stunt'?' pts':this.mode==='landing'||this.mode==='endless'?' m':' s';
    const best = this.best===null ? '' : ' · Best '+this.best.toFixed(this.mode==='stunt'?0:2)+unit;
    switch (this.mode) {
      case 'school': return ['1/4   Reach 10 km/h · W','2/4   '+(yz?'Hold Space + W, release Space and lean back ↓':'Hold W to lift'),
        '3/4   Hold a wheelie for 3 m','4/4   Ease off W and tap S to land'][this.stage]+best;
      case 'endless': return 'One wheel · Land to bank your distance'+best;
      case 'slow': return (this.started ? 'Keep rolling · '+((this.ticks-this.started)*TICK).toFixed(2)+' s' :
        'Wheelie through the 12 m lane · Slowest wins')+best;
      case 'stunt': return ['1/4   Lift the front wheel','2/4   Reach the green zone',
        yz?'3/4   Stand up · X':'3/4   Raise pitch to 60°','4/4   Land to bank ×3'][this.stage]+best;
      case 'landing': return 'Land in the green zone · '+Math.max(0,DRILLS.target-z-(yz ? this.wheelbase*Math.cos(yz.heading):.85)).toFixed(1)+' m to centre'+best;
      case 'slalom': {
        const next = GATES[b.course.nextGate];
        return (next ? 'Gate '+(b.course.nextGate+1)+'/6 · '+Math.ceil(next.z-z)+' m' : 'Finish')+
          ' · '+b.course.elapsed.toFixed(2)+' s'+(b.course.missed?' · Missed '+b.course.missed:best);
      }
      case 'ghost': return (this.replay?'Race your ghost':'Set your ghost')+' · '+Math.ceil(DRILLS.finish-z)+' m · '+this.seconds.toFixed(2)+' s'+best;
      default: return '';
    }
  }
}
