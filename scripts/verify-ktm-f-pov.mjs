import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createServer } from 'vite';
import * as T from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { KTM_F_ID, KTM_ID, LIMIT, usesManualGearbox } from '../src/game/ManualBike.ts';
import { PhysicsEngine } from '../src/game/PhysicsEngine.ts';
import { RIDER_CONFIGS } from '../src/game/Rider/RiderConfig.ts';
import {
  CockpitTFT,
  computeKtmFPovFov,
  computeKtmFPovPitch,
  computeTftState,
  KTM_F_POV,
  TFT_REDRAW_INTERVAL_SEC,
} from '../src/game/CockpitTFT.ts';

function projectPoint(pt, eye, camPitch, vfovDeg, aspect) {
  const dx = pt.x - eye.x;
  const dy = pt.y - eye.y;
  const dz = pt.z - eye.z;
  const sp = Math.sin(camPitch);
  const cp = Math.cos(camPitch);
  const fwd = dy * sp + dz * cp;
  const up = dy * cp - dz * sp;
  const right = -dx;
  assert.ok(fwd > 0.01, 'Point behind camera');
  const tv = Math.tan(T.MathUtils.degToRad(vfovDeg) * 0.5);
  const th = tv * aspect;
  return { x: right / (fwd * th), y: up / (fwd * tv), fwd };
}

// 1. Pure TFT telemetry state formatting, exact idle accuracy, & 30Hz throttle (no DOM)
{
  const off = computeTftState({ engineRunning: false, speedKmh: 95, gear: 4, rpm: 9200 });
  assert.equal(off.active, false);
  assert.equal(off.speedText, '');
  assert.equal(off.gearText, '');
  assert.equal(off.rpmRatio, 0);

  const normal = computeTftState({ engineRunning: true, speedKmh: 48.4, gear: 2, rpm: 5400 });
  assert.equal(normal.active, true);
  assert.equal(normal.speedText, '48');
  assert.equal(normal.unitText, 'km/h');
  assert.equal(normal.gearText, '2');
  assert.equal(normal.zone, 'normal');

  const high = computeTftState({ engineRunning: true, speedKmh: 102, gear: 4, rpm: Math.round(LIMIT * 0.82) });
  assert.equal(high.zone, 'high');

  const limiter = computeTftState({ engineRunning: true, speedKmh: 121, gear: 6, rpm: LIMIT });
  assert.equal(limiter.zone, 'limiter');
  assert.equal(limiter.rpmRatio, 1);

  // Verify exact idle 1850 settles accurately (no stale 1828 bucket) & 30Hz throttle avoids needless redraws
  const fakeMesh = new T.Mesh(new T.PlaneGeometry(1, 1), new T.MeshBasicMaterial());
  const tft = new CockpitTFT(fakeMesh);
  tft.update({ engineRunning: true, speedKmh: 0, gear: 1, rpm: 1828 }, 1.0);
  const after1828 = tft.getDrawCount();
  assert.equal(tft.getDisplayState().rpmText, '1,828 RPM');
  // 8ms later (< 33.3ms): throttled, should NOT redraw yet
  tft.update({ engineRunning: true, speedKmh: 0, gear: 1, rpm: 1842 }, 1.008);
  assert.equal(tft.getDrawCount(), after1828);
  // 35ms later (>= 33.3ms): exact settled idle 1,850 RPM flushes cleanly
  tft.update({ engineRunning: true, speedKmh: 0, gear: 1, rpm: 1850 }, 1.045);
  assert.equal(tft.getDrawCount(), after1828 + 1);
  assert.equal(tft.getDisplayState().rpmText, '1,850 RPM');
  // Repeating unchanged value causes zero extra redraws
  tft.update({ engineRunning: true, speedKmh: 0, gear: 1, rpm: 1850 }, 2.0);
  assert.equal(tft.getDrawCount(), after1828 + 1);
  tft.dispose();
  fakeMesh.geometry.dispose();
  console.log('PASS TFT telemetry exact idle 1,850 RPM, 30Hz throttle, no-redraw settle, and RPM zones');
}

// 2. POV V2 framing checks across aspect ratios & wheelie pitch
{
  assert.ok(KTM_F_POV.baseFovDeg >= 78 && KTM_F_POV.baseFovDeg <= 85, '16:9 FOV in 78..85 deg');
  assert.ok(KTM_F_POV.basePitchRad > -0.405, 'POV V2 must look less downward than stock -0.405 rad');
  const fov16x9 = computeKtmFPovFov(16 / 9, 0);
  const fov21x9 = computeKtmFPovFov(21 / 9, 0);
  const fov4x3 = computeKtmFPovFov(4 / 3, 0);
  assert.equal(fov16x9, KTM_F_POV.baseFovDeg);
  assert.equal(fov21x9, KTM_F_POV.baseFovDeg);
  assert.ok(fov4x3 > fov16x9 && fov4x3 <= KTM_F_POV.maxFovDeg, 'Narrower 4:3 widens vertical FOV cleanly');

  const eye = new T.Vector3(...KTM_F_POV.eyeOffset);
  const cfg = RIDER_CONFIGS[KTM_F_ID];
  const lGrip = new T.Vector3(...cfg.leftHandlebar);
  const rGrip = new T.Vector3(...cfg.rightHandlebar);
  const lEnd = new T.Vector3(0.368, 1.036, 0.160);
  const rEnd = new T.Vector3(-0.368, 1.036, 0.160);
  const pitch0 = computeKtmFPovPitch(0, 0);

  const lg16 = projectPoint(lGrip, eye, pitch0, fov16x9, 16 / 9);
  const rg16 = projectPoint(rGrip, eye, pitch0, fov16x9, 16 / 9);
  const le16 = projectPoint(lEnd, eye, pitch0, fov16x9, 16 / 9);
  const re16 = projectPoint(rEnd, eye, pitch0, fov16x9, 16 / 9);
  const barWidthPct = (re16.x - le16.x) * 50;
  const gripY = (lg16.y + 1) * 50;
  assert.ok(lg16.x > -1 && rg16.x < 1, 'Both grips visible in 16:9');
  assert.ok(barWidthPct >= 80 && barWidthPct <= 95, `16:9 bar span ${barWidthPct.toFixed(1)}%`);
  assert.ok(gripY >= 15 && gripY <= 38, `16:9 grip height ${gripY.toFixed(1)}%`);

  // 4:3 stays unclipped
  const lg43 = projectPoint(lGrip, eye, pitch0, fov4x3, 4 / 3);
  const rg43 = projectPoint(rGrip, eye, pitch0, fov4x3, 4 / 3);
  assert.ok(lg43.x > -0.98 && rg43.x < 0.98, 'Both grips visible in 4:3');

  // Wheelie compensation keeps road visible even at 50-55 deg wheelie angles & preserves near=0.06
  assert.equal(KTM_F_POV.near, 0.06, 'Preserve FOX first-person near plane 0.06');
  assert.ok(KTM_F_POV.wheelieCompensation >= 0.45 && KTM_F_POV.wheelieCompensation <= 0.55,
    `Wheelie coeff ${KTM_F_POV.wheelieCompensation} should stay near 0.49-0.51`);
  const w50 = computeKtmFPovPitch(T.MathUtils.degToRad(50), 0);
  const w55 = computeKtmFPovPitch(T.MathUtils.degToRad(55), 0);
  // Horizon vertical % from bottom at pitch angle p: 50% - tan(p) / tan(vFOV/2) * 50%
  const tv = Math.tan(T.MathUtils.degToRad(fov16x9) * 0.5);
  const hor50 = 50 - (Math.tan(w50) / tv) * 50;
  const hor55 = 50 - (Math.tan(w55) / tv) * 50;
  assert.ok(hor50 >= 30 && hor55 >= 25, `Road must remain clearly visible at 50/55deg: hor=${hor50.toFixed(1)}%/${hor55.toFixed(1)}%`);

  // Simulated 60 FPS wheelie + landing verifies touchdown impulse fires (lastBikePitch > 0)
  const sim = new PhysicsEngine();
  sim.setupRide(usesManualGearbox(KTM_F_ID), 'park');
  sim.setEngineRunning(true);
  let lastPitch = 0;
  let peakPitch = 0;
  let landingTriggered = false;
  let maxLandingImpulse = 0;
  for (let frame = 0; frame < 360; frame++) {
    // 2 physics ticks per 60 FPS frame
    for (let s = 0; s < 2; s++) {
      sim.update(1 / 120, {
        throttle: frame < 55,
        leanBack: frame < 55,
        clutch: frame < 30,
        rearBrake: false,
        steerLeft: false,
        steerRight: false,
      });
    }
    const st = sim.getState();
    peakPitch = Math.max(peakPitch, st.pitch);
    if (st.pitch === 0 && lastPitch > 0 && sim.yz) {
      landingTriggered = true;
      maxLandingImpulse = Math.max(maxLandingImpulse, Math.min(1, (sim.yz.contactSpeed || 0) * 0.45));
    }
    lastPitch = st.pitch;
  }
  assert.ok(peakPitch > 0.5, `60fps sim should wheelie (peak=${T.MathUtils.radToDeg(peakPitch).toFixed(1)}deg)`);
  assert.ok(landingTriggered && maxLandingImpulse > 0.05,
    `60fps landing trigger must fire (triggered=${landingTriggered}, impulse=${maxLandingImpulse.toFixed(3)})`);
  void TFT_REDRAW_INTERVAL_SEC;
  console.log(`PASS POV framing: 16:9 bar=${barWidthPct.toFixed(1)}% gripY=${gripY.toFixed(1)}% fov=${fov16x9} (4:3=${fov4x3.toFixed(1)}) hor50=${hor50.toFixed(1)}% hor55=${hor55.toFixed(1)}% landingImpulse=${maxLandingImpulse.toFixed(3)}`);
}

// 3. Real GLB cockpit mesh, UV orientation, steering lockstep, and other-bike isolation
globalThis.self = globalThis;
globalThis.window = globalThis;
globalThis.createImageBitmap = async () => ({ width: 4, height: 4, close() {} });
const vite = await createServer({ server: { middlewareMode: true }, appType: 'custom', optimizeDeps: { noDiscovery: true } });
const origLoad = GLTFLoader.prototype.load;
GLTFLoader.prototype.load = function (url, done, _progress, reject) {
  readFile(url.split('?')[0].replace(/^\//, '')).then(bytes =>
    this.parseAsync(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength), '')
  ).then(done, reject);
};

try {
  const { loadBikeModel } = await vite.ssrLoadModule('/src/game/BikeLoader.ts');

  const ktmf = await loadBikeModel(KTM_F_ID);
  const find = name => ktmf.bodyGroup.getObjectByName(name);
  const stem = ktmf.rig.front.parent.parent;
  const cockpit = find('Cockpit');
  const tftScreen = find('TftScreen');
  assert.ok(cockpit?.isMesh, 'KTM-F Cockpit mesh missing');
  assert.ok(tftScreen?.isMesh, 'KTM-F TftScreen mesh missing');
  assert.ok(ktmf.rig.tft, 'KTM-F BikeRig.tft controller missing');
  assert.equal(cockpit.parent, stem, 'Cockpit must be attached to SteeringPivot');
  assert.equal(tftScreen.parent, stem, 'TftScreen must be attached to SteeringPivot');

  // Verify TftScreen UV spans full [0, 1] and faces rider (-Z, +Y in bodyGroup space)
  const uv = tftScreen.geometry.attributes.uv;
  let uMin = Infinity, uMax = -Infinity, vMin = Infinity, vMax = -Infinity;
  for (let i = 0; i < uv.count; i++) {
    uMin = Math.min(uMin, uv.getX(i)); uMax = Math.max(uMax, uv.getX(i));
    vMin = Math.min(vMin, uv.getY(i)); vMax = Math.max(vMax, uv.getY(i));
  }
  assert.ok(uMin < 0.01 && uMax > 0.99 && vMin < 0.01 && vMax > 0.99, 'TftScreen UV must cover [0,1]');

  const p = new PhysicsEngine();
  p.setupRide(usesManualGearbox(KTM_F_ID), true);
  ktmf.rig.update(0, p, p.yz, ktmf.bikeGroup, ktmf.bodyGroup, ktmf.rider);
  ktmf.bikeGroup.updateMatrixWorld(true);

  const tftNormal = new T.Vector3().fromBufferAttribute(tftScreen.geometry.attributes.normal, 0)
    .transformDirection(tftScreen.matrixWorld);
  assert.ok(tftNormal.z < -0.5 && tftNormal.y > 0.3, `TftScreen must face rider, got ${tftNormal.toArray()}`);

  // Verify TFT width % in 16:9 from actual GLB vertices
  const pos = tftScreen.geometry.attributes.position;
  const eyeWorld = new T.Vector3(...KTM_F_POV.eyeOffset).applyMatrix4(ktmf.bodyGroup.matrixWorld);
  const eyeBody = new T.Vector3(...KTM_F_POV.eyeOffset);
  let nxMin = Infinity, nxMax = -Infinity;
  const vTmp = new T.Vector3();
  for (let i = 0; i < pos.count; i++) {
    vTmp.fromBufferAttribute(pos, i).applyMatrix4(tftScreen.matrixWorld);
    ktmf.bodyGroup.worldToLocal(vTmp);
    const pr = projectPoint(vTmp, eyeBody, computeKtmFPovPitch(0, 0), computeKtmFPovFov(16 / 9), 16 / 9);
    nxMin = Math.min(nxMin, pr.x);
    nxMax = Math.max(nxMax, pr.x);
  }
  const tftWidthPct = (nxMax - nxMin) * 50;
  assert.ok(tftWidthPct >= 15 && tftWidthPct <= 24, `Actual GLB TFT screen width ${tftWidthPct.toFixed(1)}% in 16:9`);
  void eyeWorld;

  // Verify Cockpit grip tube actually passes through RiderConfig left/right handlebar anchors!
  const cPos = cockpit.geometry.attributes.position;
  const cfg = RIDER_CONFIGS[KTM_F_ID];
  for (const key of ['leftHandlebar', 'rightHandlebar']) {
    const target = new T.Vector3(...cfg[key]);
    let closest = Infinity;
    for (let i = 0; i < cPos.count; i++) {
      vTmp.fromBufferAttribute(cPos, i).applyMatrix4(cockpit.matrixWorld);
      ktmf.bodyGroup.worldToLocal(vTmp);
      closest = Math.min(closest, vTmp.distanceTo(target));
    }
    assert.ok(closest < 0.025, `Cockpit grip surface too far from ${key}: ${(closest * 1000).toFixed(1)}mm`);
  }

  // Verify Cockpit & TftScreen rotate rigidly with steering + TFT telemetry updates safely in Node
  const tftBefore = tftScreen.matrixWorld.clone();
  const cockBefore = cockpit.matrixWorld.clone();
  p.steering = 0.75;
  ktmf.rig.update(0, p, p.yz, ktmf.bikeGroup, ktmf.bodyGroup, ktmf.rider);
  ktmf.bikeGroup.updateMatrixWorld(true);
  assert.equal(tftScreen.matrixWorld.equals(tftBefore), false, 'TftScreen must rotate with steering');
  assert.equal(cockpit.matrixWorld.equals(cockBefore), false, 'Cockpit must rotate with steering');

  // Verify TFT live telemetry state update & reset (no DOM)
  ktmf.rig.tft.update({ engineRunning: true, speedKmh: 76, gear: 3, rpm: 8400 });
  assert.equal(ktmf.rig.tft.getDisplayState().speedText, '76');
  assert.equal(ktmf.rig.tft.getDisplayState().gearText, '3');
  ktmf.rig.reset();
  assert.equal(ktmf.rig.tft.getDisplayState().active, false);

  ktmf.rig.dispose();
  ktmf.rider.dispose();

  // Verify non-KTM-F bike (ktm_exc_450) is untouched
  const ktm = await loadBikeModel(KTM_ID);
  assert.equal(ktm.rig.tft, undefined, 'ktm_exc_450 must NOT get KTM-F TFT');
  assert.equal(ktm.bodyGroup.getObjectByName('Cockpit'), undefined, 'ktm_exc_450 must NOT get KTM-F Cockpit');
  ktm.rig.dispose();
  ktm.rider.dispose();

  console.log(`PASS KTM-F GLB cockpit, TFT UV/orientation (width=${tftWidthPct.toFixed(1)}%), exact grip fit, steering lockstep, and KTM-EXC isolation`);
} finally {
  GLTFLoader.prototype.load = origLoad;
  delete globalThis.window;
  await vite.close();
}
