import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import * as T from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

// Node has no image decoder. Leave geometry, skin, clones and controller intact.
export async function verifyKit(StickRider, configs) {
  const load = GLTFLoader.prototype.loadAsync;
  globalThis.self = globalThis;
  globalThis.createImageBitmap = async () => ({ width: 4, height: 4, close() {} });
  globalThis.window = globalThis;
  GLTFLoader.prototype.loadAsync = async function (url) {
    assert.match(url, /fox_rider_v2\.glb/);
    const bytes = await readFile('src/assets/glbmodel/rider/fox_rider_v2.glb');
    return this.parseAsync(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength), '');
  };
  try {
    const riders = Object.values(configs).map(config => new StickRider(config, 0));
    await Promise.all(riders.map(r => r.ready));
    const mesh = riders[0].group.getObjectByName('FoxRider');
    assert.ok(mesh?.isSkinnedMesh);
    assert.equal(mesh.skeleton.bones.length, 36);
    assert.ok(mesh.material.map && mesh.material.normalMap);
    assert.notEqual(mesh.skeleton.bones[0], riders[1].group.getObjectByName('FoxRider').skeleton.bones[0]);
    const { position, skinWeight } = mesh.geometry.attributes;
    const point = new T.Vector3();
    const weights = new T.Vector4();
    const positions = new Map();
    const welded = [];
    for (let i = 0; i < position.count; i++) {
      const key = point.fromBufferAttribute(position, i).toArray().join(',');
      if (!positions.has(key)) positions.set(key, positions.size);
      welded.push(positions.get(key));
      assert.ok(Math.abs(weights.fromBufferAttribute(skinWeight, i).manhattanLength()-1) < 1e-5);
    }
    const index = mesh.geometry.index.array;
    const counts = new Map();
    for (let i = 0; i < index.length; i += 3) {
      for (let j = 0; j < 3; j++) {
        const a = welded[index[i+j]], b = welded[index[i+(j+1)%3]];
        assert.notEqual(a, b);
        const key = Math.min(a,b)*positions.size + Math.max(a,b);
        counts.set(key, (counts.get(key) ?? 0)+1);
      }
    }
    for (const n of counts.values()) assert.equal(n, 2, 'Open or non-manifold edge');
    console.log('PASS FOX V2', index.length/3, 'triangles, closed shells, normalized skin and independent clones');

    const stem = new T.Vector3(0, .86, .369);
    const rake = new T.Vector3(0, 1, -.505).normalize();
    let maxError = 0;
    for (const [i, [id, cfg]] of Object.entries(configs).entries()) {
      const r = riders[i];
      const body = new T.Group();
      body.add(r.group);
      body.position.set(-21, 5, 73);
      const v = a => new T.Vector3().fromArray(a);
      const peg = [v(cfg.leftFootPeg), v(cfg.rightFootPeg)];
      const get = name => r.group.getObjectByName(name);
      const test = (pitch, roll, standing, lean, steer) => {
        body.rotation.set(-pitch, .8, roll, 'YXZ');
        const grips = [v(cfg.leftHandlebar),v(cfg.rightHandlebar)]
          .map(p => p.sub(stem).applyAxisAngle(rake, steer).add(stem));
        r.ride({ standing, lean }, pitch, roll, grips);
        body.updateMatrixWorld(true);
        for (const [k, suffix] of ['L','R'].entries()) {
          for (const [name, target] of [['Grip_', grips[k]], ['Sole_', peg[k]]]) {
            get(name+suffix).getWorldPosition(point);
            maxError = Math.max(maxError, body.worldToLocal(point).distanceTo(target));
            assert.ok(maxError < .00001, id+' lost '+name+suffix);
          }
        }
      };
      for (const stand of [0, .5, 1]) {
        for (const lean of [-1, 0, 1]) {
          for (const turn of [-1, 0, 1]) test(stand, turn*.5, stand, lean, turn*.27);
        }
      }
      if (id === 'ktm_exc_450') {
        // Compare the actual exported surface in shin space, from cuff to sole.
        // A correct peg marker alone cannot detect a boot folding at the ankle.
        const kit = get('FoxRider');
        const { skinIndex } = kit.geometry.attributes;
        const local = new T.Vector3();
        for (const side of ['L', 'R']) {
          const foot = kit.skeleton.bones.indexOf(get('Foot_'+side));
          const shin = get('Shin_'+side);
          const vertices = [];
          const panel = kit.skeleton.bones.indexOf(get('Knee_'+side));
          const kneeVertices = [];
          const bounds = new T.Box3();
          for (let k = 0; k < position.count; k++) {
            if (skinIndex.getX(k) === panel || skinIndex.getY(k) === panel) kneeVertices.push(k);
            if (skinIndex.getX(k) !== foot) continue;
            assert.equal(skinWeight.getX(k), 1, 'Boot must be rigid');
            vertices.push(k);
            bounds.expandByPoint(local.fromBufferAttribute(position,k));
          }
          assert.ok(bounds.max.y > .67 && bounds.min.y < .33 && bounds.max.z > 0,
            'Rigid shell must include cuff, sole and toe');
          const shinIndex = kit.skeleton.bones.indexOf(shin);
          const bind = kit.skeleton.boneInverses[shinIndex];
          for (let step = 0; step <= 10; step++) {
            test(.9, 0, step/10, 1, 0);
            const toShin = shin.matrixWorld.clone().invert().multiply(kit.matrixWorld);
            for (const k of vertices) {
              kit.getVertexPosition(k, point).applyMatrix4(toShin);
              local.fromBufferAttribute(position,k).applyMatrix4(bind);
              assert.ok(point.distanceTo(local) < 1e-5, 'Boot deformed relative to shin');
            }
            const knee = shin.getWorldPosition(new T.Vector3());
            const upper = get('Thigh_'+side).getWorldPosition(new T.Vector3()).sub(knee);
            const lower = get('Foot_'+side).getWorldPosition(new T.Vector3()).sub(knee);
            // Sample the trouser silhouette just below the joint. This catches
            // both a bulging knee and a pinched panel as the leg straightens.
            const down = lower.clone().normalize();
            const normal = new T.Vector3(-1,0,0).applyQuaternion(body.quaternion).cross(down).normalize();
            let depth = -Infinity;
            for (const k of kneeVertices) {
              kit.getVertexPosition(k, point).applyMatrix4(kit.matrixWorld).sub(knee);
              if (Math.abs(point.dot(down)-.04) < .008) depth = Math.max(depth, point.dot(normal));
            }
            assert.ok(depth > .045 && depth < .072, 'Knee panel depth '+depth+' m');
            const angle = T.MathUtils.radToDeg(upper.angleTo(lower));
            if (step === 0) assert.ok(angle > 85 && angle < 90, 'Seated knee angle '+angle);
            if (step === 10) assert.ok(Math.abs(angle-136) < 2, 'Standing knee angle '+angle);
          }
        }
        console.log('PASS KTM EXC 450 rigid boots, seated and standing wheelie');
      }
      if (id === 'fantic_xxf_450') {
        const previous = new T.Quaternion(), next = previous.clone();
        for (let j = -1000; j <= 1000; j++) {
          test(0, 0, 0, j/1000, 0);
          get('Forearm_L').getWorldQuaternion(next);
          if (j > -1000) assert.ok(previous.angleTo(next) < .01, 'Forearm flipped at '+j);
          previous.copy(next);
        }
        r.poseArcade(0, 0);
        r.poseArcade(0, 0, 0, 0, 5, .05);
        const neutral = get('Pelvis').position.z;
        r.poseArcade(0, 0, 0, 0, 6, .05);
        assert.ok(get('Pelvis').position.z < neutral);
        r.poseArcade(0, 0, 0, 0, 5, .05);
        assert.ok(get('Pelvis').position.z > neutral);
        const target = v([.2,1.15,.12]);
        r.setSkillPose({ leftHandTarget: target });
        assert.ok(get('LeftHand').position.distanceTo(target) < 1e-5);
        r.setSkillPose(null);
        test(0,0,0,0,0);
        const skinned = get('FoxRider');
        const before = skinned.getVertexPosition(35, point).clone();
        r.setCrashPose(1);
        body.updateMatrixWorld(true);
        assert.ok(get('LeftHand').position.distanceTo(v(cfg.leftHandlebar)) > .05);
        r.setCrashPose(0);
        body.updateMatrixWorld(true);
        assert.ok(skinned.getVertexPosition(35, point).distanceTo(before) < 1e-5);
      }
      r.dispose();
    }
    console.log('PASS V2 lean sweep, steering, skills and recovery. Max anchor error (mm)', maxError*1000);
  } finally {
    GLTFLoader.prototype.loadAsync = load;
    delete globalThis.window;
    delete globalThis.self;
    delete globalThis.createImageBitmap;
  }
}
