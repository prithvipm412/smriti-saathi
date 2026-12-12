import {platform} from '../platform';
export type {Alternative} from '../platform';
export const supported=()=>platform.speech.supported();
export const abortListening=()=>platform.speech.abort();
export const listen=(lang='hi-IN',timeoutMs=8000)=>platform.speech.listen({lang,timeoutMs});
