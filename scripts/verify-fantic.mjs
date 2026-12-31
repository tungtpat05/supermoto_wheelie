import { FANTIC_ID } from '../src/game/YZ125.ts';
import { verifyRiggedBike } from './verify-rigged-bike.mjs';

await verifyRiggedBike(FANTIC_ID, /rigged\/fantic_xxf_450\.glb/, 'Fantic');
