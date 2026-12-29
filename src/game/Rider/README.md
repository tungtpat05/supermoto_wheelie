# FOX Rider V2

`BikeLoader` mounts a `StickRider` in bike space. Each player or replica gets its own
skeleton and helmet anchor. Geometry and textures are shared. The GLB stores a
bind pose and painted weights. `FoxRider.ts` solves IK every frame in Three.js.
The neck ends inside the interchangeable helmet.

## Rebuild the model

From the repository root, use Python with numpy, scipy, opencv-python and Pillow,
then Blender 5.3. Adjust the Blender path to your installation.

```powershell
python scripts/rider-v2/rebuild.py
& D:\blender.exe -b --factory-startup --python-exit-code 1 -P scripts/rider-v2/export.py
node scripts/verify-rider.mjs
```

The source is `src/assets/glbmodel/bike/human_sample.glb`. The loft cross sections
and joint landmarks are fitted specifically to this scan in millimetres.
The script transfers surface colour and normals to closed overlapping shells
and reconstructs occluded areas. It generates a packed `artifacts/rider-v2/RiderV2.blend`
and replaces `src/assets/glbmodel/rider/fox_rider_v2.glb`. Save hand edits separately
before regenerating. The model uses metres in game.

## Fit a rider to a bike

Edit `RIDER_CONFIGS` in `RiderConfig.ts`, using the GLB filename without `.glb`.
Coordinates are in the **game bike's `bodyGroup`**, after the GLB's import transform:
`x` is left/right (+X rider's left), `y` is up, `z` is forward. Units are meters.
They are not world coordinates or the GLB's quantized vertex coordinates.

- `seat` positions the pelvis.
- `leftHandlebar` / `rightHandlebar` position the hands.
- `leftFootPeg` / `rightFootPeg` position the feet.
- The V2 skeleton supplies body proportions. The optional dimensions in
  `RiderConfig.ts` apply to fallback markers while loading or in headless tests.

Adjust these anchors for each model. Arm IK subtracts the rotated palm offset
to locate the wrist. Leg IK solves from hip to knee to the sole contact on the peg.
Each boot is weighted entirely to its Foot bone, which follows the shin. The toe
drop is built into the mesh so the whole shell pivots around the peg. Beyond reach
the solver extends the limb to maintain contact. Crashes release the handlebars.

## Debug

During `npm run dev`, set `RIDER_DEBUG_ENABLED = true` in `RiderConfig.ts`
to enable markers in the game. The game HUD has no debug toggle.
Production builds do not construct debug markers.

Marker colors: yellow seat, green left grip, cyan right grip, pink left peg,
purple right peg, white helmet center. Debug markers render through the model.

For a stationary side/front inspection, open `/scripts/rider-visual-check.html`
on the development server. It supports bike/helmet selection, both sides, debug
markers, lean, stand, crash tuck and wheelie poses. The original wheel-effect check page remains separate.

## Add or fit a helmet

Put `.glb` files in `src/assets/glbmodel/helmet/`. Vite discovers them automatically;
restart the development server after adding files if the option is not updated.
The helmet ID is the filename without `.glb` (for example `fox_mx_blue`).
No bike GLB edits are needed.

In `HelmetConfig.ts`, add an entry to `HELMET_TRANSFORMS`. The arguments are
uniform scale, downward pitch in degrees, height offset in mm and forward offset
in mm. Use FOX V1 Solid as the size reference and FOX MX Blue for the eye line.

```ts
my_helmet: fitHelmet(1, 0, 0, 0),
```

`HelmetLoader` centers the clone and fits its height to `targetHeight` (meters),
then applies `scale`, `rotation` and `position` relative to `HelmetAnchor`.
Adjust the per-helmet rotation if its exported forward axis differs.

Choose a helmet in the HUD's **HELMET** menu. `selectedHelmetId` is independent
React state in `GameCanvas.tsx`; call `setSelectedHelmetId('fox_mx_blue')` to change it
in code. `DEFAULT_HELMET_ID` in `HelmetConfig.ts` chooses the initial helmet.
Switching bikes preserves this state and reattaches the selected helmet to the new
rider. Helmet loads are cached and request tokens discard stale load results.
While loading, the current helmet remains visible. A load failure is shown in the
HUD; choose another helmet to retry. If the folder is empty, the rider stays headless
until a helmet is supplied.

Run the numerical contact/IK checks with `node scripts/verify-rider.mjs`.
