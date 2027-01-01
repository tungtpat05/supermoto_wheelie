import * as T from 'three';
import { CockpitTFT } from './CockpitTFT';
import { DriveChain } from './DriveChain';
import { getRiderConfig } from './Rider/RiderConfig';
import { FANTIC_ID, KTM_F_ID, KTM_ID, NONAME1_ID, NONAME2_ID, PINK_ID, wheelbase, type ManualBike } from './ManualBike';
import type { PhysicsEngine } from './PhysicsEngine';
import type { StickRider } from './Rider/StickRider';

const V = T.Vector3;
const defaultRake = new V(0, 1, -.505).normalize();
const rigDimensions = {
  [FANTIC_ID]: {
    REAR: new V(0, .2949, -.6527), FRONT: new V(0, .3029, .6494),
    PIVOT: new V(0, .413, -.195), STEM: new V(0, .86, .33),
    RR: .296, RF: .302, armLength: .4577, RAKE: defaultRake, v2: true, stanchionsOnSlider: true,
  },
  [KTM_ID]: {
    REAR: new V(0, .2801, -.6505), FRONT: new V(0, .2765, .6542),
    PIVOT: new V(0, .405, -.205), STEM: new V(0, .86, .29),
    RR: .2845, RF: .2915, armLength: .4627, RAKE: new V(0, 1, -.517).normalize(), v2: true, stanchionsOnSlider: true,
  },
  [KTM_F_ID]: {
    REAR: new V(0, .2934, -.654), FRONT: new V(0, .2926, .6471),
    PIVOT: new V(0, .412, -.210), STEM: new V(0, .86, .275),
    RR: .2909, RF: .3052, armLength: .4596, RAKE: new V(0, 1, -.5551).normalize(), v2: true, stanchionsOnSlider: true,
  },
  [PINK_ID]: {
    REAR: new V(0, .2964, -.6764), FRONT: new V(0, .3032, .6540),
    PIVOT: new V(0, .415, -.215), STEM: new V(0, .86, .342),
    RR: .2793, RF: .2979, armLength: .4764, RAKE: new V(0, 1, -.490).normalize(), v2: true, stanchionsOnSlider: true,
  },
  [NONAME1_ID]: {
    REAR: new V(0, .2946, -.6520), FRONT: new V(0, .3197, .6513),
    PIVOT: new V(0, .385, -.230), STEM: new V(0, .86, .336),
    RR: .2957, RF: .3166, armLength: .4316, RAKE: new V(0, 1, -.545).normalize(), v2: true, stanchionsOnSlider: true,
  },
  [NONAME2_ID]: {
    REAR: new V(0, .2744, -.6465), FRONT: new V(0, .2762, .6421),
    PIVOT: new V(0, .390, -.216), STEM: new V(0, .85, .343),
    RR: .3066, RF: .3173, armLength: .4458, RAKE: new V(0, 1, -.451).normalize(), v2: true, stanchionsOnSlider: true,
  },
};
type RigDimensions = (typeof rigDimensions)[typeof FANTIC_ID];

function pivot(root: T.Object3D, parent: T.Group, name: string, point: T.Vector3) {
  const item = root.getObjectByName(name);
  if (!item) throw new Error('Missing bike rig part ' + name);
  const joint = new T.Group();
  joint.name = name + 'Pivot';
  joint.position.copy(point);
  parent.add(joint);
  joint.attach(item);
  return joint;
}

/** The V3 GLB keeps both chassis meshes in scan space. Reparent them as
 * one LOD so suspension and steering remain identical across the switch. */
function addPinkLod(root: T.Object3D, name: 'Frame' | 'Steering') {
  const near = root.getObjectByName(name);
  const far = root.getObjectByName(name + 'Far');
  if (!near?.parent || !far) throw new Error('Missing Pink V3 detail level for ' + name);
  const lod = new T.LOD();
  lod.name = name + 'LOD';
  near.parent.add(lod);
  far.position.copy(near.position);
  far.quaternion.copy(near.quaternion);
  far.scale.copy(near.scale);
  far.visible = false;
  lod.addLevel(near, 0);
  lod.addLevel(far, 3.6, .12);
}

/** The origin of the physics path is the rear axle projected onto the surface. */
export class BikeRig {
  readonly front: T.Group;
  readonly rear: T.Group;
  readonly tft?: CockpitTFT;
  private arm: T.Group;
  private stem: T.Group;
  private slider: T.Group;
  private frontSpeed = 0;
  private dimensions: RigDimensions;
  private wheelbase: number;
  private barEnds: T.Vector3[];
  private grips: T.Vector3[];
  private chain?: DriveChain;
  private rearOffset = new V();
  private frontOffset = new V();
  private rotation = new T.Quaternion();
  private pose = new T.Euler(0, 0, 0, 'YXZ');

  constructor(root: T.Group, body: T.Group, bikeId = FANTIC_ID) {
    this.dimensions = rigDimensions[bikeId as keyof typeof rigDimensions] ?? rigDimensions[FANTIC_ID];
    const { REAR, FRONT, PIVOT, STEM, v2 } = this.dimensions;
    this.wheelbase = wheelbase(bikeId);
    const config = getRiderConfig(bikeId);
    this.barEnds = [new V(...config.leftHandlebar), new V(...config.rightHandlebar)];
    this.grips = this.barEnds.map(v => v.clone());
    if (bikeId === PINK_ID) {
      addPinkLod(root, 'Frame');
      addPinkLod(root, 'Steering');
    }
    this.stem = pivot(root, body, bikeId === PINK_ID ? 'SteeringLOD' : 'Steering', STEM);
    if (v2) {
      const seals = root.getObjectByName('ForkSeals');
      if (!seals) throw new Error('Missing fork seals for ' + bikeId);
      this.stem.attach(seals);
    }
    if (bikeId === KTM_F_ID) {
      const cockpit = root.getObjectByName('Cockpit');
      if (cockpit) this.stem.attach(cockpit);
      const tftScreen = root.getObjectByName('TftScreen');
      if (tftScreen instanceof T.Mesh) {
        this.stem.attach(tftScreen);
        this.tft = new CockpitTFT(tftScreen);
      }
    }
    this.slider = pivot(root, this.stem, 'Slider', new V());
    this.front = pivot(root, this.slider, 'FrontTyre', FRONT.clone().sub(STEM));
    this.arm = pivot(root, body, 'Swingarm', PIVOT);
    this.rear = pivot(root, this.arm, 'RearTyre', REAR.clone().sub(PIVOT));
    // A rotor is bolted to its hub. Brake hardware travels with the fork
    // or swingarm but never inherits the wheel's angular velocity.
    for (const [side, wheel, carrier] of [
      ['Front', this.front, this.slider], ['Rear', this.rear, this.arm],
    ] as const) {
      const rotating = ['Rim', 'Spokes', 'Disc'];
      const fixed = ['Axle', 'Caliper'];
      if (side === 'Rear') rotating.push('Sprocket');
      if (v2) {
        rotating.push('Track', 'Hub', 'Nipples', 'Channel');
        fixed.push('Spindle', 'Bracket');
        if (side === 'Rear') rotating.push('SprocketHardware');
        fixed.push(side === 'Rear' ? 'Adjuster' : 'GuardCuff');
      } else {
        fixed.push('Bracket', side === 'Rear' ? 'Chain' : 'Guard');
      }
      for (const part of [...rotating, ...fixed]) {
        const mesh = root.getObjectByName(side + part);
        if (!mesh) throw new Error('Missing bike part ' + side + part);
        (rotating.includes(part) ? wheel : carrier).attach(mesh);
      }
    }
    if (v2) {
      const stanchionParent = this.dimensions.stanchionsOnSlider ? this.slider : this.stem;
      for (const part of ['LeftStanchion', 'RightStanchion']) {
        stanchionParent.attach(root.getObjectByName(part)!);
      }
      const link = root.getObjectByName('ChainLink');
      if (!(link instanceof T.Mesh)) throw new Error('Missing V2 chain link');
      this.chain = new DriveChain(this.arm, this.rear.position, link);
    }
  }

  dispose() {
    this.reset();
    this.tft?.dispose();
    this.chain?.dispose();
  }

  reset() {
    this.frontSpeed = this.front.rotation.x = this.rear.rotation.x = 0;
    this.tft?.reset();
    this.chain?.update(0);
  }

  update(dt: number, physics: PhysicsEngine, yz: ManualBike, bike: T.Group, body: T.Group, rider: StickRider) {
    const { RR, RF, PIVOT, STEM, armLength, RAKE } = this.dimensions;
    const { speed, pitch, roll, positionX: x, positionZ: z, park } = physics;
    const yaw = yz.heading, sin = Math.sin(yaw), cos = Math.cos(yaw);
    const rearHeight = park ? 0 : physics.heightAt(x, z);
    const frontHeight = park ? 0 : physics.heightAt(x + sin * this.wheelbase, z + cos * this.wheelbase);
    this.frontSpeed = pitch > 0 ? Math.max(0, this.frontSpeed - .92 * dt) : speed;
    this.front.rotation.x = (this.front.rotation.x + dt * this.frontSpeed / RF) % (Math.PI * 2);
    this.rear.rotation.x = (this.rear.rotation.x + dt * (speed + yz.rearSlip * 7) / RR) % (Math.PI * 2);
    this.chain?.update(this.rear.rotation.x);
    this.stem.quaternion.setFromAxisAngle(RAKE, physics.steering * (.27 / (1 + speed * .19)));
    this.slider.position.copy(RAKE).multiplyScalar(yz.fork);
    this.arm.rotation.x = yz.shock / armLength;
    this.rearOffset.copy(this.rear.position).applyQuaternion(this.arm.quaternion).add(PIVOT);
    this.frontOffset.copy(this.front.position).add(this.slider.position)
      .applyQuaternion(this.stem.quaternion).add(STEM);
    const axleDelta = this.frontOffset.sub(this.rearOffset);
    const rise = frontHeight - rearHeight + (RF - RR) * Math.cos(roll);
    const axlePitch = Math.asin(T.MathUtils.clamp(rise / axleDelta.length(), -.3, .3))
      - Math.atan2(axleDelta.y * Math.cos(roll) + axleDelta.x * Math.sin(roll), axleDelta.z);
    this.rotation.setFromEuler(this.pose.set(-pitch - axlePitch, yaw, roll, 'YXZ'));
    body.quaternion.copy(this.rotation);
    bike.position.set(x, rearHeight + RR * Math.cos(roll), z)
      .sub(this.rearOffset.applyQuaternion(this.rotation));
    this.grips.forEach((v, i) => v.copy(this.barEnds[i]).sub(STEM).applyQuaternion(this.stem.quaternion).add(STEM));
    rider.ride(yz, pitch, roll, this.grips, speed, dt);
  }
}
