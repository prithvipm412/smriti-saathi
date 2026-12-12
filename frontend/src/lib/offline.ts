import {connection} from './connection';
import {storage,readStored} from '../platform/storage';
export type QueuedAnswer={idempotency_key:string;prompt:string;ref_id:number;state:'heard'|'confirmed'|'declined'|'snoozed'|'unclear'|'no_response';value:string|null;transcript:string|null;latency_ms:number|null;answered_at:string};
const ANSWERS='smriti-saathi:queued-answers',SCHEDULE='smriti-saathi:today-schedule';
export function queueScope(){const c=connection();return encodeURIComponent(`${c.serverUrl}|${c.deviceToken||'browser'}`)}
let writes:Promise<void>=Promise.resolve();
function mutate(fn:(items:QueuedAnswer[])=>QueuedAnswer[],scope=queueScope()){const key=`${ANSWERS}:${scope}`;const next=writes.catch(()=>{}).then(async()=>{await storage.set(key,JSON.stringify(fn(await readStored<QueuedAnswer[]>(key,[]))))});writes=next;return next;}
export const cacheSchedule=(value:unknown)=>storage.set(`${SCHEDULE}:${queueScope()}`,JSON.stringify(value));
export const getCachedSchedule=<T>()=>readStored<T|null>(`${SCHEDULE}:${queueScope()}`,null);
export const queueAnswer=(answer:QueuedAnswer)=>mutate(items=>items.some(x=>x.idempotency_key===answer.idempotency_key)?items:[...items,answer]);
export async function pendingAnswers(scope=queueScope()){await writes;return readStored<QueuedAnswer[]>(`${ANSWERS}:${scope}`,[])}
export const removeQueued=(key:string,scope=queueScope())=>mutate(items=>items.filter(x=>x.idempotency_key!==key),scope);
