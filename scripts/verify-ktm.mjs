import { KTM_ID } from '../src/game/YZ125.ts';
import { verifyRiggedBike } from './verify-rigged-bike.mjs';

await verifyRiggedBike(KTM_ID, /rigged\/ktm_exc_450\.glb/, 'KTM EXC 450', 65000, true);
