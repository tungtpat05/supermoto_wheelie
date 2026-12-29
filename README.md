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

The default Yamaha starts on the industrial practice pad. Garage switches to the
grassland and also offers the original Fantic and Thunder with their arcade handling.
The image shows the rig in studio lighting. Browser lighting, the number on the jersey
and the map are rendered separately.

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
`artifacts/YZ125.html` with the YZ, ADV helmet and both environments embedded.
Open it directly in a WebGL 2 browser.

### Model pipeline and limits

The tuned 120 Hz model approximates a two-stroke power band, clutch coupling,
six gears, pitch, lean and suspension. Ratios and dimensions are gameplay tuning.
The articulated rider uses two-bone IK and stays attached during a fall.
Small seams are possible near the fork and chain where the original scan was fused.

The optimized GLB is checked in. To regenerate it, extract the original
`src/assets/glbmodel/bike/yamaha_yz_125.glb` from commit `ce15eaa`. Use
separate input and output paths with Blender 5.3.

```sh
blender -b --factory-startup --python-exit-code 1 -P scripts/rig-yz125.py -- original.glb output.glb
```


## 📄 License

This project is licensed under the MIT License.
