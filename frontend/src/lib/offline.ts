import {storage,readStored} from '../platform/storage';
export type QueuedAnswer={idempotency_key:string;prompt:string;ref_id:number;state:'heard'|'confirmed'|'declined'|'unclear'|'no_response';value:string;transcript:string|null;latency_ms:number|null;answered_at:string};
const ANSWERS='smriti-saathi:queued-answers',SCHEDULE='smriti-saathi:today-schedule';
let writes:Promise<void>=Promise.resolve();
function mutate(fn:(items:QueuedAnswer[])=>QueuedAnswer[]){const next=writes.catch(()=>{}).then(async()=>{await storage.set(ANSWERS,JSON.stringify(fn(await readStored<QueuedAnswer[]>(ANSWERS,[]))))});writes=next;return next;}
export const cacheSchedule=(value:unknown)=>storage.set(SCHEDULE,JSON.stringify(value));
export const getCachedSchedule=<T>()=>readStored<T|null>(SCHEDULE,null);
export const queueAnswer=(answer:QueuedAnswer)=>mutate(items=>items.some(x=>x.idempotency_key===answer.idempotency_key)?items:[...items,answer]);
export async function pendingAnswers(){await writes;return readStored<QueuedAnswer[]>(ANSWERS,[])}
export const removeQueued=(key:string)=>mutate(items=>items.filter(x=>x.idempotency_key!==key));
