import * as T from 'three';
import { GATES, PAD } from './YZ125';
import { FIELD_NOISE } from './GrasslandMaterial';

function tarmac() {
  const mat = new T.MeshStandardMaterial({ color: 0x88898a, roughness: .86 });
  mat.onBeforeCompile = shader => {
    shader.vertexShader = 'varying vec2 road;\n' + shader.vertexShader.replace('#include <begin_vertex>',
      '#include <begin_vertex>\nroad = (modelMatrix * vec4(position,1.)).xz;');
    shader.fragmentShader = 'varying vec2 road;\n' + FIELD_NOISE + shader.fragmentShader.replace('#include <map_fragment>',`
      vec2 p = road;
      float nearMask = 1. - smoothstep(.016,.085,length(fwidth(p)));
      float chips = fieldNoise(p*82.);
      float wear = fieldNoise(p*.35) + .55*fieldNoise(p*2.) + .35*fieldNoise(p*12.);
      vec2 seam = abs(fract(p/7. + .5)-.5)*7.;
      float line = 1.-smoothstep(.007,.024 + fwidth(p.y),min(seam.x,seam.y));
      float roadPanel = fieldHash(floor(p/7.+.5));
      diffuseColor.rgb *= (.49 + wear*.35 + roadPanel*.10 + nearMask*(chips-.5)*.54
        - line*.33*(.5+.5*nearMask));
      float skid = 0.;
      for (int k=0;k<4;k++){
        vec2 center = vec2(sin(float(k)*5.)*8. - 4.,10.+float(k)*5.);
        float r = length(p-center);
        skid += (1.-smoothstep(.04,.17,abs(r-5.-float(k)*.7))) * (.15+.16*sin(p.x*.45+float(k)));
      }
      diffuseColor.rgb *= 1.-min(.52,skid);
      float lane = abs(p.x);
      float edge = abs(lane-6.2);
      float dash = abs(fract((p.y+1.)*.125)-.5);
      float marking = 1.-smoothstep(.045,.065+fwidth(p.x),edge);
      float border = 1.-smoothstep(.07,.1+fwidth(p.x),abs(lane-44.));
      float start = 1.-smoothstep(.13,.15+fwidth(p.y),abs(p.y-6.));
      float paint = clamp(max(marking, max(start*step(lane,6.2),border)),0.,1.);
      vec3 ink = lane > 20. ? vec3(.93,.52,.07) : vec3(.84,.85,.77);
      diffuseColor.rgb = mix(diffuseColor.rgb,ink,paint*clamp(.42+wear*.37,0.,.96));
      if (lane > 6.9 && lane < 7.08 && dash < .23) diffuseColor.rgb = mix(diffuseColor.rgb,ink,.65);
    `);
  };
  return mat;
}

function sign(text: string, dark = true) {
  const c = document.createElement('canvas');
  c.width = 1024; c.height = 256;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = dark ? '#142443' : '#d0fc39'; ctx.fillRect(0,0,1024,256);
  ctx.fillStyle = dark ? '#f6f8ff' : '#101c36';
  ctx.font = 'italic 900 164px Arial'; ctx.textAlign = 'center';
  ctx.fillText(text,512,187,924);
  const map = new T.CanvasTexture(c);
  map.colorSpace = T.SRGBColorSpace;
  map.anisotropy = 4;
  return new T.MeshStandardMaterial({map, roughness:.73});
}

/** All solid props stay outside the crash rails. Paired flexible markers are pass-through. */
export class StuntPark {
  readonly group = new T.Group();
  private gates: T.Mesh[] = [];
  private pass = new T.MeshStandardMaterial({ color:0x39bd86 });
  private labels: T.MeshStandardMaterial[] = [];
  private lastGate = -1;

  constructor() {
    const ground = new T.Mesh(new T.PlaneGeometry(3300,3300).rotateX(-Math.PI/2),tarmac());
    ground.receiveShadow = true;
    this.group.add(ground);
    const blocks: T.Matrix4[] = [], colors: T.Color[] = [];
    const dummy = new T.Object3D();
    function box(x:number,y:number,z:number,w:number,h:number,d:number,c:number,rz=0) {
      dummy.position.set(x,y,z);
      dummy.rotation.set(0,0,rz);
      dummy.scale.set(w,h,d);
      dummy.updateMatrix();
      blocks.push(dummy.matrix.clone());
      colors.push(new T.Color(c));
    }
    const addSign = (x:number,y:number,z:number,w:number,angle:number,mat:T.MeshStandardMaterial) => {
      const plane = new T.Mesh(new T.PlaneGeometry(w,w/4),mat);
      plane.position.set(x,y,z);
      plane.rotation.y = angle;
      this.group.add(plane);
      return plane;
    };
    const zinc = 0x84898d, steel = 0x354050, white = 0xeceae3, red = 0xdc4927;
    const banner = sign('YZ  /  125');
    this.labels.push(banner);
    let seed = 37;
    const random = () => (seed = Math.imul(1664525,seed)+1013904223 >>> 0)/4294967296;
    for (const side of [-1,1]) {
      const wall = side*(PAD.right+1.2);
      for (let i=0;i<100;i++) {
        const z = PAD.start+2+i*4;
        box(wall,.4,z,.6,.8,3.96,i%4 < 2 ? white : red);
        box(wall,.1,z,1,.2,3.96,0x676a70);
      }
      for (let i=0;i<24;i++) {
        const z = -37 + i*18;
        const x = side*(62+random()*17), h = 5+random()*12;
        box(x,h/2,z,17,h,17,i%3===1 ? 0x818e97:0xb7b4aa);
        box(x,h,z,17.7,.48,17.4,steel);
        for (let j=-3;j<=3;j++) {
          box(x-side*8.55,h*.72,z+j*2.26,.16,1.35,2.1,0x455665);
          box(x-side*8.55,h*.36,z+j*2.26,.2,h*.71,.12,zinc);
        }
        box(x-side*8.7,2.14,z,.2,4.28,5.8,steel);
        for(let j=1;j<=9;j++) box(x-side*8.82,j*.419,z,.07,.038,5.72,0x77858e);
        if (i%3===0) addSign(x-side*8.85,h*.85,z,7,-side*Math.PI/2,banner);
        if (i%2===0) {
          const lamp = wall+side*1.4;
          box(lamp,5.95,z,.19,11.9,.19,steel);
          box(lamp-side*.92,11.9,z,2.1,.16,.18,steel);
          box(lamp-side*2,11.84,z,1.35,.25,.69,0xbcb8ad);
          box(lamp-side*2,11.69,z,1.28,.065,.64,white);
        }
        if (i%3!==1) {
          const depth = 10, cx = side*52;
          for(let k=0;k<(i%3===0?2:1);k++){
            const cy = k*2.74+1.38, paint = [0xc65233,0x315580,0x586555,0xc18d37][(i+k)%4];
            box(cx,cy,z,2.7,2.69,depth,paint);
            for(let r=0;r<25;r++) box(cx-side*1.37,cy,z-4.8+r*.4,.085,2.53,.105,paint);
            for (const edge of [-1,1]) box(cx,cy+edge*1.315,z,2.8,.095,depth+.04,steel);
          }
        }
        box(side*(106+random()*36),12,z,14,12+random()*28,14,0x8f999f);
      }
      for(let j=0;j<24;j++) {
        box(-46+j*4,.48,side>0?PAD.end+1.4:PAD.start-1.4,3.94,.96,.7,j%2?white:red);
      }
    }
    // Landmark gantries at the two ends of the straight.
    for (const z of [-44,370]) {
      for (const x of [-24,24]) {
        box(x,8,z,1.3,16,1.3,0xcb763b);
        box(x,16,z,4,2,3,steel);
        box(x,21,z,.64,9,.64,0xcb763b);
        box(x,24,z,1.4,1.6,1.6,white);
      }
      box(0,18,z,60,1.7,2,0xc86d33);
      box(0,19,z,61,.24,2.3,steel);
      box(0,12,z,16,4,1,steel);
      box(-7,16,z,.25,5,.25,steel);
      box(7,16,z,.25,5,.25,steel);
      addSign(0,12,z-Math.sign(z)*.51,15,z>0?Math.PI:0,banner);
      for (let i=-6;i<=6;i++) {
        const h = 8+random()*20;
        box(i*14,h/2,z+Math.sign(z)*45,13,h,15,0x838e99);
      }
    }
    for(const [i,{x,z}] of GATES.entries()) {
      const label = sign('G  /  0'+(i+1),false);
      this.labels.push(label);
      for (const side of [-1,1]) {
        const px=x+side*2.56;
        box(px,.045,z,.53,.09,.55,darkGrey);
        box(px,.72,z,.115,1.45,.115,0xef6534);
        for(const y of [.5,.89,1.28]) box(px,y,z,.123,.135,.123,white);
        box(px,1.5,z,1,.26,.1,darkGrey);
        this.gates.push(addSign(px,1.5,z-.055,1,Math.PI,label));
      }
    }
    const batch = new T.InstancedMesh(new T.BoxGeometry(),new T.MeshStandardMaterial({roughness:.76}),blocks.length);
    blocks.forEach((m,i) => { batch.setMatrixAt(i,m); batch.setColorAt(i,colors[i]); });
    batch.castShadow = batch.receiveShadow = true;
    this.group.add(batch);
  }

  update(nextGate: number) {
    if (this.lastGate === nextGate) return;
    this.lastGate = nextGate;
    this.gates.forEach((mesh,i) => {
      const index = Math.floor(i/2);
      mesh.material = index < nextGate ? this.pass : this.labels[index+1];
    });
  }

  dispose() {
    this.group.removeFromParent();
    const mats = new Set<T.MeshStandardMaterial>([this.pass,...this.labels]);
    this.group.traverse(item => {
      if (!(item instanceof T.Mesh)) return;
      item.geometry.dispose();
      mats.add(item.material);
      if (item instanceof T.InstancedMesh) item.dispose();
    });
    mats.forEach(m => { m.map?.dispose(); m.dispose(); });
  }
}
const darkGrey = 0x25282c;
