import * as T from 'three';
import { DRILLS, GATES, gateX, pathX, surface, type Mode, type RideMap } from './Routes';
import { sign } from './StuntPark';
import { releaseGroup } from './Scenery';

export class RoadMarkers {
  readonly group = new T.Group();
  private flags: T.Mesh<T.PlaneGeometry,T.MeshStandardMaterial>[] = [];
  private current = -1;
  constructor(map: RideMap, mode: Mode) {
    const height = surface(map);
    const pole = new T.MeshStandardMaterial({ color:0xff6324 });
    const white = new T.MeshStandardMaterial({ color:0xfff8de });
    const paint = new T.MeshStandardMaterial({ color:0xb9f648, transparent:true, opacity:.76 });
    const batches = new Map<T.MeshStandardMaterial,T.Matrix4[]>();
    const box = (x:number,z:number,y:number,w:number,h:number,d:number,mat:T.MeshStandardMaterial) => {
      if (!batches.has(mat)) batches.set(mat,[]);
      batches.get(mat)!.push(new T.Matrix4().makeScale(w,h,d).setPosition(x,height(x,z)+y,z));
    };
    const gate = (x:number,z:number,w:number,label:string) => {
      const mat = sign(label,false);
      for (const side of [-1,1]) {
        const px = x + side*(w+.11);
        box(px,z,.05,.48,.1,.48,pole);
        box(px,z,.75,.11,1.5,.11,pole);
        for (const h of [.5,.9,1.25]) box(px,z,h,.12,.14,.12,white);
        const flag = new T.Mesh(new T.PlaneGeometry(1.18,.295),mat);
        flag.position.set(px,height(px,z)+1.52,z-.064);
        flag.rotation.y = Math.PI;
        this.flags.push(flag);
        this.group.add(flag);
      }
    };
    const line = (z:number,w:number,label:string) => {
      const x = pathX(map,z);
      gate(x,z,w,label);
      box(x,z,.034,w*2,.018,.2,paint);
    };
    if (mode==='slalom') GATES.forEach((g,i)=>gate(gateX(map,g),g.z,2.45,'G  /  0'+(i+1)));
    if (mode==='ghost') line(DRILLS.finish,5,'250 M');
    if (mode==='slow' || mode==='landing') {
      const slow = mode==='slow';
      const start = slow ? DRILLS.slowStart : DRILLS.target-DRILLS.radius;
      const end = slow ? DRILLS.slowFinish : DRILLS.target+DRILLS.radius;
      line(start,3,slow?'LIFT':'LAND'); line(end,3,'END');
      for (let z=start+.25; z<end; z+=.5) {
        for (const side of [-1,1]) box(pathX(map,z)+side*3,z,.04,.16,.02,.46,paint);
      }
      if (!slow) box(pathX(map,DRILLS.target),DRILLS.target,.04,6,.02,.34,white);
    }
    for (const [material,matrices] of batches) {
      const mesh = new T.InstancedMesh(new T.BoxGeometry(),material,matrices.length);
      matrices.forEach((m,i)=>mesh.setMatrixAt(i,m));
      this.group.add(mesh);
    }
  }

  update(nextGate:number) {
    if (nextGate===this.current) return;
    this.current = nextGate;
    this.flags.forEach((flag,i)=>flag.material.color.setHex(i<nextGate*2?0x41cb9b:0xffffff));
  }

  dispose() { releaseGroup(this.group); }
}
