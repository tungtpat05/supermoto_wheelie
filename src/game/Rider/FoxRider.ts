import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';
import foxRiderUrl from '../../assets/glbmodel/rider/fox_rider_v2.glb?url';
import { solveTwoBoneIK } from './RiderIK';
import type { RiderBikeConfig } from './RiderConfig';

export interface RiderSkillPose {
  /** Extra offset of pelvis/hips from bike-local seat target (meters). */
  pelvisOffset?: THREE.Vector3;
  /** Additional torso forward/backward lean in radians (+ = forward crouch). */
  torsoLean?: number;
  /** Additional lateral torso lean in radians (+ = rider's left). */
  torsoRoll?: number;
  /** Additional head pitch offset in radians. */
  headPitch?: number;
  /** Relative offset or absolute target override for left/right hands. */
  leftHandOffset?: THREE.Vector3;
  rightHandOffset?: THREE.Vector3;
  leftHandTarget?: THREE.Vector3;
  rightHandTarget?: THREE.Vector3;
  /** Relative offset or absolute target override for left/right feet. */
  leftFootOffset?: THREE.Vector3;
  rightFootOffset?: THREE.Vector3;
  leftFootTarget?: THREE.Vector3;
  rightFootTarget?: THREE.Vector3;
}

export interface RiderFrameInput {
  pitch: number;
  roll: number;
  standing: number;
  lean: number;
  fall: number;
  inertia?: number;
  grips: THREE.Vector3[];
  skill?: RiderSkillPose | null;
}

interface LoadedRiderTemplate {
  scene: THREE.Group;
}

const loader = new GLTFLoader();
let cachedTemplate: Promise<LoadedRiderTemplate> | null = null;
const fpvGeometryCache = new WeakMap<THREE.BufferGeometry, THREE.BufferGeometry>();

const FPV_HIDDEN_BONES = new Set([
  'Hips',
  'Lumbar',
  'Spine',
  'Chest',
  'Clavicle_L',
  'Clavicle_R',
  'Neck',
  'HelmetPivot',
]);
const FPV_HIDDEN_WEIGHT_THRESHOLD = 0.2;

/** Builds (and caches) a lightweight alternate geometry sharing all vertex
 * attributes with the template while dropping triangles weighted onto the
 * torso/neck/clavicle/pelvis bones so arms, gloved hands and lower body stay intact. */
function getFirstPersonGeometry(mesh: THREE.SkinnedMesh): THREE.BufferGeometry | null {
  const source = mesh.geometry;
  const cached = fpvGeometryCache.get(source);
  if (cached) return cached;

  const index = source.getIndex();
  const skinIndex = source.getAttribute('skinIndex');
  const skinWeight = source.getAttribute('skinWeight');
  if (!index || !skinIndex || !skinWeight || !mesh.skeleton?.bones.length || source.groups.length > 0) {
    return null;
  }

  const bones = mesh.skeleton.bones;
  const hiddenBone = new Uint8Array(bones.length);
  let hasHiddenBone = false;
  for (let i = 0; i < bones.length; i++) {
    if (FPV_HIDDEN_BONES.has(bones[i].name)) {
      hiddenBone[i] = 1;
      hasHiddenBone = true;
    }
  }
  if (!hasHiddenBone) return null;

  const vertCount = skinIndex.count;
  const hiddenVert = new Uint8Array(vertCount);
  const weightScale = skinWeight.normalized
    ? skinWeight.array instanceof Uint8Array ? 1 / 255
      : skinWeight.array instanceof Uint16Array ? 1 / 65535
        : 1
    : 1;
  for (let v = 0; v < vertCount; v++) {
    let hideWeight = 0;
    for (let k = 0; k < 4; k++) {
      const boneIdx = Math.round(skinIndex.getComponent(v, k));
      if (boneIdx >= 0 && boneIdx < hiddenBone.length && hiddenBone[boneIdx]) {
        hideWeight += skinWeight.getComponent(v, k) * weightScale;
      }
    }
    if (hideWeight >= FPV_HIDDEN_WEIGHT_THRESHOLD) hiddenVert[v] = 1;
  }

  const kept: number[] = [];
  const triCount = Math.floor(index.count / 3);
  for (let t = 0; t < triCount; t++) {
    const i0 = index.getX(t * 3);
    const i1 = index.getX(t * 3 + 1);
    const i2 = index.getX(t * 3 + 2);
    if (!hiddenVert[i0] && !hiddenVert[i1] && !hiddenVert[i2]) {
      kept.push(i0, i1, i2);
    }
  }
  if (kept.length === 0 || kept.length === index.count) return null;

  const fpv = new THREE.BufferGeometry();
  for (const name of Object.keys(source.attributes)) {
    fpv.setAttribute(name, source.attributes[name]);
  }
  fpv.setIndex(
    vertCount > 65535
      ? new THREE.Uint32BufferAttribute(kept, 1)
      : new THREE.Uint16BufferAttribute(kept, 1),
  );
  fpvGeometryCache.set(source, fpv);
  return fpv;
}

function loadTemplate(): Promise<LoadedRiderTemplate> {
  if (!cachedTemplate) {
    cachedTemplate = loader.loadAsync(foxRiderUrl).then(gltf => {
      gltf.scene.traverse(node => {
        if ((node as THREE.Mesh).isMesh) {
          const mesh = node as THREE.Mesh;
          mesh.castShadow = true;
          mesh.receiveShadow = true;
          mesh.frustumCulled = false;
          const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
          mats.forEach(mat => {
            if (mat instanceof THREE.MeshStandardMaterial) {
              mat.roughness = Math.max(0.25, mat.roughness);
              mat.envMapIntensity = 1.0;
            }
          });
        }
      });
      return { scene: gltf.scene };
    }).catch(err => {
      cachedTemplate = null;
      throw err;
    });
  }
  return cachedTemplate;
}

const V = THREE.Vector3;
const Q = THREE.Quaternion;
const X = new V(1, 0, 0);
const tilt = (pitch: number, roll = 0, yaw = 0) =>
  new Q().setFromEuler(new THREE.Euler(pitch, yaw, roll, 'YXZ'));

/** Bind and posed transforms in rider space. Deltas are absolute rotations
 * from bind, independent of the orientation Blender assigned to each bone. */
class Joint {
  readonly rest = new V();
  readonly bind = new Q();
  readonly point = new V();
  readonly delta = new Q();
  readonly rotation = new Q();

  readonly bone: THREE.Bone;
  readonly parent?: Joint;

  constructor(bone: THREE.Bone, parent?: Joint) {
    this.bone = bone;
    this.parent = parent;
    bone.getWorldPosition(this.rest);
    bone.getWorldQuaternion(this.bind).normalize();
    bone.scale.setScalar(1);
  }

  place(rotation: THREE.Quaternion, origin?: THREE.Vector3) {
    this.delta.copy(rotation);
    this.rotation.multiplyQuaternions(rotation, this.bind);
    const parent = this.parent;
    if (!parent) {
      this.point.copy(origin ?? this.rest);
      this.bone.position.copy(this.point);
      this.bone.quaternion.copy(this.rotation);
      return;
    }
    const inverse = this.bone.quaternion.copy(parent.rotation).invert();
    if (origin) this.point.copy(origin);
    else this.point.subVectors(this.rest, parent.rest).applyQuaternion(parent.delta).add(parent.point);
    this.bone.position.subVectors(this.point, parent.point).applyQuaternion(inverse);
    inverse.multiply(this.rotation);
  }
}

export interface RiderContacts {
  pelvis: THREE.Group;
  leftUpperArm: THREE.Group;
  leftForearm: THREE.Group;
  leftHand: THREE.Group;
  rightUpperArm: THREE.Group;
  rightForearm: THREE.Group;
  rightHand: THREE.Group;
  leftFoot: THREE.Group;
  rightFoot: THREE.Group;
}

function segment(group: THREE.Group, a: THREE.Vector3, b: THREE.Vector3) {
  group.position.copy(a).lerp(b, .5);
  group.quaternion.setFromUnitVectors(THREE.Object3D.DEFAULT_UP, new V().subVectors(b, a).normalize());
}

// Use the pole only to locate the elbow/knee. A shortest-arc swing from
// bind avoids the axial flip when a forearm passes through the pole.
function swing(a: Joint, b: Joint, from: THREE.Vector3, to: THREE.Vector3) {
  return new Q().setFromUnitVectors(
    new V().subVectors(b.rest, a.rest).normalize(), new V().subVectors(to, from).normalize(),
  );
}

function anchor(target: THREE.Vector3, end: Joint, contact: Joint, rotation: THREE.Quaternion) {
  return new V().subVectors(end.rest, contact.rest).applyQuaternion(rotation).add(target);
}

export class FoxRider {
  private readonly joints: Record<string, Joint> = {};
  private readonly mount = new THREE.Group();
  private readonly fpvMeshes: Array<{
    mesh: THREE.SkinnedMesh;
    fullGeometry: THREE.BufferGeometry;
    fpvGeometry: THREE.BufferGeometry;
  }> = [];
  private firstPerson = false;

  static async create(helmet: THREE.Group) {
    const { scene } = await loadTemplate();
    return new FoxRider(SkeletonUtils.clone(scene) as THREE.Group, helmet);
  }

  public readonly root: THREE.Group;

  constructor(root: THREE.Group, helmet: THREE.Group) {
    this.root = root;
    root.updateMatrixWorld(true);
    root.traverse(node => {
      if (node instanceof THREE.Bone) {
        this.joints[node.name] = new Joint(node, this.joints[node.parent!.name]);
      } else if (node instanceof THREE.SkinnedMesh) {
        const fpvGeometry = getFirstPersonGeometry(node);
        if (fpvGeometry) {
          this.fpvMeshes.push({ mesh: node, fullGeometry: node.geometry, fpvGeometry });
        }
      }
    });
    const head = this.joints.HelmetPivot;
    const inverse = head.bind.clone().invert();
    this.mount.name = 'FoxHelmetMount';
    this.mount.position.set(0, .076, .048).applyQuaternion(inverse);
    this.mount.quaternion.copy(inverse);
    head.bone.add(this.mount);
    helmet.position.setScalar(0);
    helmet.quaternion.identity();
    this.mount.add(helmet);
  }

  setFirstPerson(enabled: boolean) {
    if (this.firstPerson === enabled) return;
    this.firstPerson = enabled;
    for (const entry of this.fpvMeshes) {
      entry.mesh.geometry = enabled ? entry.fpvGeometry : entry.fullGeometry;
    }
  }

  pose(config: RiderBikeConfig, input: RiderFrameInput, contacts?: RiderContacts) {
    const { pitch, roll, skill, grips } = input;
    const fall = THREE.MathUtils.clamp(input.fall, 0, 1);
    const stand = THREE.MathUtils.clamp(input.standing, 0, 1) * (1 - fall);
    const lean = THREE.MathUtils.clamp(input.lean, -1, 1);
    const inertia = (input.inertia ?? 0) * (1-fall);
    const j = this.joints;
    const seat = new V().fromArray(config.seat);
    seat.x -= roll * .032;
    seat.y += stand * .193;
    seat.z += stand * .045 - lean * .045 - inertia*.009;
    if (skill?.pelvisOffset) seat.add(skill.pelvisOffset);
    contacts?.pelvis.position.copy(seat);
    const hips = seat.add(new V(0, .085, -.014));
    const bank = -roll * .22 + (skill?.torsoRoll ?? 0);
    // Reach forward on longer bikes and when following the bars from standing.
    const reach = THREE.MathUtils.clamp((grips[0].z + grips[1].z) / 2 - hips.z - .37, 0, .4);
    const bend = .105 + pitch*.23 - lean*.22 + stand*.25 + reach*1.35 - inertia*.055 + fall*.36 + (skill?.torsoLean ?? 0);
    j.Hips.place(tilt(.05*stand, bank*.15), hips);
    j.Lumbar.place(tilt(bend*.50, bank*.45));
    j.Spine.place(tilt(bend*.80, bank*.75));
    j.Chest.place(tilt(bend, bank));
    const gaze = pitch*.59 + bend*.22 - fall*.20 + (skill?.headPitch ?? 0);
    j.Neck.place(tilt((gaze+bend)/2, bank, -roll*.12));
    j.HelmetPivot.place(tilt(gaze, bank-roll*.18, -roll*.22));

    const bar = new Q().setFromUnitVectors(X, new V().subVectors(grips[0], grips[1]).normalize());
    for (const side of [1, -1]) {
      const left = side === 1;
      const suffix = left ? '_L' : '_R';
      const clavicle = j['Clavicle'+suffix], upper = j['UpperArm'+suffix];
      const fore = j['Forearm'+suffix], hand = j['Hand'+suffix], grip = j['Grip'+suffix];
      const thigh = j['Thigh'+suffix], shin = j['Shin'+suffix];
      const foot = j['Foot'+suffix], sole = j['Sole'+suffix];

      const palm = grips[left ? 0 : 1].clone();
      const handTarget = left ? skill?.leftHandTarget : skill?.rightHandTarget;
      const handOffset = left ? skill?.leftHandOffset : skill?.rightHandOffset;
      if (handTarget) palm.copy(handTarget);
      else if (fall) palm.lerp(new V(side*.15, -.105, .205).applyQuaternion(j.Chest.delta).add(j.Chest.point), fall);
      if (handOffset) palm.add(handOffset);
      const handRotation = bar.clone().multiply(tilt(stand*(.31 + .12*pitch) - .08*lean - .4*fall));
      const wrist = anchor(palm, hand, grip, handRotation);
      const protraction = THREE.MathUtils.clamp((wrist.z-j.Chest.point.z-.18)*1.65 + .12, -.12, .55);
      clavicle.place(j.Chest.delta.clone().multiply(tilt(0, -side*.06*stand, -side*protraction)));
      const shoulder = new V().subVectors(upper.rest, clavicle.rest).applyQuaternion(clavicle.delta).add(clavicle.point);
      const axis = new V().subVectors(wrist, shoulder).normalize();
      const pole = new V().crossVectors(X, axis).multiplyScalar(.98 + stand*.3);
      pole.x = side * (.85 - .26*fall);
      const arm = solveTwoBoneIK(shoulder, wrist, upper.rest.distanceTo(fore.rest),
        fore.rest.distanceTo(hand.rest), pole);
      upper.place(swing(upper, fore, shoulder, arm.joint), shoulder);
      fore.place(swing(fore, hand, arm.joint, wrist), arm.joint);
      j['Elbow'+suffix].place(upper.delta.clone().slerp(fore.delta, .5), arm.joint);
      j['Twist'+suffix].place(fore.delta.clone().slerp(handRotation, .38), arm.joint.clone().lerp(wrist, .5));
      hand.place(handRotation, wrist);
      grip.place(handRotation);
      j['Fingers'+suffix].place(handRotation);
      j['Thumb'+suffix].place(handRotation);

      const peg = new V().fromArray(left ? config.leftFootPeg : config.rightFootPeg);
      const footTarget = left ? skill?.leftFootTarget : skill?.rightFootTarget;
      const footOffset = left ? skill?.leftFootOffset : skill?.rightFootOffset;
      if (footTarget) peg.copy(footTarget);
      if (footOffset) peg.add(footOffset);
      // A rigid motocross boot makes knee -> sole one fixed link. Solve
      // directly to the peg, so the toe can rotate down with the shin.
      const hip = new V().subVectors(thigh.rest, j.Hips.rest);
      // Move the femur pivot inside the pelvis when seated. Fade to the
      // original standing pivot without lifting the rider off the saddle.
      hip.y += .018 * (1-stand);
      hip.z -= .012 * (1-stand);
      hip.applyQuaternion(j.Hips.delta).add(j.Hips.point);
      const leg = solveTwoBoneIK(hip, peg, thigh.rest.distanceTo(shin.rest),
        shin.rest.distanceTo(sole.rest), new V(side*.25, 0, 1));
      const boot = swing(shin, sole, leg.joint, peg);
      // Anchor from the sole even for out-of-reach custom stunt targets.
      const ankle = anchor(peg, foot, sole, boot);
      thigh.place(swing(thigh, shin, hip, leg.joint), hip);
      shin.place(boot, leg.joint);
      // The padded knee panel sits further back when the leg straightens.
      // Drive it by flexion so custom foot targets follow the same contour.
      const extension = THREE.MathUtils.smoothstep(thigh.delta.angleTo(boot), .14, .98);
      const panel = thigh.delta.clone().slerp(boot, .5);
      const knee = j['Knee'+suffix];
      const cap = new V(0, -.005, -.003).multiplyScalar(extension).applyQuaternion(panel).add(leg.joint);
      knee.place(panel, cap);
      // Only the fabric helper compresses as the folds relax. Its local X
      // spans the knee, so the width and the shin/boot bind remain unchanged.
      knee.bone.scale.set(1, 1-.10*extension, 1-.15*extension);
      foot.place(boot, ankle);
      sole.place(boot);
      j['Toe'+suffix].place(boot);

      if (contacts) {
        segment(left ? contacts.leftUpperArm : contacts.rightUpperArm, shoulder, arm.joint);
        segment(left ? contacts.leftForearm : contacts.rightForearm, arm.joint, wrist);
        (left ? contacts.leftHand : contacts.rightHand).position.copy(grip.point);
        (left ? contacts.leftFoot : contacts.rightFoot).position.copy(sole.point);
      }
    }
  }

  dispose() {
    this.setFirstPerson(false);
    this.mount.removeFromParent();
    this.root.traverse(node => {
      if (node instanceof THREE.SkinnedMesh) node.skeleton.dispose();
    });
    this.root.removeFromParent();
  }
}
