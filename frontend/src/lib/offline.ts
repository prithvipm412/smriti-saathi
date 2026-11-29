export type QueuedAnswer={idempotency_key:string;prompt:string;ref_id:number;state:'heard'|'confirmed'|'declined'|'unclear'|'no_response';value:string;transcript:string;latency_ms:number;answered_at:string};
const ANSWERS='smriti-saathi:queued-answers';const SCHEDULE='smriti-saathi:today-schedule';
function read<T>(key:string,fallback:T):T{try{const raw=localStorage.getItem(key);return raw?JSON.parse(raw) as T:fallback}catch{return fallback}}
function write(key:string,value:unknown){try{localStorage.setItem(key,JSON.stringify(value))}catch{/* Storage may be disabled or full. */}}
export function cacheSchedule(value:unknown){write(SCHEDULE,value)}export function getCachedSchedule<T>():T|null{return read<T|null>(SCHEDULE,null)}
export function queueAnswer(answer:QueuedAnswer){const existing=read<QueuedAnswer[]>(ANSWERS,[]);if(!existing.some(x=>x.idempotency_key===answer.idempotency_key))write(ANSWERS,[...existing,answer]);}
export function pendingAnswers(){return read<QueuedAnswer[]>(ANSWERS,[])}
export function removeQueued(key:string){write(ANSWERS,read<QueuedAnswer[]>(ANSWERS,[]).filter(x=>x.idempotency_key!==key));}
