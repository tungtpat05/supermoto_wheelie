import { NONAME1_ID } from '../src/game/ManualBike.ts';
import { verifyRiggedBike } from './verify-rigged-bike.mjs';

await verifyRiggedBike(NONAME1_ID, /rigged\/noname_1\.glb/, 'Noname 1', 80000, true);
