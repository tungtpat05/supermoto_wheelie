import { KTM_F_ID } from '../src/game/ManualBike.ts';
import { verifyRiggedBike } from './verify-rigged-bike.mjs';

await verifyRiggedBike(KTM_F_ID, /rigged\/ktm_exc_f_450\.glb/, 'KTM EXC-F 450', 80000, true);
