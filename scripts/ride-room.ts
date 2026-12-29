import type { ViteDevServer } from 'vite';
import { WebSocketServer, WebSocket } from 'ws';
import { MAPS } from '../src/game/Routes.ts';

// Same-origin, non-persistent free ride. Only relay poses to the same map.
export function rideRoom(server: NonNullable<ViteDevServer['httpServer']>) {
  const sockets = new WebSocketServer({ noServer:true, maxPayload:512 });
  const peers = new Map<WebSocket,{map:string,id:number}>();
  let counter = 0;
  server.on('upgrade',(request,socket,head)=>{
    if (!request.url?.startsWith('/ride-room/')) return;
    const [map,bike] = request.url.slice('/ride-room/'.length).split('/');
    if (!bike || !/^[a-z0-9_-]{1,48}$/.test(bike)) { socket.destroy(); return; }
    const host = request.headers.host;
    if (!Object.hasOwn(MAPS,map) || !host || !['http://'+host,'https://'+host].includes(request.headers.origin ?? '') ||
        [...peers.values()].filter(p=>p.map===map).length>=8) {
      socket.destroy();
      return;
    }
    sockets.handleUpgrade(request,socket,head,client=>{
      const id = ++counter;
      peers.set(client,{id,map});
      let last = 0;
      const broadcast = (pose:number[] | null) => {
        const frame = JSON.stringify({id,bike,pose});
        for (const [other,peer] of peers) {
          if (peer.map===map && other!==client && other.readyState===WebSocket.OPEN && other.bufferedAmount<4096)
            other.send(frame);
        }
      };
      client.on('message',raw=>{
        if (Date.now()-last<40) return;
        last = Date.now();
        let pose;
        try { pose = JSON.parse(raw.toString()); } catch { return; }
        if (Array.isArray(pose) && pose.length===8 && pose.every(v=>Number.isFinite(v) && Math.abs(v)<1e6)) broadcast(pose);
      });
      client.on('error',()=>client.terminate());
      client.on('close',()=>{ peers.delete(client); broadcast(null); });
    });
  });
  server.on('close',()=>{ for (const client of peers.keys()) client.terminate(); sockets.close(); });
}
