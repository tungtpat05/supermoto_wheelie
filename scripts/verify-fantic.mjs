import { FANTIC_ID } from '../src/game/ManualBike.ts';
import { verifyRiggedBike } from './verify-rigged-bike.mjs';

await verifyRiggedBike(FANTIC_ID, /rigged\/fantic_xxf_450\.glb/, 'Fantic', 80000, true);
