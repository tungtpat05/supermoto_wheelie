import assert from 'node:assert/strict';
import { readFile, readdir } from 'node:fs/promises';
import { createServer } from 'vite';
import * as T from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { PhysicsEngine } from '../src/game/PhysicsEngine.ts';
import { GATES, TICK, PAD, FANTIC_ID } from '../src/game/ManualBike.ts';
import { WheelieHistoryTracker } from '../src/game/WheelieHistory.ts';

const defaults = { throttle:false, rearBrake:false, steerLeft:false, steerRight:false };
function create() {
  const p = new PhysicsEngine(() => .25);
  p.setupRide(true, true);
  return p;
}
function step(p, controls, ticks = 1) {
  for (let i=0; i<ticks; i++) p.update(TICK, {...defaults, ...controls});
}
const gas = { throttle:true };
const normal = create();
step(normal, gas, 600);
assert.ok(normal.speed > 10 && normal.speed < 12);
assert.equal(normal.pitch, 0, 'Throttle alone must not lift on level tarmac');
normal.yz.shift(1);
step(normal,gas,230);
assert.equal(normal.yz.gear,2);
assert.ok(normal.speed > 14);
const incoming = normal.speed;
normal.setEngineRunning(false);
step(normal,{},12);
assert.ok(normal.speed < incoming && normal.speed > incoming*.9, 'Ignition must not stop the bike instantly');
step(normal,{frontBrake:true},300);
assert.equal(normal.speed,0);
console.log('PASS throttle, limiter, shift, ignition coast and front brake');

function attempt(fps,release,brake = false) {
  const p = create(), history = new WheelieHistoryTracker(), records = [];
  let peak = 0, remainder = 0;
  for (let frame=0;frame<fps*5;frame++) {
    const t = frame/fps;
    remainder += 1/fps;
    while (remainder >= TICK-1e-10) {
      const state = p.update(TICK,{...defaults,clutch:t<.5,throttle:t<release,leanBack:t<release,
        rearBrake:brake && t>=release && t<release+.2});
      const score = history.update(state,true);
      if (score !== null) records.push(score);
      peak = Math.max(peak,state.pitchDeg);
      remainder -= TICK;
    }
  }
  return {peak, records, crash:p.isCrashed, score:p.yz.lastScore, hold:p.yz.bestHold};
}
const reference = attempt(30,.9);
assert.ok(reference.peak > 48 && reference.records.length === 1 && reference.score > 100 && reference.hold > .5);
for (const fps of [60,120]) assert.deepEqual(attempt(fps,.9),reference);
assert.ok(attempt(60,1.2).crash);
assert.equal(attempt(60,1.2).records.length,0);
assert.ok(attempt(60,1,true).peak < attempt(60,1).peak);
console.log('PASS repeatable 30/60/120 FPS, balance, touchdown, recovery and loop out',reference);

const slalom = create();
for (const gate of GATES) {
  slalom.positionZ = gate.z - .01;
  slalom.positionX = gate.x;
  slalom.speed = 8;
  step(slalom,gas);
}
assert.equal(slalom.yz.gates,6);
const finish = slalom.yz.elapsed;
step(slalom,{steerLeft:true},120);
assert.ok(finish > 0 && slalom.yz.elapsed === finish, 'Timer must stop at last gate');
assert.ok(slalom.positionX > 0 && slalom.yz.heading > 0 && slalom.roll < 0);
slalom.positionX = PAD.right;
step(slalom,gas);
assert.ok(slalom.isCrashed);
slalom.reset();
assert.equal(slalom.yz.gates,0);
assert.equal(slalom.yz.gear,1);
console.log('PASS gate progression, turning, barrier and reset');

// Real geometry and transforms, with GPU-only texture decoding stubbed.
globalThis.self = globalThis;
globalThis.createImageBitmap = async () => ({ width:4, height:4, close(){} });
globalThis.document = { createElement: () => ({ getContext: () => ({fillText(){},fillRect(){}}) }) };
const vite = await createServer({server:{ middlewareMode:true }, appType:'custom',optimizeDeps:{noDiscovery:true}});
try {
  const { BIKES_DATABASE, DEFAULT_BIKE_ID } = await vite.ssrLoadModule('/src/game/BikeConfigs.ts');
  assert.equal(DEFAULT_BIKE_ID, FANTIC_ID);
  const config = BIKES_DATABASE.find(b => b.id === DEFAULT_BIKE_ID);
  assert.equal(config.engineCategory, '4-Stroke');
  const data = await readFile('src/assets/glbmodel/rigged/fantic_xxf_450.glb');
  const loader = new GLTFLoader();
  const {scene:root} = await loader.parseAsync(data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength),'');
  const assets = async folder => (await readdir('src/assets/glbmodel/'+folder))
    .filter(name => name.endsWith('.glb')).map(name => name.slice(0,-4)).sort();
  assert.deepEqual(BIKES_DATABASE.map(b=>b.id).sort(), (await assets('bike')).filter(id=>id!=='human_sample'));
  const { HELMETS_DATABASE } = await vite.ssrLoadModule('/src/game/Rider/HelmetConfig.ts');
  assert.deepEqual(HELMETS_DATABASE.map(h=>h.id).sort(),await assets('helmet'));
  const triangles = root.children.reduce((n,o) => n+(o.geometry ? o.geometry.index.count/3 : 0),0);
  assert.ok(triangles > 100000);
  const { BikeRig } = await vite.ssrLoadModule('/src/game/BikeRig.ts');
  const { StickRider } = await vite.ssrLoadModule('/src/game/Rider/StickRider.ts');
  const { getRiderConfig } = await vite.ssrLoadModule('/src/game/Rider/RiderConfig.ts');
  const { StuntPark } = await vite.ssrLoadModule('/src/game/StuntPark.ts');
  const park = new StuntPark();
  park.dispose();
  const { RoadMarkers } = await vite.ssrLoadModule('/src/game/RoadMarkers.ts');
  const { Scenery } = await vite.ssrLoadModule('/src/game/Scenery.ts');
  for (const map of ['park','mountain','field']) {
    for (const mode of ['slow','landing','slalom','ghost','free']) {
      const markers = new RoadMarkers(map,mode);
      markers.update(0); markers.update(5); markers.dispose();
    }
    if (map !== 'park') {
      const view = new Scenery(map);
      for (const z of [0,500,12000,-10,0]) {
        view.update(z);
        assert.equal(view.group.children.length,9);
      }
      view.dispose();
    }
  }
  const r = new StickRider(getRiderConfig(config.id),config.color,true);
  const body = new T.Group(), bike = new T.Group();
  bike.add(body); body.add(root,r.group);
  root.position.y = config.modelTransform.offsetY;
  root.rotation.y = config.modelTransform.rotationY;
  const rig = new BikeRig(root, body, FANTIC_ID);
  const p = create();
  const tmp = new T.Vector3();
  p.speed = 10; p.steering = .7; p.yz.fork = .03; p.yz.shock = .02;
  rig.update(0,p,p.yz,bike,body,r);
  bike.updateMatrixWorld(true);
  for (const [side, wheel, offset] of [['Front', rig.front, .04742], ['Rear', rig.rear, -.05292]]) {
    const disc = body.getObjectByName(side+'Disc');
    const brake = body.getObjectByName(side+'Caliper');
    assert.equal(disc.parent,wheel);
    assert.equal(brake.parent,wheel.parent);
    const rotorPose = disc.matrixWorld.clone(), fixedPose = brake.matrixWorld.clone();
    rig.update(.08,p,p.yz,bike,body,r);
    bike.updateMatrixWorld(true);
    assert.ok(!disc.matrixWorld.equals(rotorPose));
    assert.ok(brake.matrixWorld.equals(fixedPose));
    const center = new T.Box3().setFromObject(disc,true).getCenter(new T.Vector3());
    assert.ok(center.distanceTo(wheel.localToWorld(new T.Vector3(offset,0,0))) < .0005);
  }
  p.steering = p.yz.fork = p.yz.shock = 0;
  let largest = 0;
  for(const pitch of [0,.3,.6,Math.PI/4,1,1.3]) {
    p.pitch = pitch; p.speed = 12; p.yz.shock = pitch * .022;
    p.yz.standing = pitch > .5 ? 1 : 0;
    rig.update(1/30,p,p.yz,bike,body,r);
    bike.updateMatrixWorld(true);
    for(const joint of pitch ? [rig.rear] : [rig.rear,rig.front]) {
      const mesh = joint.children[0];
      const pos = mesh.geometry.attributes.position;
      let min = Infinity;
      for (let i=0;i<pos.count;i++) min = Math.min(min,tmp.fromBufferAttribute(pos,i).applyMatrix4(mesh.matrixWorld).y);
      largest = Math.max(largest,Math.abs(min));
      assert.ok(Math.abs(min)<.012, 'Unexpected tyre gap '+min);
    }
    assert.ok(r.helmetAnchor.getWorldPosition(tmp).y > .65);
  }
  assert.notEqual(rig.rear.rotation.x,0);
  r.setCrashPose(1); r.setCrashPose(0); r.dispose(); rig.dispose();
  console.log('PASS rider, park, GLB hierarchy, wheel rotation and tyre contact',triangles,'triangles, max gap (mm)',largest*1000);
} finally { await vite.close(); }
