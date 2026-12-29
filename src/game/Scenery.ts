import { FIELD_NOISE } from './GrasslandMaterial';
import * as T from 'three';
import { pathX, surface, type RideMap } from './Routes';

const stone = 0x827b73;
const road = 0x48494a;
const stripe = 0xeee7ca;
const length = 96;

export function releaseGroup(group: T.Group) {
  group.removeFromParent();
  const mats = new Set<T.MeshStandardMaterial>();
  group.traverse(o => {
    if (!(o instanceof T.Mesh)) return;
    o.geometry.dispose();
    mats.add(o.material);
    if (o instanceof T.InstancedMesh) o.dispose();
  });
  mats.forEach(m => { m.map?.dispose(); m.dispose(); });
}

function profile(z:number) {
  const crag = 2*Math.sin(z*.17) + 1.8*Math.sin(z*.36);
  const peak = 26+8*Math.sin(z*.049)+crag;
  return [
    [-320,-55,0x526752],[-47,-26,0x546342],[-9,-1,0x626943],[-7,0,0xa39986],
    [-6,0,0x857f73],[-6,0,road],[6,0,road],[6,0,0x857f73],[7,0,0x929082],
    [9,0,0x626943],[11+crag*.28,3,stone],[15+crag,peak*.55,0x615f57],
    [21+crag,peak*.86,0x969184],[28,peak,0x52613d],[140,peak+34,0x465533],
  ];
}

function slopeHeight(x:number,z:number) {
  const row = profile(z);
  for (let i=1;i<row.length;i++) {
    const [right,b] = row[i], [left,a] = row[i-1];
    if (right>=x && right>left) return T.MathUtils.lerp(a,b,(x-left)/(right-left));
  }
  return 0;
}

// A ribbon shares its centreline and elevation with the tyres and crash rails.
function ridge(start: number) {
  const geo = new T.BufferGeometry();
  const vertices: number[] = [], colors: number[] = [], triangles: number[] = [], offsets: number[] = [];
  const height = surface('mountain');
  const color = new T.Color();
  for (let i=0; i<=length; i++) {
    const z = start+i, x = pathX('mountain',z), y = height(x,z);
    const section = profile(z);
    const n = section.length;
    section.forEach(([offset,rise,paint],j) => {
      offsets.push(offset);
      vertices.push(x+offset,y+rise,z);
      color.setHex(paint).multiplyScalar(paint === road ? 1 : .94+.06*Math.sin(z*2+j));
      colors.push(color.r,color.g,color.b);
      const k = i*n+j;
      if (i && j && j!==5 && j!==7) triangles.push(k-n-1,k-1,k,k-n-1,k,k-n);
    });
  }
  geo.setAttribute('position',new T.Float32BufferAttribute(vertices,3));
  geo.setAttribute('color',new T.Float32BufferAttribute(colors,3));
  geo.setIndex(triangles);
  geo.setAttribute('lane',new T.Float32BufferAttribute(offsets,1));
  geo.computeVertexNormals();
  const ground = new T.Mesh(geo,new T.MeshStandardMaterial({vertexColors:true,roughness:.92,flatShading:true}));
  ground.material.onBeforeCompile = shader => {
    shader.vertexShader = 'attribute float lane; varying vec4 vRoad;\n'+shader.vertexShader.replace(
      '#include <begin_vertex>', '#include <begin_vertex>\nvRoad = vec4(position,lane);');
    shader.fragmentShader = 'varying vec4 vRoad;\n'+FIELD_NOISE+shader.fragmentShader.replace('#include <map_fragment>', `
      float side = abs(vRoad.w);
      vec2 p = vRoad.xz;
      float detail = 1.-smoothstep(.025,.15,length(fwidth(p)));
      if (side < 6.) {
        float gravel = fieldNoise(p*94.)-.5;
        float scuff = fieldNoise(p*vec2(3.,.17))-.5;
        float wheel = abs(abs(side-2.9)-.84);
        float wear = 1.-smoothstep(.05,.48,wheel+scuff*.24);
        diffuseColor.rgb *= 1.1 + .56*detail*gravel + scuff*.17 - wear*.17
          + .21*(fieldNoise(p*6.)-.5) + .13*fieldNoise(p*.7);
      } else {
        vec2 wall = vec2(p.x+p.y,vRoad.y+.19*p.y);
        float strata = fieldNoise(wall*vec2(.46,1.8))+.42*fieldNoise(wall*3.2);
        diffuseColor.rgb *= .52 + strata*.52 + .18*fieldNoise(wall*11.);
      }
    `);
  };
  ground.receiveShadow = true;
  return ground;
}

function landscape(map: RideMap, index: number) {
  const group = new T.Group(), start = index*length;
  const mountain = map === 'mountain', height = surface(map);
  let seed = (Math.imul(index,912271)+731)>>>0;
  const random = () => (seed = (Math.imul(seed,1664525)+1013904223)>>>0)/4294967296;
  const boxes: T.Object3D[] = [], trees: T.Object3D[] = [], rocks: T.Object3D[] = [];
  function put(batch: T.Object3D[],x:number,y:number,z:number,w:number,h:number,d:number,c:number) {
    const o = new T.Object3D();
    o.position.set(x,y,z); o.scale.set(w,h,d); o.userData.c = c;
    batch.push(o);
    return o;
  }
  if (mountain) {
    group.add(ridge(start));
    for (let i=0; i<length; i+=2) {
      const z = start+i, x = pathX(map,z), y = height(x,z);
      const dx = pathX(map,z+2)-x, dy = height(x,z+2)-y;
      function strip(offset:number,h:number,w:number,t:number,c:number) {
        const o = put(boxes,x+offset+dx*.5,y+h+dy*.5,z+1,w,t,Math.hypot(dx,dy,2)+.014,c);
        o.lookAt(x+offset+dx,y+h+dy,z+2);
      }
      for (const side of [-1,1]) {
        strip(side*5.66,.012,.14,.012,stripe);
        strip(side*6.98,.69,.13,.26,0xaeb6bb);
        strip(side*6.98,.82,.17,.035,0xe1dfd2);
        if (i%4===0) put(boxes,x+side*7.02,y+.42,z,.14,.86,.12,0x616b71);
        if (i%12===0) {
          put(boxes,x+side*6.95,y+1,z,.14,.44,.14,0x373834);
          put(boxes,x+side*6.95,y+1.12,z,.15,.13,.15,0xff8725);
        }
      }
      if (i%8<4) strip(0,.014,.16,.015,0xffbf4f);
    }
  }
  for (let i=0;i<(mountain?44:32);i++) {
    const z = start+random()*length, side = random()>.5 ? 1 : -1;
    const offset = mountain ? 9.2+random()**2*31 : 11+random()**2*96;
    const x = pathX(map,z)+side*offset;
    const y = height(x,z) + (mountain ? slopeHeight(side*offset,z)-.35 : 0);
    const h = 3+random()*8, r = h*(.14+random()*.07);
    if (i%3 && !(mountain && side>0 && offset<19)) {
      put(boxes,x,y+h*.25-.45,z,r*.15,h*.6+1,r*.15,0x554538);
      const shade = [0x243f32,0x405538,0x395443,0x53603e][i%4];
      for (let k=0;k<3;k++) put(trees,x,y+h*(.44+k*.175),z,r*(1-k*.2),h*.48,r*(1-k*.2),shade).rotation.y = random()*3;
    } else {
      const s = mountain ? Math.min(offset-8.5,1+random()*3) : .25+random()*1.4;
      const rock = put(rocks,x,y,z,s,s*(.5+random()),s*1.4,i%2?stone:0x665f54);
      rock.rotation.set(random(),random()*3,random());
    }
  }
  if (mountain) {
    for (let i=0; i<18; i++) {
      const z = start+random()*length, x = pathX(map,z);
      const h = 7+random()*9;
      const y = height(x,z)-2.1;
      put(boxes,x-10,y+h*.28,z,.31,h*.66,.31,0x51412f);
      for (let k=0;k<4;k++) {
        const r = h*(.17-.025*k);
        put(trees,x-10,y+h*(.4+k*.15),z,r,h*.39,r,0x2c4939).rotation.y=random()*4;
      }
    }
  }
  const pack = (objects:T.Object3D[], geo:T.BufferGeometry) => {
    if (!objects.length) { geo.dispose(); return; }
    const batch = new T.InstancedMesh(geo,new T.MeshStandardMaterial({roughness:.91,flatShading:true}),objects.length);
    objects.forEach((o,i) => {
      o.updateMatrix(); batch.setMatrixAt(i,o.matrix); batch.setColorAt(i,new T.Color(o.userData.c));
    });
    batch.castShadow = batch.receiveShadow = true;
    group.add(batch);
  };
  pack(boxes,new T.BoxGeometry());
  pack(trees,new T.ConeGeometry(1,1,8));
  pack(rocks,new T.DodecahedronGeometry());
  return group;
}

export class Scenery {
  readonly group = new T.Group();
  private tiles = new Map<number,T.Group>();
  private current = Infinity;
  private map: RideMap;
  constructor(map:RideMap) { this.map = map; }
  update(z:number) {
    const center = Math.floor(z/length);
    if (center===this.current) return;
    this.current = center;
    for (const [i,tile] of this.tiles) {
      if (Math.abs(i-center)>4) { releaseGroup(tile); this.tiles.delete(i); }
    }
    for (let i=center-4;i<=center+4;i++) {
      let tile = this.tiles.get(i);
      if (!tile) {
        tile = landscape(this.map,i);
        this.tiles.set(i,tile);
        this.group.add(tile);
      }
      // Only nearby sections can cast into the 48 m sun camera.
      for (const child of tile.children) {
        if (child instanceof T.InstancedMesh) child.castShadow = Math.abs(i-center)<=1;
      }
    }
  }
  dispose() { releaseGroup(this.group); this.tiles.clear(); }
}
