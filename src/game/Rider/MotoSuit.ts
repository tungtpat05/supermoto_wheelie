import * as T from 'three';
import { solveTwoBoneIK } from './RiderIK';
import type { ManualBike } from '../ManualBike';

const V = T.Vector3;
const up = new V(0, 1, 0);
const navy = 0x111a32, blue = 0x1744dc, light = 0xf1f4f8, dark = 0x14171c, lime = 0xc5fa38;
type Ring = [number, number, number, number];

/** Tailored cross sections with seams at the colour changes. Local Y runs along a limb. */
function panel(rings: Ring[]) {
  const positions: number[] = [], colors: number[] = [], indices: number[] = [];
  const count = 18;
  for (let j = 0; j < rings.length; j++) {
    const [height, width, depth, hex] = rings[j];
    const color = new T.Color(hex);
    for (let i = 0; i < count; i++) {
      const a = i * 2 * Math.PI / count;
      positions.push(width * Math.cos(a), height - .5, depth * Math.sin(a));
      colors.push(color.r, color.g, color.b);
      if (!j) continue;
      const m = (j - 1) * count + i, n = (j - 1) * count + (i + 1) % count;
      indices.push(m, m + count, n, n, m + count, n + count);
    }
  }
  const geo = new T.BufferGeometry();
  geo.setAttribute('position', new T.Float32BufferAttribute(positions, 3));
  geo.setAttribute('color', new T.Float32BufferAttribute(colors, 3));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

function numberPlate() {
  const canvas = document.createElement('canvas');
  canvas.width = 512; canvas.height = 384;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = '#ffffff';
  ctx.textAlign = 'center';
  ctx.font = 'bold 54px Arial';
  ctx.fillText('Y A M A H A', 256, 75);
  ctx.font = 'italic 900 238px Arial';
  ctx.fillText('125', 243, 295);
  ctx.fillStyle = '#d4ff39';
  ctx.fillRect(100, 325, 312, 10);
  const texture = new T.CanvasTexture(canvas);
  texture.colorSpace = T.SRGBColorSpace;
  return texture;
}

export class MotoSuit {
  readonly group = new T.Group();
  private cloth = new T.MeshStandardMaterial({ vertexColors: true, roughness: .88 });
  private rubber = new T.MeshStandardMaterial({ color: dark, roughness: .65 });
  private joint = new T.SphereGeometry(1, 16, 10);
  private jacket = panel([[0,0,0,navy],[.02,.13,.095,navy],[.18,.125,.101,blue],
    [.205,.127,.102,light],[.24,.126,.102,light],[.27,.124,.1,blue],[.57,.141,.107,blue],
    [.81,.168,.11,blue],[.91,.18,.097,blue],[.93,.17,.09,light],[.99,.117,.079,navy],[1.03,0,0,navy]]);
  private sleeve = panel([[-.16,0,0,blue],[-.08,.065,.064,blue],[.13,.076,.071,blue],
    [.31,.069,.066,blue],[.33,.069,.065,light],[.45,.064,.061,light],[.48,.064,.061,navy],
    [.84,.055,.054,navy],[1.06,.049,.05,navy],[1.13,0,0,navy]]);
  private glove = panel([[-.12,0,0,navy],[0,.054,.054,navy],[.28,.061,.056,navy],
    [.42,.058,.051,blue],[.78,.044,.042,blue],[.79,.044,.041,lime],[.85,.043,.041,lime],
    [.86,.043,.042,dark],[1,.038,.038,dark],[1.08,0,0,dark]]);
  private pants = panel([[-.19,0,0,navy],[-.1,.084,.08,navy],[.16,.09,.088,navy],
    [.52,.079,.077,navy],[.54,.078,.078,blue],[.8,.071,.072,blue],[.85,.069,.07,dark],
    [1,.064,.064,dark],[1.13,0,0,dark]]);
  private boot = panel([[-.1,0,0,dark],[.01,.061,.061,dark],[.2,.061,.061,dark],
    [.22,.069,.07,light],[.36,.069,.067,light],[.38,.067,.065,dark],[.43,.066,.066,dark],
    [.45,.065,.066,light],[.68,.058,.06,light],[.7,.057,.058,dark],[.77,.055,.056,dark],
    [.8,.054,.055,light],[1,.047,.05,light],[1.04,0,0,dark]]);
  private bib = new T.Mesh(new T.PlaneGeometry(.204,.152),
    new T.MeshStandardMaterial({ map: numberPlate(), transparent: true, depthWrite: false }));
  private torso = this.piece(this.jacket);
  private hips = this.piece(this.joint, this.rubber);
  private neck = this.piece(this.joint, this.rubber);
  private limbs = [1, -1].map(sign => ({
    sign, arm: this.piece(this.sleeve), forearm: this.piece(this.glove),
    thigh: this.piece(this.pants), calf: this.piece(this.boot),
    hand: this.piece(this.joint, this.rubber), foot: this.piece(this.joint, this.rubber),
  }));
  private helmet: T.Group;
  constructor(helmet: T.Group) {
    this.helmet = helmet;
    this.group.add(this.bib);
    this.bib.rotation.y = Math.PI;
  }

  private piece(geometry: T.BufferGeometry, material = this.cloth) {
    const mesh = new T.Mesh(geometry, material);
    mesh.castShadow = mesh.receiveShadow = true;
    this.group.add(mesh);
    return mesh;
  }

  private segment(mesh: T.Mesh, a: T.Vector3, b: T.Vector3) {
    mesh.position.lerpVectors(a, b, .5);
    const d = b.clone().sub(a);
    mesh.scale.y = d.length();
    mesh.quaternion.setFromUnitVectors(up, d.normalize());
  }

  pose(yz: ManualBike, pitch: number, roll: number, grips: T.Vector3[], fall: number) {
    const stand = yz.standing * (1 - fall);
    const pelvis = new V(-roll * .055, .887 + stand * .145, -.153 - yz.lean * .083 + stand * .052);
    const lean = .215 - yz.lean * .20 + pitch * .26 + stand * .23 + fall * .42;
    const spine = new V(-roll * .20, Math.cos(lean), Math.sin(lean)).normalize();
    const chest = pelvis.clone().addScaledVector(spine, .408);
    this.segment(this.torso, pelvis, chest);
    this.bib.position.set(0, .04, -.113).applyQuaternion(this.torso.quaternion).add(this.torso.position);
    this.bib.quaternion.copy(this.torso.quaternion);
    this.bib.rotateY(Math.PI);
    this.hips.position.copy(pelvis);
    this.hips.scale.set(.146,.093,.116);
    this.neck.position.copy(chest).addScaledVector(spine,.026);
    this.neck.scale.set(.068,.104,.07);
    this.helmet.position.copy(chest).addScaledVector(spine,.146);
    this.helmet.rotation.set(.12 + pitch * .67 + stand * .14, roll * -.32, -roll * .5);
    this.limbs.forEach(({ sign, arm, forearm, thigh, calf, hand, foot }, i) => {
      const shoulder = chest.clone().add(new V(sign*.15,-.034,0));
      const hip = pelvis.clone().add(new V(sign*.084,0,0));
      const palm = grips[i].clone().lerp(chest.clone().add(new V(sign*.15,-.115,.13)),fall);
      const ankle = new V(sign*.155,.363,-.171);
      const elbow = solveTwoBoneIK(shoulder, palm, .264, .247, new V(sign,-.85,-.52)).joint;
      const knee = solveTwoBoneIK(hip, ankle, .347, .347, new V(sign*.23,0,1)).joint;
      this.segment(arm,shoulder,elbow);
      this.segment(forearm,elbow,palm);
      this.segment(thigh,hip,knee);
      this.segment(calf,knee,ankle);
      hand.position.copy(palm);
      hand.scale.set(.058,.046,.052);
      foot.position.copy(ankle).add(new V(0,-.027,.05));
      foot.scale.set(.054,.045,.109);
      foot.rotation.x = stand * .3;
    });
  }

  dispose() {
    this.group.removeFromParent();
    for (const g of [this.joint,this.jacket,this.sleeve,this.glove,this.pants,this.boot,this.bib.geometry]) g.dispose();
    this.cloth.dispose();
    this.rubber.dispose();
    this.bib.material.map?.dispose();
    this.bib.material.dispose();
  }
}
