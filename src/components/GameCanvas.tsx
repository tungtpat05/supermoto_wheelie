import { TICK, usesManualGearbox, type Controls } from '../game/ManualBike';
import React, { useEffect, useRef, useState, useCallback } from 'react';
import * as THREE from 'three';
import { createSupermotoBike, type SupermotoParts } from '../game/SupermotoMesh';
import { EnvironmentManager } from '../game/EnvironmentManager';
import { RideSession, readSaved, saveSetting } from '../game/RideSession';
import { RidePeers } from '../game/RidePeers';
import type { Mode, RideMap } from '../game/Routes';
import { PhysicsEngine, type PhysicsState } from '../game/PhysicsEngine';
import { BikeCrashPose } from '../game/BikeCrashPose';
import { audioEngine } from '../audio/AudioEngine';
import { HUD } from './HUD';
import { QUALITY_PRESETS, isGraphicsQuality, type GraphicsQuality } from '../game/GraphicsQuality';
import { BIKES_DATABASE, DEFAULT_BIKE_ID, getBikeConfig } from '../game/BikeConfigs';
import { computeKtmFPovFov, computeKtmFPovPitch, KTM_F_POV } from '../game/CockpitTFT';
import { KTM_F_ID } from '../game/ManualBike';
import { loadBikeModel } from '../game/BikeLoader';
import { WheelieHistoryTracker, type WheelieHistoryRecord } from '../game/WheelieHistory';
import { DEFAULT_HELMET_ID } from '../game/Rider/HelmetConfig';
import { RIDER_DEBUG_ENABLED } from '../game/Rider/RiderConfig';

const QUALITY_KEY = 'supermoto_wheelie_quality';

function recordKey(bike:string,map:RideMap) {
  return 'wheelie.best.'+bike+'.'+(map==='mountain'?map:map==='park');
}
const SELECTED_BIKE_KEY = 'supermoto_wheelie_selected_bike_v2';
const idle = (): Controls => ({ throttle:false, rearBrake:false, steerLeft:false, steerRight:false });

export const GameCanvas: React.FC = () => {
  const containerRef = useRef<HTMLDivElement>(null);

  // Game Engine Objects
  const physicsRef = useRef<PhysicsEngine>(new PhysicsEngine());
  const wheelieHistoryTrackerRef = useRef<WheelieHistoryTracker>(new WheelieHistoryTracker());
  const environmentRef = useRef<EnvironmentManager | null>(null);
  const bikePartsRef = useRef<SupermotoParts | null>(null);
  const sceneRef = useRef<THREE.Scene | null>(null);

  // Mouse Orbit Look Camera State
  const isDraggingRef = useRef<boolean>(false);
  const lastPointerPosRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });
  const orbitYawRef = useRef<number>(0);
  const orbitPitchRef = useRef<number>(0.25);
  const cameraDistanceRef = useRef<number>(4.8);

  const [selectedBikeId, setSelectedBikeId] = useState<string>(() => {
    const requested = new URLSearchParams(location.search).get('bike');
    if (requested && BIKES_DATABASE.some(b => b.id === requested)) return requested;
    return getBikeConfig(readSaved(SELECTED_BIKE_KEY) || readSaved('supermoto_wheelie_selected_bike') || DEFAULT_BIKE_ID).id;
  });
  const selectedBikeIdRef = useRef<string>(selectedBikeId);
  const [quality, setQuality] = useState<GraphicsQuality>(() => {
    const saved = readSaved(QUALITY_KEY);
    return isGraphicsQuality(saved) ? saved : 'High';
  });
  const qualityRef = useRef(quality);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const [fps, setFps] = useState(0);
  const [bikeError, setBikeError] = useState('');
  const bikeLoadingRef = useRef(true);
  const [engineRunning, setEngineRunning] = useState(false);
  const engineRunningRef = useRef(false);
  const [enginePrompt, setEnginePrompt] = useState(false);
  const enginePromptTimerRef = useRef<number | null>(null);
  const [isBikeLoading, setIsBikeLoading] = useState<boolean>(true);
  const [loadProgress, setLoadProgress] = useState<number>(0);
  const [selectedHelmetId, setSelectedHelmetId] = useState(DEFAULT_HELMET_ID);
  const [helmetLoading, setHelmetLoading] = useState(false);
  const [helmetError, setHelmetError] = useState('');

  // Keyboard Inputs State
  const inputsRef = useRef<Controls>(idle());
  const [session,setSession] = useState(()=>new RideSession(usesManualGearbox(selectedBikeId)?'park':'field','free',selectedBikeId));
  const active = useRef(session);
  const peers = useRef<RidePeers | null>(null);
  const [objective,setObjective] = useState('');
  const [pov,setPov] = useState<boolean>(() => {
    const params = new URLSearchParams(location.search);
    return params.get('pov') === '1' && selectedBikeId === KTM_F_ID;
  });
  const povRef = useRef(pov);
  const cameraSnap = useRef(true);
  const held = useRef(new Set<string>());
  const toggleCamera = useCallback(() => {
    if (!physicsRef.current.yz) return;
    povRef.current = !povRef.current;
    setPov(povRef.current);
    cameraSnap.current = true;
  }, []);

  const [physicsState, setPhysicsState] = useState<PhysicsState>(() => new PhysicsEngine().getState());
  const [measuredPitchDeg, setMeasuredPitchDeg] = useState(0);
  const [wheelieHistory, setWheelieHistory] = useState<WheelieHistoryRecord[]>([]);
  const [bestWheelie, setBestWheelie] = useState(() => Number(readSaved(recordKey(selectedBikeId,session.map))) || 0);
  useEffect(() => {
    if (bestWheelie > 0) saveSetting(recordKey(selectedBikeId,session.map),String(bestWheelie));
  }, [bestWheelie,selectedBikeId,session.map]);

  const changeQuality = useCallback((next: GraphicsQuality) => {
    qualityRef.current = next;
    setQuality(next);
    saveSetting(QUALITY_KEY, next);
    const preset = QUALITY_PRESETS[next];
    const renderer = rendererRef.current;
    if (renderer) {
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, preset.pixelRatio));
      renderer.shadowMap.enabled = preset.shadows;
      renderer.shadowMap.needsUpdate = true;
    }
    environmentRef.current?.setQuality(next);
  }, []);
  // Restart Handler (Fixed: reset physics, environment terrain segments, rider and bike transforms)
  const handleRestart = useCallback(() => {
    held.current.clear();
    inputsRef.current = idle();
    cameraSnap.current = true;
    physicsRef.current.reset();
    active.current.reset();
    if (sceneRef.current && active.current.mode==='online') {
      peers.current?.dispose();
      peers.current=new RidePeers(sceneRef.current,active.current,selectedBikeIdRef.current);
    }
    setObjective(active.current.describe(physicsRef.current));
    wheelieHistoryTrackerRef.current.reset();
    environmentRef.current?.reset();
    orbitYawRef.current = 0;
    orbitPitchRef.current = 0.25;
    cameraDistanceRef.current = 4.8;
    isDraggingRef.current = false;
    engineRunningRef.current = false;
    setEngineRunning(false);
    setEnginePrompt(false);
    setMeasuredPitchDeg(0);
    audioEngine.setEngineRunning(false);
    physicsRef.current.setEngineRunning(false);

    if (bikePartsRef.current) {
      bikePartsRef.current.rig?.reset();
      bikePartsRef.current.wheelRotationEffect?.reset();
      bikePartsRef.current.bikeGroup.position.set(0, 0, 0);
      bikePartsRef.current.bodyGroup.rotation.set(0, 0, 0);
    }


    setPhysicsState(physicsRef.current.getState());
  }, []);

  const setRoute = useCallback((map:RideMap,mode:Mode) => {
    // The training yard has hard barriers. Endless runs use open terrain.
    if (mode==='endless' && map==='park') map='field';
    const bike = selectedBikeIdRef.current;
    const newSession = new RideSession(map,mode,bike);
    active.current = newSession;
    setSession(newSession);
    peers.current?.dispose();
    peers.current = sceneRef.current && mode==='ghost' ? new RidePeers(sceneRef.current,newSession,bike) : null;
    physicsRef.current.setupRide(usesManualGearbox(bike),map,mode==='slalom');
    environmentRef.current?.setRoute(map,mode);
    povRef.current = false;
    setPov(false);
    setWheelieHistory([]);
    setBestWheelie(Number(readSaved(recordKey(bike,map))) || 0);
    handleRestart();
  }, [handleRestart]);

  // Switch Bike Model Handler
  const switchBike = useCallback(async (bikeId: string) => {
    if (bikeLoadingRef.current || bikeId === selectedBikeIdRef.current) return;
    bikeLoadingRef.current = true;
    setBikeError('');
    const config = getBikeConfig(bikeId);
    setIsBikeLoading(true);
    setLoadProgress(15);

    try {
      const newParts = await loadBikeModel(bikeId, (progress) => {
        setLoadProgress(Math.max(15, progress));
      });

      if (!sceneRef.current) {
        newParts.rig?.dispose();
        newParts.wheelRotationEffect?.dispose();
        newParts.rider.dispose();
        return;
      }
      bikePartsRef.current?.rig?.dispose();
      bikePartsRef.current?.wheelRotationEffect?.dispose();
      bikePartsRef.current?.rider.dispose();

      if (sceneRef.current) {
        if (bikePartsRef.current) {
          sceneRef.current.remove(bikePartsRef.current.bikeGroup);
        }
        sceneRef.current.add(newParts.bikeGroup);
      }

      bikePartsRef.current = newParts;
      physicsRef.current.applyBikeTuning(config.physics);
      audioEngine.setSoundProfile(config.soundType);

      selectedBikeIdRef.current = bikeId;
      setSelectedBikeId(bikeId);
      setRoute(active.current.map,active.current.mode);
      saveSetting(SELECTED_BIKE_KEY, bikeId);

    } catch (err) {
      console.error('Failed to switch bike:', err);
      setBikeError('Failed to load bike. Please select another.');
    } finally {
      bikeLoadingRef.current = false;
      setIsBikeLoading(false);
    }
  }, [setRoute]);

  // Helmet selection is independent of bike selection; reattach it after any bike load.
  useEffect(() => {
    const rider = bikePartsRef.current?.rider;
    if (!rider || isBikeLoading) return;
    let cancelled = false;
    setHelmetLoading(Boolean(selectedHelmetId));
    setHelmetError('');
    rider.setHelmet(selectedHelmetId).catch(error => {
      if (cancelled) return;
      console.warn('Helmet load failed:', error);
      setHelmetError('Failed to load helmet. Please choose another.');
    }).finally(() => {
      if (!cancelled) setHelmetLoading(false);
    });
    return () => { cancelled = true; };
  }, [selectedHelmetId, isBikeLoading]);

  useEffect(() => {
    bikePartsRef.current?.rider.debug?.setEnabled(RIDER_DEBUG_ENABLED);
  }, [isBikeLoading]);

  // Keyboard Event Handlers
  useEffect(() => {
    const keys = held.current;
    const sync = () => {
      const yz = !!physicsRef.current.yz;
      const has = (code: string) => keys.has(code);
      inputsRef.current = {
        throttle: has('KeyW') || (!yz && has('ArrowUp')),
        rearBrake: has('KeyS') || (!yz && has('ArrowDown')),
        frontBrake: has('KeyF'), clutch: has('Space'), stand: has('KeyX'),
        steerLeft: has('KeyA') || has('ArrowLeft'), steerRight: has('KeyD') || has('ArrowRight'),
        leanForward: has('ArrowUp'), leanBack: has('ArrowDown'),
      };
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.altKey || e.ctrlKey || e.metaKey || bikeLoadingRef.current) return;
      if (e.target instanceof HTMLElement && e.target.closest('select,input,textarea')) return;
      if (e.target instanceof HTMLElement && e.target.closest('button') && ['Enter','Space'].includes(e.code)) return;
      if (e.code.startsWith('Arrow') || e.code === 'Space') e.preventDefault();
      if (e.repeat) return;
      audioEngine.init();
      if (e.code === 'KeyR') return handleRestart();
      if (physicsRef.current.isCrashed) return;
      if (e.code === 'KeyC') return toggleCamera();
      if (e.code.startsWith('Shift')) {
        const running = !engineRunningRef.current;
        engineRunningRef.current = running;
        setEngineRunning(running);
        setEnginePrompt(false);
        audioEngine.setEngineRunning(running);
        physicsRef.current.setEngineRunning(running);
        if (!running) environmentRef.current?.clearExhaust();
        return;
      }
      if (e.code === 'KeyE' || e.code === 'KeyQ') {
        physicsRef.current.yz?.shift(e.code === 'KeyE' ? 1 : -1);
        return;
      }
      if (!engineRunningRef.current && e.code === 'KeyW') {
        setEnginePrompt(true);
        if (enginePromptTimerRef.current !== null) window.clearTimeout(enginePromptTimerRef.current);
        enginePromptTimerRef.current = window.setTimeout(() => setEnginePrompt(false), 1800);
      }
      keys.add(e.code);
      sync();
    };
    const handleKeyUp = (e: KeyboardEvent) => { keys.delete(e.code); sync(); };
    const releaseInputs = () => {
      keys.clear();
      inputsRef.current = idle();
    };
    window.addEventListener('blur', releaseInputs);
    window.addEventListener('keydown', handleKeyDown);
    window.addEventListener('keyup', handleKeyUp);

    return () => {
      if (enginePromptTimerRef.current !== null) window.clearTimeout(enginePromptTimerRef.current);
      window.removeEventListener('blur', releaseInputs);
      window.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('keyup', handleKeyUp);
    };
  }, [handleRestart,toggleCamera]);

  // Pointer / Mouse Camera Look Handlers
  const onPointerDown = useCallback((e: React.PointerEvent) => {
    isDraggingRef.current = true;
    lastPointerPosRef.current = { x: e.clientX, y: e.clientY };
    (e.target as HTMLElement)?.setPointerCapture?.(e.pointerId);
  }, []);

  const onPointerMove = useCallback((e: React.PointerEvent) => {
    if (!isDraggingRef.current) return;
    const dx = e.clientX - lastPointerPosRef.current.x;
    const dy = e.clientY - lastPointerPosRef.current.y;
    lastPointerPosRef.current = { x: e.clientX, y: e.clientY };

    // Drag horizontally rotates camera 360 around rider
    orbitYawRef.current -= dx * 0.006;
    // Drag vertically elevates/lowers camera pitch around rider
    orbitPitchRef.current = THREE.MathUtils.clamp(
      orbitPitchRef.current + dy * 0.005,
      -0.15,
      1.35
    );
  }, []);

  const onPointerUp = useCallback((e: React.PointerEvent) => {
    isDraggingRef.current = false;
    try {
      (e.target as HTMLElement)?.releasePointerCapture?.(e.pointerId);
    } catch {
      // ignore
    }
  }, []);

  // Mouse wheel zoom camera distance
  const onWheel = useCallback((e: React.WheelEvent) => {
    cameraDistanceRef.current = THREE.MathUtils.clamp(
      cameraDistanceRef.current + e.deltaY * 0.005,
      2.5,
      14.0
    );
  }, []);

  // --- Main Three.js Scene Setup & Loop (Runs ONLY ONCE on mount) ---
  useEffect(() => {
    if (!containerRef.current) return;

    const container = containerRef.current;
    const width = container.clientWidth || window.innerWidth;
    const height = container.clientHeight || window.innerHeight;
    const aspect = height > 0 ? width / height : window.innerWidth / window.innerHeight;

    // Scene
    const scene = new THREE.Scene();
    sceneRef.current = scene;

    // Camera (Default rear chase view looking forward in +Z)
    const camera = new THREE.PerspectiveCamera(60, aspect, 0.1, 2400);
    camera.position.set(0, 2.2, -4.8);
    camera.lookAt(0, 1.0, 4.0);

    // Renderer
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setSize(width, height);
    rendererRef.current = renderer;
    const preset = QUALITY_PRESETS[qualityRef.current];
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, preset.pixelRatio));
    renderer.shadowMap.enabled = preset.shadows;
    renderer.shadowMap.type = THREE.PCFShadowMap;
    renderer.shadowMap.autoUpdate = false;
    let nextShadow = 0;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 0.95;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.domElement.style.width = '100%';
    renderer.domElement.style.height = '100%';
    renderer.domElement.style.display = 'block';

    container.appendChild(renderer.domElement);

    // Environment
    const environment = new EnvironmentManager(scene);
    environmentRef.current = environment;
    environment.setQuality(qualityRef.current);

    // Initial Bike Setup
    let disposed = false;
    const initialBikeId = selectedBikeIdRef.current;
    const initialConfig = getBikeConfig(initialBikeId);
    physicsRef.current.applyBikeTuning(initialConfig.physics);
    physicsRef.current.setupRide(usesManualGearbox(initialBikeId), active.current.map, active.current.mode==='slalom');
    environment.setRoute(active.current.map, active.current.mode);
    physicsRef.current.setEngineRunning(false);
    audioEngine.setSoundProfile(initialConfig.soundType);
    audioEngine.setEngineRunning(false);

    // Load initial bike model
    loadBikeModel(initialBikeId, progress => { if (!disposed) setLoadProgress(progress); })
      .then((parts) => {
        if (disposed) {
          parts.rig?.dispose();
          parts.wheelRotationEffect?.dispose();
          parts.rider.dispose();
          return;
        }
        if (sceneRef.current) {
          if (bikePartsRef.current) {
            bikePartsRef.current.rig?.dispose();
            bikePartsRef.current.wheelRotationEffect?.dispose();
            bikePartsRef.current.rider.dispose();
            sceneRef.current.remove(bikePartsRef.current.bikeGroup);
          }
          sceneRef.current.add(parts.bikeGroup);
        }
        bikePartsRef.current = parts;
      })
      .catch((err) => {
        if (disposed) return;
        console.warn('Initial bike load fallback:', err);
        const fallback = createSupermotoBike();
        bikePartsRef.current = fallback;
        scene.add(fallback.bikeGroup);
        setBikeError('Failed to load bike model. Using fallback bike.');
      })
      .finally(() => {
        if (disposed) return;
        bikeLoadingRef.current = false;
        setIsBikeLoading(false);
      });

    // Resize Handler
    const handleResize = () => {
      if (!container) return;
      const newW = container.clientWidth || window.innerWidth;
      const newH = container.clientHeight || window.innerHeight;
      if (newH > 0) {
        camera.aspect = newW / newH;
        camera.updateProjectionMatrix();
        renderer.setSize(newW, newH);
      }
    };

    window.addEventListener('resize', handleResize);

    // Loop variables
    let animationFrameId: number;
    let lastTime = performance.now();
    let hudUpdateTimer = 0;
    let fpsTime = 0;
    let fpsFrames = 0;
    let wasCrashed = false;
    let accumulator = 0;
    let sparks = 0;
    const riderEye = new THREE.Vector3();
    const aim = new THREE.Vector3();
    const crashPose = new BikeCrashPose();
    let lastBikePitch = 0;
    let landingImpulse = 0;

    // Animation Game Loop
    const animate = (time: number) => {
      const frameSeconds = (time - lastTime) / 1000;
      const delta = document.hidden ? 0 : Math.max(0,Math.min(0.1, frameSeconds));
      if (frameSeconds < 1 && !document.hidden) {
        fpsTime += frameSeconds;
        fpsFrames++;
        if (fpsTime >= 0.5) {
          setFps(Math.round(fpsFrames / fpsTime));
          fpsTime = 0;
          fpsFrames = 0;
        }
      } else {
        fpsTime = 0;
        fpsFrames = 0;
        setFps(0);
      }
      lastTime = time;

      const physics = physicsRef.current;
      const inputs = inputsRef.current;

      accumulator += Math.max(0,delta);
      while (accumulator >= TICK - 1e-10) {
        const frame = physics.update(TICK, inputs);
        const completed = wheelieHistoryTrackerRef.current.update(frame, engineRunningRef.current);
        active.current.step(physics,frame,completed);
        if (completed !== null) {
          setWheelieHistory(current => [{timestamp: Date.now(),distance:completed},...current].slice(0,12));
          setBestWheelie(current => Math.max(current,completed));
        }
        accumulator -= TICK;
      }
      const state = physics.getState();
      const yz = physics.yz;
      const heightAt = physics.heightAt;
      const yaw = yz?.heading ?? 0;
      const forwardX = Math.sin(yaw), forwardZ = Math.cos(yaw);
      // Throttle HUD state updates to ~20 FPS (every 0.05s)
      hudUpdateTimer += delta;
      if (hudUpdateTimer >= 0.05) {
        hudUpdateTimer = 0;
        setPhysicsState(state);
        setObjective(active.current.mode==='online' ? peers.current?.describe() ?? '' : active.current.describe(physics));
      }

      // --- Update Audio ---
      if (engineRunningRef.current) {
        audioEngine.updateEngine(state.rpmRatio, inputs.throttle && !state.isCrashed);
      }

      const currentBikeParts = bikePartsRef.current;
      currentBikeParts?.wheelRotationEffect?.update(delta, state.speed, state.pitch <= 0, state.isCrashed);
      if (yz && currentBikeParts?.rig?.tft) {
        currentBikeParts.rig.tft.update({
          engineRunning: engineRunningRef.current && !state.isCrashed,
          speedKmh: state.speedKmh,
          gear: yz.gear,
          rpm: yz.rpm,
        }, time * 0.001);
      }

      const rearZ = state.positionZ - (yz ? 0 : .85);
      const rearHeight = heightAt(state.positionX, rearZ);
      const frontHeight = heightAt(state.positionX+(yz ? forwardX*active.current.wheelbase : 0), state.positionZ+(yz ? forwardZ*active.current.wheelbase : .85));
      const terrainPitch = Math.atan2(frontHeight - rearHeight, yz ? active.current.wheelbase : 1.7);
      const groundHeight = rearHeight + 0.85 * Math.sin(terrainPitch);
      // Measure the visible wheel-axle line after terrain tilt is applied.
      // This keeps the HUD aligned with the actual bike orientation on slopes.
      // Keep the grounded state at 0°, while including the terrain tilt once
      // the front wheel is genuinely lifted and the visible axle line rotates.
      const measuredPitchDeg = THREE.MathUtils.radToDeg(
        state.pitch + (!yz && state.pitch > 0.05 ? terrainPitch : 0)
      );
      if (hudUpdateTimer === 0) setMeasuredPitchDeg(measuredPitchDeg);
      if (state.isCrashed && !wasCrashed) {
        audioEngine.playCrashSound();
      }
      wasCrashed = state.isCrashed;

      // --- Update 3D Bike Mesh Position & Rotations ---
      if (currentBikeParts) {
        // Keep rear contact patch on ground during wheelie
        const rearWheelOffset = 0.85 * Math.sin(state.pitch + terrainPitch);

        if (!state.isCrashed) {
          crashPose.reset();
          if (yz && currentBikeParts.rig) {
            currentBikeParts.rig.update(delta,physics,yz,currentBikeParts.bikeGroup,
              currentBikeParts.bodyGroup,currentBikeParts.rider);
          } else {
            currentBikeParts.bikeGroup.position.set(state.positionX, rearHeight + rearWheelOffset, state.positionZ);
            currentBikeParts.bodyGroup.rotation.x = -state.pitch - terrainPitch;
            currentBikeParts.bodyGroup.rotation.z = state.roll;
            const wheelRotationSpeed = state.speed * delta * 2.4;
            currentBikeParts.frontWheel.rotation.x += wheelRotationSpeed;
            currentBikeParts.rearWheel.rotation.x += wheelRotationSpeed;
            currentBikeParts.rider.poseArcade(state.pitch, state.roll,
              Number(!!inputs.leanBack) - Number(!!inputs.leanForward),
              Number(!!inputs.stand), state.speed, delta);
          }
        } else {
          crashPose.update(currentBikeParts, physics);
        }
      }

      environment.setHeading(yaw);
      audioEngine.setScrapeVolume(state.isScrapingFender ? .35 : 0);
      if (state.isScrapingFender && currentBikeParts) {
        const p = currentBikeParts.sparksEmitter.getWorldPosition(new THREE.Vector3());
        p.y = heightAt(p.x,p.z) + .015;
        sparks += 350 * delta;
        environment.emitSparks(p, Math.floor(sparks));
        sparks %= 1;
      }
      // Emit after applying this frame's transforms, so effects stay attached to the bike.
      if (currentBikeParts && !state.isCrashed) {
        const config = getBikeConfig(selectedBikeIdRef.current);
        const exhaustPos = new THREE.Vector3();
        currentBikeParts.exhaustEmitter.getWorldPosition(exhaustPos);
        if (engineRunningRef.current) {
          environment.emitExhaust(exhaustPos, state.rpmRatio, inputs.throttle, config.engineCategory === '2-Stroke', delta);
        }
        if ((physics.map==='field' && (!yz || state.speed > .1)) || (yz && yz.rearSlip > .35)) {
          environment.emitRidingDust(new THREE.Vector3(state.positionX, rearHeight+.045, rearZ),
            state.speed, inputs.throttle, delta);
        }
      }
      // --- Update Dynamic Camera with Mouse Orbit & Centered Target ---
      const targetX = state.positionX + (yz ? forwardX*.46 : 0);
      const targetY = groundHeight + 1.1 + state.pitch * 0.4;
      const targetZ = state.positionZ + (yz ? forwardZ*.46 : 0);

      const helmetView = !!(yz && povRef.current && currentBikeParts && !state.isCrashed);
      const ktmFPov = helmetView && selectedBikeIdRef.current === KTM_F_ID;
      if (currentBikeParts) {
        currentBikeParts.rider.helmetAnchor.visible = !helmetView;
        currentBikeParts.rider.setFirstPerson(ktmFPov);
      }
      if (state.pitch === 0 && lastBikePitch > 0 && yz) {
        landingImpulse = Math.min(1.0, Math.max(landingImpulse, (yz.contactSpeed || 0) * 0.45));
      }
      lastBikePitch = state.pitch;
      landingImpulse *= Math.exp(-9.5 * delta);
      if (landingImpulse < 1e-4) landingImpulse = 0;

      if (ktmFPov && currentBikeParts && yz) {
        const rpmRatio = engineRunningRef.current ? Math.min(1, Math.max(0, state.rpmRatio)) : 0;
        const tSec = time * 0.001;
        const vibAmp = rpmRatio * rpmRatio;
        const vibFreq = 20 + 36 * rpmRatio;
        const vibPitch = Math.sin(tSec * vibFreq * Math.PI * 2) * 0.0011 * vibAmp;
        const vibY = Math.cos(tSec * vibFreq * Math.PI * 2) * 0.0006 * vibAmp;
        const landingBob = landingImpulse * 0.028;

        camera.near = KTM_F_POV.near;
        const targetFov = computeKtmFPovFov(camera.aspect, state.speed);
        camera.fov = cameraSnap.current ? targetFov : THREE.MathUtils.damp(camera.fov, targetFov, 10, delta);
        camera.updateProjectionMatrix();

        // Anchor camera in bike bodyGroup space with gentle lean/standing blend and landing dip.
        riderEye.set(
          KTM_F_POV.eyeOffset[0],
          KTM_F_POV.eyeOffset[1] + yz.standing * 0.035 + vibY - landingImpulse * 0.012,
          KTM_F_POV.eyeOffset[2] - yz.lean * 0.014,
        );
        currentBikeParts.bodyGroup.localToWorld(riderEye);
        camera.position.copy(riderEye);
        const camPitch = computeKtmFPovPitch(state.pitch, terrainPitch, vibPitch, landingBob);
        camera.rotation.set(camPitch, yaw + Math.PI, -state.roll * KTM_F_POV.rollCompensation, 'YXZ');
        cameraSnap.current = false;
      } else {
        camera.near = helmetView ? .027 : .1;
        camera.fov = THREE.MathUtils.damp(camera.fov, (helmetView ? 91 : 55) + state.speed*.27, 8, delta);
        camera.updateProjectionMatrix();
        if (helmetView && currentBikeParts) {
          currentBikeParts.rider.helmetAnchor.getWorldPosition(riderEye);
          riderEye.x += forwardX*.027;
          riderEye.z += forwardZ*.027;
          camera.position.copy(riderEye);
          camera.rotation.set(-.405 + state.pitch * .43 + terrainPitch, yaw + Math.PI, -state.roll*.37,'YXZ');
        } else if (!state.isCrashed) {
          const currentYaw = orbitYawRef.current - yaw;
          const currentPitch = orbitPitchRef.current;
          const dist = cameraDistanceRef.current + state.pitch * 0.3;

          // Spherical orbit around character target
          const cosPitch = Math.cos(currentPitch);
          const sinPitch = Math.sin(currentPitch);
          const sinYaw = Math.sin(currentYaw);
          const cosYaw = Math.cos(currentYaw);

          const offsetX = sinYaw * cosPitch * dist;
          const offsetY = sinPitch * dist;
          const offsetZ = -cosYaw * cosPitch * dist;

          const targetCamX = targetX + offsetX;
          const targetCamY = Math.max(heightAt(targetCamX, targetZ + offsetZ) + 0.4, targetY + offsetY);
          const targetCamZ = targetZ + offsetZ;

          const response = cameraSnap.current ? 1 : 1 - Math.exp(-12*delta);
          camera.position.lerp(aim.set(targetCamX,targetCamY,targetCamZ),response);
          camera.lookAt(targetX,targetY,targetZ);
          cameraSnap.current = false;
        } else {
          if (povRef.current && yz) camera.position.set(targetX - forwardX*4,groundHeight+2,targetZ-forwardZ*4);
          camera.lookAt(targetX, groundHeight + 0.5, targetZ);
        }
      }

      // --- Update Terrain Environment ---
      environment.update(state.positionZ, delta, state.positionX,physics.course.nextGate);
      peers.current?.update(delta,physics);

      // A parked bike under a fixed sun can reuse the shadow texture between
      // occasional refreshes for loading meshes. Motion always gets a fresh map.
      if (state.speed > 0 || state.isCrashed || engineRunningRef.current ||
          active.current.mode === 'online' || time >= nextShadow) {
        renderer.shadowMap.needsUpdate = true;
        nextShadow = time + 250;
      }
      renderer.render(scene, camera);
      animationFrameId = requestAnimationFrame(animate);
    };

    animationFrameId = requestAnimationFrame(animate);

    return () => {
      disposed = true;
      cancelAnimationFrame(animationFrameId);
      window.removeEventListener('resize', handleResize);
      if (container && renderer.domElement) {
        container.removeChild(renderer.domElement);
      }
      peers.current?.dispose();
      environment.dispose();
      bikePartsRef.current?.rig?.dispose();
      bikePartsRef.current?.wheelRotationEffect?.dispose();
      bikePartsRef.current?.rider.dispose();
      bikePartsRef.current = null;
      sceneRef.current = null;
      renderer.dispose();
      rendererRef.current = null;
    };
  }, []);



  return (
    <div
      className="game-screen-wrapper"
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      onWheel={onWheel}
      style={{ touchAction: 'none', cursor: 'grab' }}
    >
      <div ref={containerRef} className="three-canvas-container" />
      <HUD
        map={session.map} mode={session.mode} objective={objective} pov={pov} onRoute={setRoute} onCamera={toggleCamera}
        physicsState={physicsState}
        measuredPitchDeg={measuredPitchDeg}
        fps={fps}
        engineRunning={engineRunning}
        enginePrompt={enginePrompt}
        quality={quality}
        onQualityChange={changeQuality}
        selectedBikeId={selectedBikeId}
        onBikeChange={switchBike}
        isBikeLoading={isBikeLoading}
        loadProgress={loadProgress}
        bikeError={bikeError}
        onRestart={handleRestart}
        wheelieHistory={wheelieHistory}
        bestWheelie={bestWheelie}
        selectedHelmetId={selectedHelmetId}
        onHelmetChange={setSelectedHelmetId}
        helmetLoading={helmetLoading}
        helmetError={helmetError}
      />
    </div>
  );
};
