import * as T from 'three';
import { terrainHeight } from './SteppeTerrain';
import type { YZ125 } from './YZ125';
import type { PhysicsEngine } from './PhysicsEngine';
import type { StickRider } from './Rider/StickRider';

const V = T.Vector3;
const REAR = new V(0,.288,-.604);
const FRONT = new V(0,.292,.651);
const PIVOT = new V(0,.406,-.164);
const STEM = new V(0,.86,.369);
const RAKE = new V(0,1,-.465).normalize();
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
  // Inner rubber seals the strip originally fused to the chain in the scan.
  private casing = new T.Mesh(new T.TorusGeometry(.244,.033,14,80),
    new T.MeshStandardMaterial({ color:0x15161a, roughness:.94 }));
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
    this.casing.rotation.y = Math.PI/2;
    this.casing.scale.z = 1.47;
    this.casing.castShadow = this.casing.receiveShadow = true;
    this.rear.add(this.casing);
  }

  dispose() {
    this.casing.geometry.dispose();
    this.casing.material.dispose();
  }

  reset() {
    this.frontSpeed = this.front.rotation.x = this.rear.rotation.x = 0;
  }

  update(dt: number, physics: PhysicsEngine, yz: YZ125, bike: T.Group, body: T.Group, rider: StickRider) {
    const { speed, pitch, roll, positionX: x, positionZ: z, park } = physics;
    const yaw = yz.heading, sin = Math.sin(yaw), cos = Math.cos(yaw);
    const rearHeight = park ? 0 : terrainHeight(x,z);
    const frontHeight = park ? 0 : terrainHeight(x+sin*1.255,z+cos*1.255);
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
    rider.ride(yz,pitch,roll,this.grips);
  }
}
