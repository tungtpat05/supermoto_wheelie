import * as THREE from 'three';
import { ManualBike } from '../ManualBike';
import { FoxRider, type RiderSkillPose } from './FoxRider';
import { solveTwoBoneIK } from './RiderIK';
import { RIDER_DEBUG_ENABLED, RIDER_DEFAULTS, type RiderBikeConfig } from './RiderConfig';
import { RiderDebug } from './RiderDebug';
import { loadHelmet } from './HelmetLoader';

export type { RiderSkillPose };

const Y_AXIS = new THREE.Vector3(0, 1, 0);

export class StickRider {
  public readonly group = new THREE.Group();
  public readonly helmetAnchor = new THREE.Group();
  public readonly debug: RiderDebug | undefined;
  public readonly ready: Promise<void>;

  private readonly config: RiderBikeConfig;
  private readonly contacts = {
    pelvis: new THREE.Group(),
    leftUpperArm: new THREE.Group(),
    leftForearm: new THREE.Group(),
    leftHand: new THREE.Group(),
    rightUpperArm: new THREE.Group(),
    rightForearm: new THREE.Group(),
    rightHand: new THREE.Group(),
    leftFoot: new THREE.Group(),
    rightFoot: new THREE.Group(),
  };

  private fox: FoxRider | null = null;
  private firstPerson = false;
  private skillPose: RiderSkillPose | null = null;
  private helmetRequest = 0;
  private disposed = false;
  private attachedHelmetId = '';
  private crashBlend = 0;
  private lastSpeed?: number;
  private inertia = 0;
  private poseState: {
    pitch: number;
    roll: number;
    standing: number;
    lean: number;
    grips: THREE.Vector3[];
  };

  constructor(config: RiderBikeConfig, _accentColor: string | number, _dressed = true) {
    this.config = config;
    this.group.name = 'StickRider';
    this.helmetAnchor.name = 'HelmetAnchor';
    this.group.add(this.helmetAnchor);

    this.contacts.pelvis.name = 'Pelvis';
    this.contacts.leftUpperArm.name = 'LeftUpperArm';
    this.contacts.leftForearm.name = 'LeftForearm';
    this.contacts.leftHand.name = 'LeftHand';
    this.contacts.rightUpperArm.name = 'RightUpperArm';
    this.contacts.rightForearm.name = 'RightForearm';
    this.contacts.rightHand.name = 'RightHand';
    this.contacts.leftFoot.name = 'LeftFoot';
    this.contacts.rightFoot.name = 'RightFoot';
    this.group.add(
      this.contacts.pelvis,
      this.contacts.leftUpperArm,
      this.contacts.leftForearm,
      this.contacts.leftHand,
      this.contacts.rightUpperArm,
      this.contacts.rightForearm,
      this.contacts.rightHand,
      this.contacts.leftFoot,
      this.contacts.rightFoot,
    );

    this.poseState = {
      pitch: 0,
      roll: 0,
      standing: 0,
      lean: 0,
      grips: [
        new THREE.Vector3().fromArray(config.leftHandlebar),
        new THREE.Vector3().fromArray(config.rightHandlebar),
      ],
    };

    this.debug = import.meta.env.DEV ? new RiderDebug(this.group) : undefined;
    this.syncAnchors();
    this.debug?.setEnabled(RIDER_DEBUG_ENABLED);

    if (typeof window !== 'undefined') {
      this.ready = FoxRider.create(this.helmetAnchor).then(fox => {
        if (this.disposed) {
          fox.dispose();
          return;
        }
        this.fox = fox;
        fox.setFirstPerson(this.firstPerson);
        this.group.add(fox.root);
        this.applyPose();
      }).catch(err => {
        console.warn('FoxRider model failed to load:', err);
      });
    } else {
      this.ready = Promise.resolve();
    }
  }

  // Filter load transfer in bike space without feeding pose back into physics.
  private updateMotion(speed: number | undefined, dt: number) {
    const acceleration = speed !== undefined && this.lastSpeed !== undefined && dt > 0 && dt < .2
      ? (speed - this.lastSpeed) / dt : 0;
    this.lastSpeed = speed;
    const target = THREE.MathUtils.clamp(acceleration / 12, -1, 1);
    this.inertia = speed === undefined ? 0 : THREE.MathUtils.damp(this.inertia, target, 8, dt);
  }

  public ride(yz: ManualBike, pitch: number, roll: number, grips: THREE.Vector3[], speed?: number, dt = 0) {
    this.updateMotion(speed, dt);
    this.poseState.pitch = pitch;
    this.poseState.roll = roll;
    this.poseState.standing = yz.standing;
    this.poseState.lean = yz.lean;
    this.poseState.grips[0].copy(grips[0]);
    this.poseState.grips[1].copy(grips[1]);
    this.applyPose();
  }

  public poseArcade(pitch: number, roll: number, lean = 0, standing = 0, speed?: number, dt = 0) {
    this.updateMotion(speed, dt);
    this.poseState.pitch = pitch;
    this.poseState.roll = roll;
    this.poseState.lean = dt > 0 ? THREE.MathUtils.damp(this.poseState.lean, lean, 9, dt) : lean;
    this.poseState.standing = dt > 0 ? THREE.MathUtils.damp(this.poseState.standing, standing, 6, dt) : standing;
    this.poseState.grips[0].fromArray(this.config.leftHandlebar);
    this.poseState.grips[1].fromArray(this.config.rightHandlebar);
    this.applyPose();
  }

  public setSkillPose(skill: RiderSkillPose | null) {
    this.skillPose = skill;
    this.applyPose();
  }

  /** Swaps local rider mesh index subset for cockpit FPV without mutating shared geometry. */
  public setFirstPerson(enabled: boolean) {
    this.firstPerson = enabled;
    this.fox?.setFirstPerson(enabled);
  }

  /** A bounded arm pose only; the rider remains attached to the falling bike. */
  public setCrashPose(blend: number) {
    blend = THREE.MathUtils.clamp(blend, 0, 1);
    if (blend === this.crashBlend) return;
    this.crashBlend = blend;
    this.applyPose();
  }

  private applyPose() {
    if (!this.fox) return this.syncAnchors();
    this.fox.pose(this.config, {
      pitch: this.poseState.pitch,
      roll: this.poseState.roll,
      standing: this.poseState.standing,
      lean: this.poseState.lean,
      fall: this.crashBlend,
      inertia: this.inertia,
      grips: this.poseState.grips,
      skill: this.skillPose,
    }, this.contacts);
    this.updateDebug();
  }

  private syncAnchors() {
    const dimensions = { ...RIDER_DEFAULTS, ...this.config };
    const scale = dimensions.riderScale;
    const stand = this.poseState.standing * (1 - this.crashBlend);
    const pelvis = this.contacts.pelvis.position.fromArray(this.config.seat);
    pelvis.y += stand * 0.195;
    pelvis.z += -this.poseState.lean * 0.075 + stand * 0.068;
    if (this.skillPose?.pelvisOffset) pelvis.add(this.skillPose.pelvisOffset);

    const spine = new THREE.Vector3().fromArray(dimensions.torsoOffset).normalize();
    const chest = pelvis.clone().addScaledVector(spine, dimensions.torsoLength * scale);
    const setSegment = (obj: THREE.Object3D, a: THREE.Vector3, b: THREE.Vector3) => {
      obj.position.copy(a).lerp(b, 0.5);
      const dir = b.clone().sub(a);
      if (dir.lengthSq() > 0) obj.quaternion.setFromUnitVectors(Y_AXIS, dir.normalize());
    };

    for (const side of ['Left', 'Right'] as const) {
      const sign = side === 'Left' ? 1 : -1;
      const shoulder = chest.clone().add(new THREE.Vector3(dimensions.shoulderWidth * scale * 0.5 * sign, 0, 0));
      const grip = side === 'Left' ? this.poseState.grips[0] : this.poseState.grips[1];
      const tucked = chest.clone().add(new THREE.Vector3(sign * 0.16, -0.14, 0.12).multiplyScalar(scale));
      const handPos = grip.clone().lerp(tucked, this.crashBlend);
      const arm = solveTwoBoneIK(
        shoulder,
        handPos,
        dimensions.upperArmLength * scale,
        dimensions.forearmLength * scale,
        new THREE.Vector3(sign, -0.25, -0.15).lerp(new THREE.Vector3(0, -0.2, 1), this.crashBlend),
      );
      if (side === 'Left') {
        setSegment(this.contacts.leftUpperArm, shoulder, arm.joint);
        setSegment(this.contacts.leftForearm, arm.joint, arm.end);
        this.contacts.leftHand.position.copy(arm.end);
      } else {
        setSegment(this.contacts.rightUpperArm, shoulder, arm.joint);
        setSegment(this.contacts.rightForearm, arm.joint, arm.end);
        this.contacts.rightHand.position.copy(arm.end);
      }
    }

    this.contacts.leftFoot.position.fromArray(this.config.leftFootPeg);
    this.contacts.rightFoot.position.fromArray(this.config.rightFootPeg);

    if (!this.fox) {
      // Fallback HelmetAnchor transform prior to async FoxRider mount (and for headless Node SSR checks).
      const neck = chest.clone().addScaledVector(spine, 0.06 * scale);
      const anchorOffset = new THREE.Vector3().fromArray(dimensions.helmetAnchorOffset).multiplyScalar(scale);
      this.helmetAnchor.quaternion.setFromUnitVectors(Y_AXIS, spine);
      this.helmetAnchor.position.copy(neck).add(anchorOffset.applyQuaternion(this.helmetAnchor.quaternion));
    }

    this.updateDebug();
  }

  private updateDebug() {
    if (this.debug?.group.visible) {
      this.debug.setPoint('Seat', this.contacts.pelvis.position);
      this.debug.setPoint('LeftHandlebar', this.contacts.leftHand.position, true);
      this.debug.setPoint('RightHandlebar', this.contacts.rightHand.position, true);
      this.debug.setPoint('LeftFootPeg', this.contacts.leftFoot.position, true);
      this.debug.setPoint('RightFootPeg', this.contacts.rightFoot.position, true);
      const headWorld = new THREE.Vector3();
      this.helmetAnchor.getWorldPosition(headWorld);
      this.group.worldToLocal(headWorld);
      this.debug.setPoint('HelmetAnchor', headWorld);
    }
  }

  /** A request token prevents old asynchronous loads overwriting a new selection. */
  public async setHelmet(helmetId: string): Promise<void> {
    if (this.disposed) return;
    const request = ++this.helmetRequest;
    if (helmetId === this.attachedHelmetId) return;
    if (!helmetId) {
      this.helmetAnchor.clear();
      this.attachedHelmetId = '';
      return;
    }
    const helmet = await loadHelmet(helmetId);
    if (this.disposed || request !== this.helmetRequest) return;
    this.helmetAnchor.clear();
    this.helmetAnchor.add(helmet);
    this.attachedHelmetId = helmetId;
  }

  public dispose() {
    this.disposed = true;
    this.firstPerson = false;
    this.helmetRequest++;
    this.helmetAnchor.clear();
    this.fox?.dispose();
    this.fox = null;
    this.debug?.dispose();
    this.group.removeFromParent();
  }
}
