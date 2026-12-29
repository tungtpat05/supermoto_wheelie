import { GATES, LIMIT } from '../game/YZ125';
import React, { useState } from 'react';
import { audioEngine } from '../audio/AudioEngine';
import { BIKES_DATABASE } from '../game/BikeConfigs';
import { QUALITY_PRESETS, type GraphicsQuality } from '../game/GraphicsQuality';
import type { PhysicsState } from '../game/PhysicsEngine';
import type { WheelieHistoryRecord } from '../game/WheelieHistory';
import { HELMETS_DATABASE } from '../game/Rider/HelmetConfig';
import { CrashCountdown } from './CrashCountdown';

interface HUDProps {
  bestTime: number;
  park: boolean;
  pov: boolean;
  onLocation: (park: boolean) => void;
  onCamera: () => void;
  physicsState: PhysicsState;
  measuredPitchDeg: number;
  fps: number;
  engineRunning: boolean;
  enginePrompt: boolean;
  quality: GraphicsQuality;
  onQualityChange: (quality: GraphicsQuality) => void;
  selectedBikeId: string;
  onBikeChange: (id: string) => void;
  isBikeLoading: boolean;
  loadProgress: number;
  bikeError: string;
  onRestart: () => void;
  wheelieHistory: WheelieHistoryRecord[];
  bestWheelie: number;
  selectedHelmetId: string;
  onHelmetChange: (id: string) => void;
  helmetLoading: boolean;
  helmetError: string;
}

const formatRecordTime = (timestamp: number) => {
  const date = new Date(timestamp);
  return [date.getHours(), date.getMinutes(), date.getSeconds()]
    .map(value => value.toString().padStart(2, '0'))
    .join(':');
};

export const HUD: React.FC<HUDProps> = ({
  bestTime, park, pov, onLocation, onCamera, physicsState, measuredPitchDeg, fps, engineRunning, enginePrompt, quality, onQualityChange, selectedBikeId, onBikeChange,
  isBikeLoading, loadProgress, bikeError, onRestart,
  wheelieHistory, bestWheelie,
  selectedHelmetId, onHelmetChange, helmetLoading, helmetError,
}) => {
  const [isMuted, setIsMuted] = useState(() => audioEngine.getMuted());
  const pitch = Math.min(90, Math.max(0, measuredPitchDeg));
  const [showMenu,setShowMenu] = useState(false);
  const [help,setHelp] = useState(false);
  const yz = physicsState.yz;
  const gate = yz && park ? GATES[yz.nextGate] : undefined;
  const distance = gate ? Math.max(0,Math.round(gate.z - physicsState.positionZ)) : 0;
  const bike = BIKES_DATABASE.find(b => b.id === selectedBikeId);
  const status = physicsState.isCrashed ? physicsState.crashReason : physicsState.isScrapingFender ? 'Scraping'
    : physicsState.isSweetSpot ? 'Balance' : pitch > 0 ? 'Wheelie' : 'Grounded';
  const rpm = Math.round(100 * (yz ? yz.rpm / LIMIT : physicsState.rpmRatio));
  const stopFocus = (e: React.MouseEvent) => (e.target as HTMLElement).blur();
  return (
    <div className="ride-hud" onPointerDown={e => e.stopPropagation()} onWheel={e => e.stopPropagation()}>
      <header className="ride-top">
        <div className="brand panel">
          <i className="stripe" />
          <div><b>{bike?.name}</b><small>{park ? 'Industrial park' : 'Grassland'} · {bike?.engineCategory}</small></div>
        </div>
        <nav className="controls panel" onClick={stopFocus}>
          <small>{fps || '–'} FPS</small>
          {yz && <button onClick={onCamera} title="Switch camera (C)">{pov ? 'Helmet' : 'Chase'} <kbd>C</kbd></button>}
          <button aria-label="Sound" onClick={() => { audioEngine.init(); setIsMuted(audioEngine.toggleMute()); }}>
            {isMuted ? 'Muted' : 'Sound'}</button>
          <button aria-expanded={help} onClick={() => { setHelp(!help); setShowMenu(false); }}>Keys</button>
          <button aria-expanded={showMenu} onClick={() => { setShowMenu(!showMenu); setHelp(false); }}>Garage</button>
        </nav>
      </header>
      {showMenu && <section className="panel garage">
        <label>Bike<select aria-label="Bike" disabled={isBikeLoading} value={selectedBikeId}
          onChange={e => { onBikeChange(e.target.value); e.target.blur(); }}>
          {BIKES_DATABASE.map(b => <option key={b.id} value={b.id}>{b.name}</option>)}
        </select></label>
        {yz && <label>Location<select aria-label="Location" value={park ? 'park' : 'field'} disabled={isBikeLoading}
          onChange={e => { onLocation(e.target.value === 'park'); e.target.blur(); }}>
          <option value="park">Industrial park</option><option value="field">Grassland</option>
        </select></label>}
        <label>Helmet<select aria-label="Helmet" value={selectedHelmetId} onChange={e => { onHelmetChange(e.target.value); e.target.blur(); }}>
          {HELMETS_DATABASE.map(h => <option key={h.id} value={h.id}>{h.name}</option>)}
        </select></label>
        <label>Quality<select aria-label="Quality" value={quality} onChange={e => { onQualityChange(e.target.value as GraphicsQuality); e.target.blur(); }}>
          {Object.keys(QUALITY_PRESETS).map(q => <option key={q}>{q}</option>)}
        </select></label>
        <button onClick={e => { onRestart(); setShowMenu(false); stopFocus(e); }}>Restart run <kbd>R</kbd></button>
        {helmetLoading && <small>Fitting helmet…</small>}
        {park && <small>Best 6 / 6 · {bestTime ? bestTime.toFixed(2)+' s' : 'No time'}</small>}
        <small>Recent wheelies</small>
        {wheelieHistory.length === 0 ? 'No completed runs' : wheelieHistory.slice(0,5).map(w =>
          <div key={w.timestamp}>{formatRecordTime(w.timestamp)} · {w.distance.toFixed(1)} m</div>)}
        <div className="links"><a href="https://github.com/tungtpat05/supermoto_wheelie" target="_blank" rel="noopener noreferrer">Source</a>
          <a href="https://www.facebook.com/nguyentungtpat" target="_blank" rel="noopener noreferrer">Author</a></div>
      </section>}
      {help && <section className="panel garage help">
        <b>Ride controls</b>
        <div><kbd>Shift</kbd> Engine &nbsp; <kbd>R</kbd> Restart</div>
        <div><kbd>W</kbd> Throttle &nbsp; <kbd>S</kbd> Rear brake</div>
        <div><kbd>A D</kbd> Steer &nbsp; Drag / scroll to orbit</div>
        {yz && <>
          <div><kbd>Space</kbd> Clutch &nbsp; <kbd>F</kbd> Front brake</div>
          <div><kbd>Q E</kbd> Shift down / up</div>
          <div><kbd>↑ ↓</kbd> Lean forward / back</div>
          <div><kbd>X</kbd> Stand &nbsp; <kbd>C</kbd> Camera</div>
          <small>Practice</small>
          <p>Hold Space + W to build revs. Release Space and lean back with ↓. Ease off W as the meter rises. Tap S to bring the front down.</p>
          <p>Hold the green zone, clear gates on one wheel and land softly to bank points.</p>
        </>}
      </section>}
      {(isBikeLoading || bikeError || helmetError) && <div className="panel toast" role="status">
        {isBikeLoading ? 'Loading bike  ' + Math.round(loadProgress) + '%' : bikeError || helmetError}</div>}
      {yz && park && !showMenu && !help && <section className="route panel">
        <div className="pips">{GATES.map((_,i) => <i key={i} className={i < yz.nextGate ? 'past' : i === yz.nextGate ? 'now' : ''} />)}</div>
        <strong>{gate ? 'Gate 0' + (yz.nextGate + 1) + '  /  ' + distance + ' m' : 'Finish  ·  ' + yz.gates + ' / 6'}</strong>
        <small>{yz.elapsed.toFixed(2)} s{!gate && ' · R retry'}</small>
      </section>}
      {!isBikeLoading && !physicsState.isCrashed && (!engineRunning || enginePrompt || yz?.feedback) &&
        <div className="instruction panel">{!engineRunning ? <><kbd>Shift</kbd> Start engine</> : yz?.feedback}</div>}
      <section className="run panel">
        <small>Wheelie distance</small>
        <strong data-testid="wheelie-distance">{physicsState.wheelieDistance.toFixed(1)} <em>m</em></strong>
        <div className="record">Best {bestWheelie.toFixed(1)} m {yz && <span>{yz.score || yz.lastScore} pts</span>}</div>
        <div className="meter"><i style={{ left: yz ? (yz.balance-5.44)/.9+'%' : '50%', width:yz?'12.1%':'33.3%' }}/>
          <b style={{left: pitch/.9+'%'}}/></div>
        <div className="record"><span>{status} {Math.round(pitch)}°</span>{yz && <span>Hold {yz.hold.toFixed(1)} s</span>}</div>
      </section>
      <section className="instruments panel">
        <div className="speed"><div className="gear">{yz?.gear ?? 'A'}</div>
          <strong>{physicsState.speedKmh}</strong><small>km/h</small></div>
        <div className="rev"><i style={{width: (engineRunning ? Math.min(rpm,100) : 0)+'%', background:rpm>94?'#ff5936':undefined}}/></div>
        <div className="record"><span>{engineRunning ? yz ? yz.rpm + ' RPM' : 'Running' : 'Engine off'}</span>
          {yz && <span>{yz.clutch > .5 ? 'Clutch in' : Math.round(yz.gas*100)+'% gas'}</span>}</div>
      </section>
      <div className="hints panel">{yz ? 'W Gas   ·   Space Clutch   ·   ↓ Lean back   ·   S Brake   ·   Q / E Shift' : 'W Gas   ·   S Brake   ·   A / D Steer   ·   R Restart'}</div>
      {physicsState.isCrashed && <CrashCountdown onRestart={onRestart}/>}
    </div>
  );
};
