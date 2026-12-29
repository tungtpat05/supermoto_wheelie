# Supermoto Wheelie 3D

[![Live Demo](https://img.shields.io/badge/🎮_Play_Online-wheelietime.stup.id.vn-2ea44f?style=for-the-badge)](https://wheelietime.stup.id.vn)

[![React 19](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black)](https://react.dev/)
[![Three.js](https://img.shields.io/badge/Three.js-r186-black?style=flat-square&logo=threedotjs&logoColor=white)](https://threejs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-Ready-3178C6?style=flat-square&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Vite](https://img.shields.io/badge/Vite-Bundler-646CFF?style=flat-square&logo=vite&logoColor=white)](https://vite.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=flat-square)](https://opensource.org/licenses/MIT)

A lightweight, high-performance 3D motorcycle wheelie simulator running directly in the browser with no plugins, servers, or databases required.

Built with **React 19**, **Three.js**, **TypeScript**, and **Vite**.

---

## YZ125 stunt mode

![Yamaha ride and wheelie poses in Blender](docs/YZ125.jpg)

Use the translucent selectors at the top right to switch bikes, helmets, map and
mode. Yamaha YZ125 uses the manual controls below. Fantasy Thunder 250 and
Fantic XXF 450 retain their original automatic handling and wheel effects. All
three can ride on the concrete yard, Mountain Road or the Grassland dirt trail.

| Mode | Goal |
| --- | --- |
| Freeride | Ride freely without a clock or gate markers. |
| Training School | Accelerate, lift, hold for 3 m and land. |
| Endless Wheelie | Land the longest possible wheelie. Selecting this in the bounded yard opens Grassland. |
| Slow Race | Stay on one wheel from 10 m to 22 m, inside the lane. The longest time wins. Keep moving forward at 1 m/s or more. |
| Stunt Challenge | Lift, balance, stand on the YZ or reach 60° on an automatic, then land for a triple score. |
| Precision Landing | Put the front wheel down within 3 m of the 18 m line, between the flags. |
| Slalom | Clear all six gates in order as quickly as possible. |
| Ghost Replay | Finish the 250 m sprint between the flags. Press R to race your fastest saved ride. |
| Online Free Roam | Ride with up to seven others connected to the same server and map. |

Ghost data is sampled at 10 Hz for up to five minutes per attempt. Personal
bests are local to this browser, bike and map. Press R to reset your attempt.
Mountain guardrails and yard barriers trigger a crash. Trees, rocks, markers
and remote bikes are scenery without collision.

### Keyboard

| Key | YZ125 action |
| --- | --- |
| Shift | Start or stop engine |
| W | Throttle |
| Space | Hold clutch open |
| Q / E | Shift down / up |
| A / D | Turn |
| S / F | Rear / front brake |
| Up / Down | Shift weight forward / back |
| X | Stand on pegs while held |
| C | Switch chase and helmet camera |
| Drag / scroll | Orbit and zoom in chase view |
| R | Reset attempt |

For the in-game exercise, hold Space + W to build revs. Release Space and lean
back with Down. Ease off W as the pitch meter rises. Tap S to bring the front
down. Holding W alone on flat tarmac keeps the front grounded.

- Clear the six pairs of markers in order for a time. Missed gates invalidate
  the record. The perimeter triggers a crash and the gate markers allow passage.
- A lift qualifies above 0.22 radians while moving. Hold the green zone with
  low angular velocity for extra points. Pass a gate on one wheel for 150 points.
  Standing raises the multiplier and a soft landing banks 1.5x.
- Local storage retains best distance per bike and map and fastest clean time.
  Recent attempts last for the session.

### Development

Use Node 24 with npm. Run `npm ci`, then `npm run dev`. Use `npm test` for
physics, geometry, crash, terrain and IK suites. The geometry test loads the
actual GLB with texture decoding stubbed. Validate lighting, audio, camera
framing and latency in the target browser.

`npm run build` produces the full site. `npm run build:offline` creates
`artifacts/YZ125.html` with all three bikes, four helmets and three maps.
Open the file directly in a WebGL 2 browser for single-player modes.

For multiplayer, run `npm run dev` or `npm run build` followed by
`npm run preview`. Open the same URL in two tabs and select Online Free Roam
on the same map. The Vite plugin relays bike IDs and poses over a same-origin
WebSocket at `/ride-room/<map>/<bike>`. Each remote rider uses the ADV helmet.
Rooms are ephemeral and intended for a trusted group. A static host needs the
relay mounted on its HTTP server and WebSocket forwarding to offer this mode.
No public server is configured by the project.

### Model pipeline and limits

The tuned 120 Hz model approximates a two-stroke power band, clutch coupling,
six gears, pitch, lean and suspension. Ratios and dimensions are gameplay tuning.
The articulated rider uses two-bone IK and stays attached during a fall.
Blender replaces the fused wheel areas with dedicated tyres, spokes, rims,
rotors, axles and calipers. The rotors spin with the hubs. The caliper brackets
move with the lower fork and swingarm. The chain is a fixed visual guide.
The remaining scan and rebuilt parts may have small seams at the joins.

The optimized GLB is checked in. To regenerate it, extract the original
`src/assets/glbmodel/bike/yamaha_yz_125.glb` from commit `ce15eaa`. Use
separate input and output paths with Blender 5.3.

```sh
blender -b --factory-startup --python-exit-code 1 -P scripts/rig-yz125.py -- original.glb output.glb
blender -b --factory-startup --python-exit-code 1 -P scripts/inspect-yz125.py -- output.glb artifacts/YZ125.blend
```

Play the Blender timeline to inspect both wheels at 1 m/s.


## 📄 License

This project is licensed under the MIT License.
