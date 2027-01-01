export type LocalPoint = [number, number, number];

export interface RiderBikeConfig {
  /** Coordinates in bodyGroup (meters): +Z forward, +Y up, +X rider's left. */
  seat: LocalPoint;
  leftHandlebar: LocalPoint;
  rightHandlebar: LocalPoint;
  leftFootPeg: LocalPoint;
  rightFootPeg: LocalPoint;
  torsoOffset?: LocalPoint;
  helmetAnchorOffset?: LocalPoint;
  riderScale?: number;
  upperArmLength?: number;
  forearmLength?: number;
  thighLength?: number;
  shinLength?: number;
  shoulderWidth?: number;
  hipWidth?: number;
  torsoLength?: number;
}

export const RIDER_DEFAULTS = {
  riderScale: 1,
  upperArmLength: 0.27,
  forearmLength: 0.27,
  thighLength: 0.38,
  shinLength: 0.39,
  shoulderWidth: 0.32,
  hipWidth: 0.20,
  torsoLength: 0.44,
  torsoOffset: [0, 1, 0] as LocalPoint, // Upright relative to the seat/bike, including wheelies.
  helmetAnchorOffset: [0, 0.14, 0] as LocalPoint,
};

export const RIDER_DEBUG_ENABLED = false; // development only; also available in the HUD

export const RIDER_CONFIGS: Record<string, RiderBikeConfig> = {
  fantasy_thunder_250: {
    seat: [0, 0.845, -0.18],
    leftHandlebar: [0.28, 1.055, 0.18], rightHandlebar: [-0.28, 1.055, 0.18],
    leftFootPeg: [0.175, 0.365, -0.15], rightFootPeg: [-0.175, 0.365, -0.15],
  },
  fantic_xxf_450: {
    seat: [0, 0.845, -0.18],
    leftHandlebar: [0.264, 1.067, 0.151], rightHandlebar: [-0.264, 1.067, 0.151],
    leftFootPeg: [0.175, 0.385, -0.155], rightFootPeg: [-0.175, 0.385, -0.155],
  },
  honda_crf_250: {
    seat: [0, 0.850, -0.16],
    leftHandlebar: [0.345, 1.075, 0.230], rightHandlebar: [-0.345, 1.075, 0.230],
    leftFootPeg: [0.185, 0.345, -0.144], rightFootPeg: [-0.185, 0.345, -0.144],
  },
  ktm_exc_450: {
    seat: [0, 0.845, -0.18],
    leftHandlebar: [0.304, 1.052, 0.175], rightHandlebar: [-0.304, 1.052, 0.175],
    leftFootPeg: [0.175, 0.370, -0.142], rightFootPeg: [-0.175, 0.370, -0.142],
  },
  ktm_exc_f_450: {
    seat: [0, 0.840, -0.18],
    leftHandlebar: [0.305, 1.036, 0.173], rightHandlebar: [-0.305, 1.036, 0.173],
    leftFootPeg: [0.172, 0.355, -0.140], rightFootPeg: [-0.172, 0.355, -0.140],
  },
  noname_1: {
    seat: [0, 0.850, -0.185],
    leftHandlebar: [0.325, 1.067, 0.193], rightHandlebar: [-0.325, 1.067, 0.193],
    leftFootPeg: [0.175, 0.365, -0.156], rightFootPeg: [-0.175, 0.365, -0.156],
  },
  noname_2: {
    seat: [0, 0.844, -0.190],
    leftHandlebar: [0.335, 1.072, 0.197], rightHandlebar: [-0.335, 1.072, 0.197],
    leftFootPeg: [0.178, 0.352, -0.170], rightFootPeg: [-0.178, 0.352, -0.170],
  },
  pink_thunder_23: {
    seat: [0, 0.831, -0.180],
    leftHandlebar: [0.330, 1.047, 0.159], rightHandlebar: [-0.330, 1.047, 0.159],
    leftFootPeg: [0.175, 0.377, -0.159], rightFootPeg: [-0.175, 0.377, -0.159],
  },
  'sm-neon-graphic': {
    seat: [0, 0.835, -0.18],
    leftHandlebar: [0.300, 1.052, 0.210], rightHandlebar: [-0.300, 1.052, 0.210],
    leftFootPeg: [0.165, 0.365, -0.120], rightFootPeg: [-0.165, 0.365, -0.120],
  },
  yamaha_dt_50: {
    seat: [0, 0.830, -0.16],
    leftHandlebar: [0.320, 1.045, 0.180], rightHandlebar: [-0.320, 1.045, 0.180],
    leftFootPeg: [0.195, 0.388, -0.165], rightFootPeg: [-0.195, 0.388, -0.165],
  },
};

export const PROCEDURAL_RIDER_CONFIG: RiderBikeConfig = {
  seat: [0, 0.98, -0.20],
  leftHandlebar: [0.24, 1.23, 0.63], rightHandlebar: [-0.24, 1.23, 0.63],
  leftFootPeg: [0.17, 0.55, -0.18], rightFootPeg: [-0.17, 0.55, -0.18],
  upperArmLength: 0.35, forearmLength: 0.35,
};

export function getRiderConfig(bikeId: string): RiderBikeConfig {
  return RIDER_CONFIGS[bikeId] || RIDER_CONFIGS.fantasy_thunder_250;
}
