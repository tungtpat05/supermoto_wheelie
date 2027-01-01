import { NONAME2_ID } from '../src/game/ManualBike.ts';
import { verifyRiggedBike } from './verify-rigged-bike.mjs';

await verifyRiggedBike(NONAME2_ID, /rigged\/noname_2\.glb/, 'Noname 2', 80000, true);
