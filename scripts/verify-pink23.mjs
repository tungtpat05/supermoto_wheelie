import { PINK_ID } from '../src/game/ManualBike.ts';
import { verifyRiggedBike } from './verify-rigged-bike.mjs';

await verifyRiggedBike(PINK_ID, /rigged\/pink_thunder_23\.glb/, 'Pink Thunder 23', 80000, true, '2-Stroke');
