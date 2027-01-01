import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { WebSocket } from 'ws';
import { rideRoom } from './ride-room.ts';
import { PhysicsEngine } from '../src/game/PhysicsEngine.ts';
import { TICK, FANTIC_ID } from '../src/game/ManualBike.ts';
import { RideSession } from '../src/game/RideSession.ts';
import { WheelieHistoryTracker } from '../src/game/WheelieHistory.ts';
import { GATES, gateX, MAPS } from '../src/game/Routes.ts';

const keys = { throttle:false,rearBrake:false,steerLeft:false,steerRight:false };
const records = new Map();
Object.defineProperty(globalThis,'localStorage',{value:{
  getItem:key=>records.get(key)??null, setItem:(key,value)=>records.set(key,value),
}});

function trial(mode,pre,release) {
  const p = new PhysicsEngine(), h = new WheelieHistoryTracker();
  const s = new RideSession('park',mode,FANTIC_ID);
  p.setupRide(true,'park');
  for (let j=0; j<900; j++) {
    const t=j-pre;
    const f=p.update(TICK,{ ...keys, throttle:t<release, leanBack:t>=0 && t<release,
      clutch:t>=0 && t<60, rearBrake:mode==='slow' && p.positionZ>=22, stand:mode==='stunt' && t>=94 });
    s.step(p,f,h.update(f,true));
    assert.ok(!p.isCrashed);
  }
  const result = s.describe(p);
  s.reset();
  assert.doesNotMatch(s.describe(p),/retry/);
  return result;
}
for (const [mode,pre,release] of [['school',0,95],['slow',106,110],['stunt',0,99],['landing',60,113],['endless',0,95]]) {
  const result=trial(mode,pre,release);
  assert.match(result,/New best/);
  console.log('PASS',mode,result);
}
assert.doesNotMatch(trial('slow',0,95),/New best/);
assert.doesNotMatch(trial('landing',0,95),/New best/);

for (const map of Object.keys(MAPS)) {
  for (const yz of [true,false]) {
    const p = new PhysicsEngine();
    p.setupRide(yz,map,true);
    for (const gate of GATES) {
      p.positionX = gateX(map,gate);
      p.positionZ = gate.z-.01;
      p.speed = 9;
      p.update(TICK,keys);
    }
    assert.equal(p.course.gates,6);
    p.reset();
    assert.equal(p.course.gates,0);
    if (map!=='field') {
      p.positionX = map==='park'?49:6.7;
      p.update(TICK,keys);
      assert.ok(p.isCrashed);
    }
    p.setupRide(yz,map,false);
    p.speed = 8;
    p.positionZ = GATES[0].z-.01;
    p.update(TICK,keys);
    assert.equal(p.course.nextGate,0);
  }
}
console.log('PASS all routes, slalom, barriers and free ride');

const p = new PhysicsEngine();
p.setupRide(true,'park');
const trialGhost = new RideSession('park','ghost',FANTIC_ID);
for (let i=0;i<3200;i++) trialGhost.step(p,p.update(TICK,{...keys,throttle:true}),null);
assert.match(trialGhost.describe(p),/New best/);
const replay = new RideSession('park','ghost',FANTIC_ID);
p.reset();
for (let i=0;i<100;i++) replay.step(p,p.update(TICK,{...keys,throttle:true}),null);
assert.ok(Math.abs(replay.ghost()[1]-p.positionZ)<.03);
assert.doesNotMatch(new RideSession('field','ghost',FANTIC_ID).describe(p),/Race your ghost/);
console.log('PASS 250 m record, replay interpolation and storage per map');

const server = createServer();
rideRoom(server);
server.listen(0,'127.0.0.1');
await once(server,'listening');
const host = '127.0.0.1:'+server.address().port;
const clients = ['park/'+FANTIC_ID,'park/ktm_exc_450','field/'+FANTIC_ID].map(path =>
  new WebSocket('ws://'+host+'/ride-room/'+path,{origin:'http://'+host}));
try {
  await Promise.all(clients.map(c=>once(c,'open')));
  const [sender,receiver,other] = clients;
  let leaked=false;
  other.on('message',()=>{leaked=true;});
  const nextFrame = () => once(receiver,'message',{signal:AbortSignal.timeout(3000)}).then(([data])=>JSON.parse(data));
  const pose = [1,10,.4,0,0,4,.1,0];
  const first = nextFrame();
  sender.send(JSON.stringify(pose));
  const data = await first;
  assert.deepEqual(data.pose,pose);
  assert.equal(data.bike,FANTIC_ID);
  const last = nextFrame();
  sender.close();
  assert.equal((await last).pose,null);
  assert.equal(leaked,false);
  console.log('PASS online ride relay, separate maps and disconnect');
} finally {
  clients.forEach(client=>client.terminate());
  server.close();
}
