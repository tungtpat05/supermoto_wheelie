import * as T from 'three';
const rearRadius = .099, driveRadius = .03452;
const count = 106, pitch = 2*Math.PI*rearRadius/48;

/** Two common tangents and two arcs in the swingarm's YZ plane.
 * The hidden drive centre is coincident with the swingarm pivot so the
 * closed loop retains its length throughout the suspension travel. */
export class DriveChain {
  private links: T.InstancedMesh;
  private transform = new T.Matrix4();
  private top: number;
  private arc: number;
  private straight: number;

  private rear: T.Vector3;
  private chainX: number;

  constructor(arm:T.Group, rear:T.Vector3, template:T.Mesh, chainX = .059) {
    // One machined link in the GLB. All instances share the cached geometry.
    template.removeFromParent();
    this.chainX = chainX;
    this.links = new T.InstancedMesh(template.geometry, template.material, count);
    this.links.receiveShadow = true;
    this.rear = rear;
    const distance = rear.length();
    this.arc = 2*Math.acos((rearRadius-driveRadius)/distance);
    this.top = Math.atan2(-rear.z,-rear.y) - this.arc/2;
    this.straight = distance*Math.sin(this.arc/2);
    this.links.name = 'RearChain';
    this.links.instanceMatrix.setUsage(T.DynamicDrawUsage);
    arm.add(this.links);
    this.update(0);
    this.links.computeBoundingSphere();
    this.links.boundingSphere!.radius += pitch;
  }

  update(angle:number) {
    const { links, transform, rear, top, arc, straight } = this;
    const bottom = top+arc;
    const lowerStart = straight+driveRadius*arc;
    const wrap = lowerStart+straight;
    const length = wrap+rearRadius*(2*Math.PI-arc);
    // Inner and outer plates alternate. Repeat every two tooth pitches.
    const phase = ((angle*rearRadius/pitch)%2+2)%2;
    for (let i=0; i<count; i++) {
      const s = ((i+phase)%count)*length/count;
      let y = 0, z = 0, theta = top, radius = driveRadius, along = 0;
      if (s < straight) {
        along = s-straight;
      } else if (s < lowerStart) {
        theta += (s-straight)/driveRadius;
      } else if (s < wrap) {
        theta = bottom;
        along = s-lowerStart;
      } else {
        theta = bottom+(s-wrap)/rearRadius;
        radius = rearRadius;
        y = rear.y;
        z = rear.z;
      }
      const c = Math.cos(theta), sn = Math.sin(theta);
      transform.makeRotationX(theta).setPosition(this.chainX,y+radius*c-along*sn,z+radius*sn+along*c);
      if (i%2) transform.elements[0] = 1.22;
      links.setMatrixAt(i,transform);
    }
    links.instanceMatrix.needsUpdate = true;
  }

  dispose() {
    this.links.removeFromParent();
    this.links.dispose();
  }
}
