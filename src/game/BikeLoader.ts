import { BikeRig } from './BikeRig';
import { FANTIC_ID, KTM_F_ID, KTM_ID, NONAME1_ID, NONAME2_ID, PINK_ID, usesManualGearbox } from './ManualBike';
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { getBikeConfig } from './BikeConfigs';
import { createSupermotoBike, type SupermotoParts } from './SupermotoMesh';
import { WheelRotationEffect } from './WheelRotationEffect';
import { StickRider } from './Rider/StickRider';
import { getRiderConfig } from './Rider/RiderConfig';

// In-memory cache for raw loaded GLTF scenes to avoid re-fetching 26MB files
const gltfSceneCache = new Map<string, THREE.Group>();
const gltfLoader = new GLTFLoader();

/**
 * Loads a bike model by its configuration and packages it into SupermotoParts
 */
export async function loadBikeModel(
  bikeId: string,
  onProgress?: (percent: number) => void
): Promise<SupermotoParts> {
  const config = getBikeConfig(bikeId);

  // Fallback to procedural bike if requested or no GLB
  if (config.modelType === 'procedural' || !config.modelUrl) {
    if (onProgress) onProgress(100);
    return createSupermotoBike();
  }

  // Check cache or load asynchronously
  let rawGroup = gltfSceneCache.get(config.id);

  if (!rawGroup) {
    const gltf = await new Promise<any>((resolve, reject) => {
      gltfLoader.load(
        config.modelUrl!,
        (data) => resolve(data),
        (event) => {
          if (event.lengthComputable && onProgress) {
            const percent = Math.round((event.loaded / event.total) * 100);
            onProgress(percent);
          }
        },
        (error) => reject(error)
      );
    });

    rawGroup = gltf.scene as THREE.Group;

    // Optimize materials and enable realistic shadows
    rawGroup.traverse((child) => {
      if ((child as THREE.Mesh).isMesh) {
        const mesh = child as THREE.Mesh;
        mesh.castShadow = true;
        mesh.receiveShadow = true;

        if (mesh.material) {
          const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
          materials.forEach((mat) => {
            if (mat instanceof THREE.MeshStandardMaterial) {
              mat.roughness = Math.max(0.2, mat.roughness);
              mat.envMapIntensity = 1.0;
              // If emissive map exists, prevent excessive blinding
              if (mat.emissiveMap) {
                mat.emissiveIntensity = 0.35;
              }
            }
          });
        }
      }
    });

    gltfSceneCache.set(config.id, rawGroup);
  }

  if (onProgress) onProgress(100);

  // Clone cached model for independent scene placement
  const clonedModel = rawGroup.clone(true);

  // Setup hierarchical structure matching SupermotoParts
  const bikeGroup = new THREE.Group();
  const bodyGroup = new THREE.Group();
  bikeGroup.add(bodyGroup);

  // Transform container for model rotation, offset, and scale
  const transform = config.modelTransform || {
    scale: 1.0,
    rotationY: -Math.PI / 2,
    offsetY: 0.55,
    fenderTip: [0, 0.88, -1.08] as [number, number, number],
    riderOffset: [0, 0.88, -0.15] as [number, number, number],
  };

  clonedModel.position.set(0, transform.offsetY, 0);
  clonedModel.rotation.y = transform.rotationY;
  clonedModel.scale.setScalar(transform.scale);
  bodyGroup.add(clonedModel);

  const rig = usesManualGearbox(bikeId) ? new BikeRig(clonedModel, bodyGroup, bikeId) : undefined;
  const wheelRotationEffect = !rig && config.wheelVisualConfig
    ? new WheelRotationEffect(clonedModel, config.wheelVisualConfig)
    : undefined;

  // All IK/contact anchors share bodyGroup's local space, including terrain tilt.
  const rider = new StickRider(getRiderConfig(bikeId), config.color, true);
  await rider.ready;
  const riderGroup = rider.group;
  bodyGroup.add(riderGroup);

  // Fender Tip & Sparks emitter
  const fenderTip = new THREE.Vector3(
    transform.fenderTip[0],
    transform.fenderTip[1],
    transform.fenderTip[2]
  );
  const sparksEmitter = new THREE.Group();
  sparksEmitter.position.copy(fenderTip);
  bodyGroup.add(sparksEmitter);

  // Exhaust Tip & Exhaust smoke emitter
  const exhaustTip = bikeId === FANTIC_ID ? new THREE.Vector3(-.113,.768,-.666)
    : bikeId === KTM_ID ? new THREE.Vector3(-.098,.712,-.670)
    : bikeId === KTM_F_ID ? new THREE.Vector3(-.089,.769,-.694)
    : bikeId === PINK_ID ? new THREE.Vector3(-.115,.761,-.649)
    : bikeId === NONAME1_ID ? new THREE.Vector3(-.075,.765,-.615)
    : bikeId === NONAME2_ID ? new THREE.Vector3(-.103,.747,-.664)
    : rig ? new THREE.Vector3(-.108,.762,-.713) : new THREE.Vector3(0, 0.78, -0.98);
  const exhaustEmitter = new THREE.Group();
  exhaustEmitter.position.copy(exhaustTip);
  bodyGroup.add(exhaustEmitter);

  // The other scans are still single meshes and use the rim overlays.
  const frontWheel = rig?.front ?? new THREE.Group();
  const rearWheel = rig?.rear ?? new THREE.Group();
  if (!rig) {
    frontWheel.position.set(0,.44,.85);
    rearWheel.position.set(0,.44,-.85);
    bodyGroup.add(frontWheel,rearWheel);
  }

  return {
    bikeGroup,
    bodyGroup,
    frontWheel,
    rearWheel,
    riderGroup,
    fenderTip,
    sparksEmitter,
    exhaustEmitter,
    rig,
    wheelRotationEffect,
    rider,
  };
}
