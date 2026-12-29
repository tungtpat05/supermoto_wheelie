import type { LocalPoint } from './RiderConfig';

export interface HelmetConfig {
  position: LocalPoint;
  rotation: LocalPoint; // radians, relative to HelmetAnchor; +Z is rider's forward
  scale: number; // multiplier after centering/fitting to targetHeight
  targetHeight: number;
}

const helmetFiles = import.meta.glob('../../assets/glbmodel/helmet/*.glb', {
  eager: true, query: '?url', import: 'default',
}) as Record<string, string>;

// HelmetLoader normalizes each unrotated GLB to 280 mm high. Match the
// apparent size of V1 Solid and the eye line of MX Blue from that baseline.
// Positive pitch lowers the chin. Offsets are in the rider's head space.
function fitHelmet(scale: number, pitchDegrees: number, upMm: number, forwardMm: number): Partial<HelmetConfig> {
  return {
    scale,
    rotation: [pitchDegrees * Math.PI / 180, 0, 0],
    position: [0, upMm / 1000, forwardMm / 1000],
  };
}

export const HELMET_TRANSFORMS: Record<string, Partial<HelmetConfig>> = {
  fox_mx_blue: fitHelmet(1.08, 0, 0, 0),
  fox_v1_solid: fitHelmet(1, 11, 6, -7),
  gao_do: fitHelmet(.92, 13, 11, -17),
  orz: fitHelmet(.965, 14, 7, -3),
  shoei_vfx: fitHelmet(.945, 22, 20, -2),
  star_war: fitHelmet(.94, 13, 10, -7),
};

export const HELMETS_DATABASE = Object.entries(helmetFiles)
.map(([path, url]) => {
  const id = path.split('/').pop()!.replace(/\.glb$/i, '');
  return {
    id, url, name: id.replace(/[_-]/g, ' ').toUpperCase(),
    transform: {
      position: [0, 0, 0], rotation: [0, 0, 0], scale: 1, targetHeight: 0.28,
      ...HELMET_TRANSFORMS[id],
    } as HelmetConfig,
  };
}).sort((a, b) => a.id.localeCompare(b.id));

export const DEFAULT_HELMET_ID = HELMETS_DATABASE.find(helmet => helmet.id === 'adv')?.id
  || HELMETS_DATABASE[0]?.id || '';
