import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createServer } from 'vite';
import * as T from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { PhysicsEngine } from '../src/game/PhysicsEngine.ts';
import { PINK_ID, usesManualGearbox, TICK } from '../src/game/ManualBike.ts';

function verifyPinkTyre(mesh, radius) {
  // Sample the support of the actual knobs over a complete revolution.
  // The V3 positions are local to the axle in the GLB's XY plane.
  const p = mesh.geometry.attributes.position;
  const samples = [];
  for (let i = 0; i < 360; i++) {
    const angle = Math.PI * i / 180;
    const x = Math.cos(angle), y = Math.sin(angle);
    let reach = 0;
    for (let j = 0; j < p.count; j++) {
      reach = Math.max(reach, x * p.getX(j) + y * p.getY(j));
    }
    samples.push(reach);
  }
  const min = Math.min(...samples), max = Math.max(...samples);
  assert.ok(max - min < .0035 && Math.abs(max - radius) < .0005, mesh.name + ' runout');
}

export async function verifyRiggedBike(
  bikeId,
  modelRegex,
  label,
  minTyreTris = 80000,
  stanchionsOnSlider = false,
  expectedCategory = '4-Stroke',
) {
  // Exercise BikeLoader, the actual GLBs, contact points and cached scene clones.
  // Only replace HTTP and the browser's GPU texture decoder.
  globalThis.self = globalThis;
  globalThis.createImageBitmap = async () => ({width:4,height:4,close(){}});
  const vite = await createServer({server:{middlewareMode:true},appType:'custom',optimizeDeps:{noDiscovery:true}});
  const load = GLTFLoader.prototype.load;
  try {
    const { loadBikeModel } = await vite.ssrLoadModule('/src/game/BikeLoader.ts');
    const { getBikeConfig } = await vite.ssrLoadModule('/src/game/BikeConfigs.ts');
    const config = getBikeConfig(bikeId);
    assert.match(config.modelUrl, modelRegex);
    assert.equal(config.engineCategory, expectedCategory);
    globalThis.window = globalThis;
    GLTFLoader.prototype.load = function (url, done, _progress, reject) {
      readFile(url.split('?')[0].replace(/^\//,'')).then(bytes =>
        this.parseAsync(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),'')
      ).then(done,reject);
    };
    const parts = await loadBikeModel(bikeId);
    const {rig,bikeGroup:bike,bodyGroup:body,rider} = parts;
    const find = name => body.getObjectByName(name);
    assert.ok(find('FoxRider')?.isSkinnedMesh);
    assert.ok(rig && !parts.wheelRotationEffect);
    const p = new PhysicsEngine();
    p.setupRide(usesManualGearbox(bikeId),true);
    const update = dt => {
      rig.update(dt,p,p.yz,bike,body,rider);
      bike.updateMatrixWorld(true);
    };
    update(0);
    assert.equal(find('ForkSeals').parent, rig.front.parent.parent);
    assert.equal(find('Slider').parent, rig.front.parent);
    if (bikeId !== PINK_ID) {
      assert.ok(find('Slider').material.map, label + ' fork guard map');
      for (const part of ['Rim', 'Spokes', 'Hub', 'Disc', 'Track', 'Caliper', 'Adjuster', 'Sprocket', 'SprocketHardware']) {
        for (const side of ['Front', 'Rear']) {
          const obj = find(side + part);
          if (!obj) continue;
          const colors = obj.geometry.attributes.color;
          if (colors) {
            for (let i = 0; i < colors.count; i++) {
              const r = colors.getX(i), g = colors.getY(i), b = colors.getZ(i);
              assert.ok(!(r > .35 && b > .22 && g < Math.min(r, b) * .75), `${label} ${side}${part} pink vertex color (${r},${g},${b})`);
            }
          }
          const c = obj.material.color;
          if (c) {
            assert.ok(!(c.r > .35 && c.b > .22 && c.g < Math.min(c.r, c.b) * .75), `${label} ${side}${part} pink material color`);
          }
        }
      }
    }
    if (bikeId === PINK_ID) {
      verifyPinkTyre(find('FrontTyre'), .2979);
      verifyPinkTyre(find('RearTyre'), .2793);
      assert.ok(find('Swingarm').material.map && find('Slider').material.map);
      const camera = new T.PerspectiveCamera();
      for (const name of ['Steering','Frame']) {
        const lod = find(name+'LOD');
        assert.ok(lod.isLOD && lod.levels.length===2);
        const near = find(name), far = find(name+'Far');
        assert.ok(far.geometry.index.count < .5 * near.geometry.index.count);
        for (const distance of [1, 8, 1]) {
          lod.getWorldPosition(camera.position);
          camera.position.z += distance;
          camera.updateMatrixWorld();
          lod.update(camera);
          assert.equal(near.visible,distance===1);
          assert.equal(far.visible,!near.visible);
          assert.ok(near.matrixWorld.equals(far.matrixWorld));
        }
      }
    }
    const chain = find('RearChain');
    const chainStart = chain.instanceMatrix.array.slice();
    for (const [side,wheel] of [['Front',rig.front],['Rear',rig.rear]]) {
      for (const name of ['Tyre','Rim','Spokes','Disc','Hub','Track','Nipples','Channel']) {
        assert.equal(find(side+name).parent,wheel);
      }
      for (const name of ['Axle','Caliper','Spindle','Bracket',side==='Rear'?'Adjuster':'GuardCuff']) {
        assert.equal(find(side+name).parent,wheel.parent);
      }
      const tyre = find(side+'Tyre');
      assert.ok(tyre.geometry.index.count/3>minTyreTris && tyre.material.map && tyre.material.normalMap);
    }
    assert.equal(find('RearSprocket').parent,rig.rear);
    assert.equal(find('RearSprocketHardware').parent,rig.rear);
    assert.equal(chain.parent,rig.rear.parent);
    const stanchionParent = stanchionsOnSlider ? rig.front.parent : rig.front.parent.parent;
    assert.equal(find('LeftStanchion').parent, stanchionParent);
    assert.equal(find('RightStanchion').parent, stanchionParent);
    p.speed = 8;
    p.steering = .8;
    p.yz.fork = .064;
    p.yz.shock = .056;
    const before = find('LeftHand').getWorldPosition(new T.Vector3());
    update(0);
    assert.ok(before.distanceTo(find('LeftHand').getWorldPosition(new T.Vector3()))>.02);
    const fixed = ['FrontCaliper','RearCaliper','FrontAxle','RearAxle','Steering','Swingarm'];
    const moving = ['FrontTyre','RearTyre','FrontDisc','RearDisc','FrontTrack','RearTrack','RearSprocket'];
    const start = new Map([...fixed,...moving].map(name=>[name,find(name).matrixWorld.clone()]));
    update(.05);
    for (const [name,matrix] of start) assert.equal(matrix.equals(find(name).matrixWorld),fixed.includes(name),name);
    assert.notDeepEqual(chain.instanceMatrix.array,chainStart);
    const other = await loadBikeModel(bikeId);
    assert.equal(other.rig.rear.rotation.x,0);
    assert.notEqual(other.bodyGroup.getObjectByName('RearChain'),chain);
    other.rig.dispose();
    other.rider.dispose();

    p.steering = p.yz.fork = p.yz.shock = 0;
    let worst = 0;
    const point = new T.Vector3();
    for (const angle of [0,.4,1.1]) {
      p.pitch = angle;
      p.yz.fork = angle ? -.025 : .04;
      p.yz.shock = angle ? .056 : -.02;
      for (let sample=0;sample<16;sample++) {
        update(.0145);
        for (const name of angle ? ['RearTyre'] : ['FrontTyre','RearTyre']) {
          const mesh = find(name), pos = mesh.geometry.attributes.position;
          let min = Infinity;
          for (let i=0;i<pos.count;i++) min = Math.min(min,point.fromBufferAttribute(pos,i).applyMatrix4(mesh.matrixWorld).y);
          worst = Math.max(worst,Math.abs(min));
        }
      }
    }
    assert.ok(worst < (bikeId === PINK_ID ? .004 : .012),'Tyre contact error '+worst);
    p.reset();
    rig.reset();
    assert.deepEqual(chain.instanceMatrix.array,chainStart);
    let peak = 0;
    for (let i=0;i<480;i++) {
      p.update(TICK,{throttle:i<108,leanBack:i<108,clutch:i<60,rearBrake:false,steerLeft:false,steerRight:false});
      update(TICK);
      peak = Math.max(peak,p.pitch);
    }
    assert.ok(peak>.8 && p.pitch===0 && p.yz.lastScore>0);
    rig.dispose();
    rider.dispose();
    console.log(`PASS ${label} wheels, brakes, steering, drive, clone, wheelie and landing. Max contact error (mm)`,worst*1000);
  } finally {
    GLTFLoader.prototype.load = load;
    delete globalThis.window;
    await vite.close();
  }
}
