import { MAPS, MODES, type RideMap, type Mode } from '../game/Routes';
import React, { useState } from 'react';
import { audioEngine } from '../audio/AudioEngine';
import { BIKES_DATABASE } from '../game/BikeConfigs';
import { QUALITY_PRESETS, type GraphicsQuality } from '../game/GraphicsQuality';
import type { PhysicsState } from '../game/PhysicsEngine';
import type { WheelieHistoryRecord } from '../game/WheelieHistory';
import { HELMETS_DATABASE } from '../game/Rider/HelmetConfig';
import { KTM_F_ID } from '../game/ManualBike';
import { CrashCountdown } from './CrashCountdown';

interface HUDProps {
  map: RideMap;
  mode: Mode;
  objective: string;
  pov: boolean;
  onRoute: (map:RideMap,mode:Mode)=>void;
  onCamera: ()=>void;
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
  map,mode,objective,pov,onRoute,onCamera,
  physicsState, measuredPitchDeg, fps, engineRunning, enginePrompt, quality, onQualityChange, selectedBikeId, onBikeChange,
  isBikeLoading, loadProgress, bikeError, onRestart,
  wheelieHistory, bestWheelie,
  selectedHelmetId, onHelmetChange, helmetLoading, helmetError,
}) => {
  const [isMuted, setIsMuted] = useState(() => audioEngine.getMuted());
  const [helpExpanded, setHelpExpanded] = useState(false);
  const yz = physicsState.yz;
  const ktmPov = pov && selectedBikeId === KTM_F_ID;
  const pitch = Math.min(90, Math.max(0, measuredPitchDeg));
  const status = physicsState.isCrashed ? physicsState.crashReason
    : physicsState.isScrapingFender ? 'Scraping fender · reduce pitch'
    : physicsState.isSweetSpot ? 'Balanced'
    : pitch > 0 ? 'Wheelieing' : 'Front wheel grounded';

  return (
    <div className="ride-hud" onPointerDown={e => e.stopPropagation()} onWheel={e => e.stopPropagation()}>
      <div className="ride-top">
        <div className="ride-stats">
          <div className="hud-panel ride-distance" title="Wheelie distance per attempt. Resets to 0 when front wheel touches down.">
            <span className="hud-caption">DISTANCE</span>
            <span className="distance-number" data-testid="wheelie-distance">{physicsState.wheelieDistance.toFixed(1)} <small>m</small></span>
          </div>
          {!ktmPov && <div className="hud-panel ride-speed" aria-label="Speed">
            <span className="hud-caption">KM/H</span><strong>{physicsState.speedKmh}</strong>
          </div>}
          {yz && !ktmPov && <div className="hud-panel ride-gear">
            <span className="hud-caption">GEAR {yz.gear}</span>
            <b>{yz.rpm} <small>RPM</small></b>
            <span>{yz.clutch>.5 ? 'Clutch in' : Math.round(yz.gas*100)+'% gas'}</span>
          </div>}
        </div>
        <nav className="ride-menu" onChange={e=>(e.target as HTMLElement).blur()} aria-label="Game settings">
          <div className="hud-panel menu-item fps-item" aria-label="Frame rate">
            <span className="hud-caption">FPS</span><span className="fps-number">{fps || '—'}</span>
          </div>
          <label className="hud-panel menu-item">
            <span className="hud-caption">QUALITY</span>
            <select aria-label="Quality" value={quality} onChange={e => onQualityChange(e.target.value as GraphicsQuality)}>
              {Object.keys(QUALITY_PRESETS).map(level => <option key={level} value={level}>{level}</option>)}
            </select>
          </label>
          <div className="bike-helmet-controls">
            <label className="hud-panel menu-item bike-item">
              <span className="hud-caption">BIKE</span>
              <select aria-label="Bike" value={selectedBikeId} disabled={isBikeLoading} onChange={e => onBikeChange(e.target.value)}>
                {BIKES_DATABASE.map(bike => <option key={bike.id} value={bike.id}>{bike.name}</option>)}
              </select>
            </label>
            <label className="hud-panel menu-item helmet-item" title={helmetError || undefined}>
              <span className="hud-caption">HELMET</span>
              <select aria-label="Helmet" value={selectedHelmetId} onChange={e => onHelmetChange(e.target.value)}>
                {HELMETS_DATABASE.length === 0 && <option value="">No helmet</option>}
                {HELMETS_DATABASE.map(helmet => <option key={helmet.id} value={helmet.id}>{helmet.name}</option>)}
              </select>
              {(helmetLoading || helmetError) && <span className="helmet-status" role="status">
                {helmetError ? 'Helmet load error' : 'Loading…'}
              </span>}
            </label>
          </div>
          <div className="hud-panel menu-item sound-item">
            <span className="hud-caption">SOUND</span>
            <button type="button" aria-label="Sound" aria-pressed={!isMuted} onClick={e => {
              e.currentTarget.blur();
              audioEngine.init();
              setIsMuted(audioEngine.toggleMute());
            }}>{isMuted ? 'Off' : 'On'}</button>
            <span className={`engine-state ${engineRunning ? 'engine-on' : ''}`}>ENGINE {engineRunning ? 'ON' : 'OFF'}</span>
          </div>
        </nav>
        <nav className="route-menu" aria-label="Ride setup">
          <label className="hud-panel menu-item">
            <span className="hud-caption">MAP</span>
            <select aria-label="Map" value={map} disabled={isBikeLoading} onChange={e=>{
              const next = e.target.value as RideMap;
              onRoute(next,mode==='endless' && next==='park' ? 'free' : mode);
              e.target.blur();
            }}>
              {Object.entries(MAPS).map(([id,name])=><option key={id} value={id}>{name}</option>)}
            </select>
          </label>
          <label className="hud-panel menu-item">
            <span className="hud-caption">MODE</span>
            <select aria-label="Mode" value={mode} disabled={isBikeLoading} onChange={e=>{
              onRoute(map,e.target.value as Mode);
              e.target.blur();
            }}>
              {Object.entries(MODES).map(([id,name])=><option key={id} value={id}
                disabled={id==='online' && location.protocol==='file:'}>{name}</option>)}
            </select>
          </label>
          {yz && <button type="button" className="hud-panel camera" onClick={e=>{onCamera(); e.currentTarget.blur();}}>
            {pov?'Helmet':'Chase'} <kbd>C</kbd>
          </button>}
        </nav>
        {(isBikeLoading || bikeError) && <div className="hud-panel bike-notice" role="status">
          {isBikeLoading ? `Loading bike · ${Math.round(loadProgress)}%` : bikeError}
        </div>}
      </div>
      <div className="ride-goal">
        {objective && <div className="hud-panel objective">{objective}</div>}
        {yz?.feedback && <div className="hud-panel feedback">{yz.feedback}</div>}
        {enginePrompt && <div className="hud-panel feedback">Press <kbd>Shift</kbd> to start engine</div>}
      </div>
      <section className="hud-panel ride-history" aria-label="Wheelie history">
        <div className="history-best">
          <span className="hud-caption">BEST WHEELIE</span>
          <strong>Best: {bestWheelie.toFixed(1)} <small>m</small></strong>
        </div>
        <div className="history-list" aria-live="polite">
          {wheelieHistory.length === 0 ? (
            <span className="history-empty">No wheelies yet</span>
          ) : wheelieHistory.map((record, index) => (
            <div className="history-record" key={`${record.timestamp}-${index}`}>
              <time dateTime={new Date(record.timestamp).toISOString()}>{formatRecordTime(record.timestamp)}:</time>
              <span>{record.distance.toFixed(1)} m</span>
            </div>
          ))}
        </div>
      </section>

      <div className="ride-bottom-left">
        <section className="hud-panel ride-pitch" aria-label="Pitch angle">
          <div className="pitch-heading"><span className="hud-caption">PITCH ANGLE</span><strong>{Math.round(pitch)}°</strong></div>
          <div className="pitch-track" role="meter" aria-label="Pitch angle" aria-valuenow={Math.round(pitch)} aria-valuemin={0} aria-valuemax={90}>
            <span className="pitch-safe-zone" style={yz?{left:(yz.balance-5.44)/.9+'%',width:'12.1%'}:undefined} />
            <span className="pitch-needle" style={{ left: `${Math.min(99, Math.max(1, pitch / 90 * 100))}%` }} />
          </div>
          <div className="pitch-foot"><span className={physicsState.isScrapingFender ? 'pitch-warning' : ''}>{status}</span><span>{yz ? yz.hold.toFixed(1)+' s · '+(yz.score || yz.lastScore)+' pts' : '90°'}</span></div>
        </section>
        {ktmPov && !helpExpanded ? (
          <button
            type="button"
            className="hud-panel ride-help-compact"
            aria-label="Show controls guide"
            title="Show controls guide"
            onClick={e => { setHelpExpanded(true); e.currentTarget.blur(); }}
          >
            <span className="help-mark">?</span> Keys
          </button>
        ) : (
        <div className="hud-panel ride-help" aria-label="Controls guide">
          {ktmPov ? (
            <button
              type="button"
              className="help-mark"
              aria-label="Hide controls guide"
              title="Hide controls guide"
              onClick={e => { setHelpExpanded(false); e.currentTarget.blur(); }}
            >?</button>
          ) : (
            <span className="help-mark" title="Controls guide">?</span>
          )}
          <span><kbd>{yz?'W':'W / ↑'}</kbd> — Throttle</span>
          <span><kbd>{yz?'S / F':'S / ↓'}</kbd> — {yz?'Rear / Front':'Brake'}</span>
          <span><kbd>A / D</kbd> — Steer</span>
          <span><kbd>Shift</kbd> — Engine On/Off</span>
          {yz && <>
            <span><kbd>Space</kbd> — Clutch</span>
            <span><kbd>Q / E</kbd> — Gear</span>
            <span><kbd>↑ / ↓</kbd> — Lean</span>
            <span><kbd>X</kbd> — Stand</span>
          </>}
          <span><kbd>Drag</kbd> — Orbit</span>
          <span><kbd>Scroll</kbd> — Zoom</span>
          <button type="button" onClick={e=>{onRestart(); e.currentTarget.blur();}} title="Restart (R)"><kbd>R</kbd> — Restart</button>
        </div>
        )}
      </div>
      <nav className="ride-links" aria-label="Project links">
        <a className="hud-panel ride-link" href="https://github.com/tungtpat05/supermoto_wheelie" target="_blank" rel="noopener noreferrer">Source</a>
        <a className="hud-panel ride-link" href="https://www.facebook.com/nguyentungtpat" target="_blank" rel="noopener noreferrer">Author</a>
      </nav>

      {physicsState.isCrashed && <CrashCountdown onRestart={onRestart} />}
    </div>
  );
};
