import * as T from 'three';
import { getBikeConfig } from './BikeConfigs';
import { DEFAULT_HELMET_ID } from './Rider/HelmetConfig';
import { loadBikeModel } from './BikeLoader';
import { PhysicsEngine } from './PhysicsEngine';
import type { SupermotoParts } from './SupermotoMesh';
import { interpolate, poseOf, type Pose, type RideSession } from './RideSession';
import { usesManualGearbox } from './ManualBike';
import type { RideMap } from './Routes';

class Replica {
  private physics = new PhysicsEngine();
  private bike?: SupermotoParts;
  private disposed = false;
  private tint?: T.MeshBasicMaterial;
  private originals = new Map<T.Mesh,T.Material | T.Material[]>();
  private current?: Pose;
  target?: Pose;
  updated = performance.now();

  constructor(scene:T.Scene,map:RideMap,bike:string,ghost:boolean) {
    this.physics.setupRide(usesManualGearbox(bike),map);
    loadBikeModel(bike).then(async parts=>{
      this.bike = parts;
      if (this.disposed) { this.dispose(); return; }
      await parts.rider.setHelmet(DEFAULT_HELMET_ID).catch(()=>{});
      if (this.disposed) return;
      if (ghost) {
        const tint = this.tint = new T.MeshBasicMaterial({color:0x76e7ff,transparent:true,opacity:.24,depthWrite:false});
        parts.bikeGroup.traverse(m=>{
          if (m instanceof T.Mesh) {
            this.originals.set(m,m.material);
            m.material = tint;
            m.castShadow = false;
          }
        });
      }
      parts.bikeGroup.visible = false;
      scene.add(parts.bikeGroup);
    }).catch(error=>console.warn('Rider load failed',error));
  }

  update(dt:number) {
    const parts = this.bike, target = this.target;
    if (!parts) return;
    parts.bikeGroup.visible = !!target;
    if (!target) { this.current = undefined; return; }
    const jump = !this.current || Math.hypot(this.current[0]-target[0],this.current[1]-target[1])>12;
    const pose = this.current = !this.current || jump || this.tint ? target :
      interpolate(this.current,target,1-Math.exp(-dt*17));
    const p = this.physics;
    const [x,z,pitch,roll,yaw,speed,stand,lean] = pose;
    Object.assign(p,{positionX:x,positionZ:z,pitch,roll,speed});
    if (p.yz && parts.rig) {
      Object.assign(p.yz,{heading:yaw,standing:stand,lean});
      parts.rig.update(dt,p,p.yz,parts.bikeGroup,parts.bodyGroup,parts.rider);
    } else {
      const y = p.heightAt(x,z-.85);
      const angle = pitch+Math.atan2(p.heightAt(x,z+.85)-y,1.7);
      parts.bikeGroup.position.set(x,y+.85*Math.sin(angle),z);
      parts.bodyGroup.rotation.set(-angle,yaw,roll,'YXZ');
      parts.rider.poseArcade(pitch, roll, lean, stand, speed, dt);
    }
  }

  dispose() {
    this.disposed = true;
    this.bike?.bikeGroup.removeFromParent();
    this.bike?.rig?.dispose();
    this.bike?.wheelRotationEffect?.dispose();
    this.originals.forEach((mat,mesh)=>{ mesh.material = mat; });
    this.originals.clear();
    this.bike?.rider.dispose();
    this.tint?.dispose();
  }
}

export class RidePeers {
  private socket?: WebSocket;
  private peers = new Map<number,Replica>();
  private ghost?: Replica;
  private nextSend = 0;
  private status = 'Connecting…';
  private scene:T.Scene;
  private bike:string;
  private session:RideSession;

  constructor(scene:T.Scene,session:RideSession,bike:string) {
    this.scene = scene;
    this.bike = bike;
    this.session = session;
    if (session.mode!=='online') return;
    if (location.protocol==='file:') { this.status='Online requires a ride server'; return; }
    const url = (location.protocol==='https:'?'wss://':'ws://')+location.host+'/ride-room/'+session.map+'/'+bike;
    const ws = this.socket = new WebSocket(url);
    ws.onopen = ()=>{ this.status=''; };
    ws.onclose = ()=>{ this.status='Disconnected · R to reconnect'; this.clear(); };
    ws.onmessage = event=>{
      const {id,bike,pose} = JSON.parse(event.data);
      let rider = this.peers.get(id);
      if (!pose) { rider?.dispose(); this.peers.delete(id); return; }
      if (!rider) {
        rider = new Replica(scene,session.map,getBikeConfig(bike).id,false);
        this.peers.set(id,rider);
      }
      rider.target = pose;
      rider.updated = performance.now();
    };
  }

  update(dt:number,b:PhysicsEngine) {
    if (this.session.mode==='ghost') {
      const pose = this.session.ghost();
      if (pose) this.ghost ??= new Replica(this.scene,this.session.map,this.bike,true);
      if (this.ghost) {
        this.ghost.target = pose ?? undefined;
        this.ghost.update(dt);
      }
    }
    if (!this.socket) return;
    const now = performance.now();
    if (now>=this.nextSend && this.socket.readyState===WebSocket.OPEN && this.socket.bufferedAmount<4096) {
      this.socket.send(JSON.stringify(poseOf(b)));
      this.nextSend = now+66;
    }
    for (const [id,peer] of this.peers) {
      if (now-peer.updated>5000) { peer.dispose(); this.peers.delete(id); }
      else peer.update(dt);
    }
  }

  describe() { return this.status || 'Online · '+(1+this.peers.size)+'/8 riders · Same server and map'; }
  private clear() { this.peers.forEach(peer=>peer.dispose()); this.peers.clear(); }
  dispose() {
    this.ghost?.dispose();
    if (this.socket) {
      this.socket.onmessage = this.socket.onclose = null;
      this.socket.close();
    }
    this.clear();
  }
}
