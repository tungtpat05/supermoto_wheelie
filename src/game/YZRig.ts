import * as T from 'three';
import type { YZ125 } from './YZ125';
import type { PhysicsEngine } from './PhysicsEngine';
import type { StickRider } from './Rider/StickRider';

const V = T.Vector3;
const REAR = new V(0,.288,-.604);
const FRONT = new V(0,.292,.651);
const PIVOT = new V(0,.406,-.164);
const STEM = new V(0,.86,.369);
const RAKE = new V(0,1,-.505).normalize();
const RR = .289, RF = .301;
const barEnds = [new V(.27,1.057,.19), new V(-.27,1.057,.19)];

function pivot(root: T.Object3D, parent: T.Group, name: string, point: T.Vector3) {
  const item = root.getObjectByName(name);
  if (!item) throw new Error('Missing YZ rig part ' + name);
  const joint = new T.Group();
  joint.name = name + 'Pivot';
  joint.position.copy(point);
  parent.add(joint);
  joint.attach(item);
  return joint;
}

/** The origin of the physics path is the rear axle projected onto the surface. */
export class YZRig {
  readonly front: T.Group;
  readonly rear: T.Group;
  private arm: T.Group;
  private stem: T.Group;
  private slider: T.Group;
  private frontSpeed = 0;
  private grips = barEnds.map(v => v.clone());
  private rearOffset = new V();
  private frontOffset = new V();
  private rotation = new T.Quaternion();
  private pose = new T.Euler(0,0,0,'YXZ');

  constructor(root: T.Group, body: T.Group) {
    this.stem = pivot(root,body,'Steering',STEM);
    this.slider = pivot(root,this.stem,'Slider',new V());
    this.front = pivot(root,this.slider,'FrontTyre',FRONT.clone().sub(STEM));
    this.arm = pivot(root,body,'Swingarm',PIVOT);
    this.rear = pivot(root,this.arm,'RearTyre',REAR.clone().sub(PIVOT));
    // A rotor is bolted to its hub. Brake hardware travels with the fork
    // or swingarm but never inherits the wheel's angular velocity.
    for (const [side, wheel, carrier] of [
      ['Front', this.front, this.slider], ['Rear', this.rear, this.arm],
    ] as const) {
      const rotating = ['Rim', 'Spokes', 'Disc'];
      const fixed = ['Axle', 'Caliper', 'Bracket'];
      if (side === 'Rear') {
        rotating.push('Sprocket');
        fixed.push('Chain');
      } else fixed.push('Guard');
      for (const part of [...rotating, ...fixed]) {
        const mesh = root.getObjectByName(side + part);
        if (!mesh) throw new Error('Missing YZ part ' + side + part);
        (rotating.includes(part) ? wheel : carrier).attach(mesh);
      }
    }
  }

  dispose() {
    // All geometry is shared with BikeLoader's cached GLB.
    this.reset();
  }

  reset() {
    this.frontSpeed = this.front.rotation.x = this.rear.rotation.x = 0;
  }

  update(dt: number, physics: PhysicsEngine, yz: YZ125, bike: T.Group, body: T.Group, rider: StickRider) {
    const { speed, pitch, roll, positionX: x, positionZ: z, park } = physics;
    const yaw = yz.heading, sin = Math.sin(yaw), cos = Math.cos(yaw);
    const rearHeight = park ? 0 : physics.heightAt(x,z);
    const frontHeight = park ? 0 : physics.heightAt(x+sin*1.255,z+cos*1.255);
    this.frontSpeed = pitch > 0 ? Math.max(0,this.frontSpeed - .92*dt) : speed;
    this.front.rotation.x = (this.front.rotation.x + dt*this.frontSpeed/RF) % (Math.PI*2);
    this.rear.rotation.x = (this.rear.rotation.x + dt*(speed+yz.rearSlip*7)/RR) % (Math.PI*2);
    this.stem.quaternion.setFromAxisAngle(RAKE, physics.steering * (.27 / (1 + speed*.19)));
    this.slider.position.copy(RAKE).multiplyScalar(yz.fork);
    this.arm.rotation.x = yz.shock / .44;
    this.rearOffset.copy(this.rear.position).applyQuaternion(this.arm.quaternion).add(PIVOT);
    this.frontOffset.copy(this.front.position).add(this.slider.position)
      .applyQuaternion(this.stem.quaternion).add(STEM);
    const axleDelta = this.frontOffset.sub(this.rearOffset);
    const rise = frontHeight - rearHeight + (RF-RR)*Math.cos(roll);
    const axlePitch = Math.asin(T.MathUtils.clamp(rise / axleDelta.length(), -.3,.3))
      - Math.atan2(axleDelta.y*Math.cos(roll) + axleDelta.x*Math.sin(roll),axleDelta.z);
    this.rotation.setFromEuler(this.pose.set(-pitch-axlePitch,yaw,roll,'YXZ'));
    body.quaternion.copy(this.rotation);
    bike.position.set(x, rearHeight + RR*Math.cos(roll), z)
      .sub(this.rearOffset.applyQuaternion(this.rotation));
    this.grips.forEach((v,i) => v.copy(barEnds[i]).sub(STEM).applyQuaternion(this.stem.quaternion).add(STEM));
    rider.ride(yz,pitch,roll,this.grips,speed,dt);
  }
}
