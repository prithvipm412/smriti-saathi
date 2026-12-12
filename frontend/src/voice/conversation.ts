import {platform} from '../platform';
export type ConversationTask=(generation:number)=>Promise<void>;
let generation=0,busy=false,label:string|null=null;
let stopping:Promise<unknown>=Promise.resolve();
const queue:Array<{label:string;run:ConversationTask}>=[];
const listeners=new Set<(busy:boolean,label:string|null)=>void>();
function notify(){listeners.forEach(f=>f(busy,label))}
export const isConversationBusy=()=>busy;
export const isCurrentGeneration=(value:number)=>value===generation;
export function subscribeConversation(cb:(busy:boolean,label:string|null)=>void){listeners.add(cb);return()=>{listeners.delete(cb)}}
async function drain(){
  if(busy)return;const next=queue.shift();if(!next)return;
  const current=++generation;busy=true;label=next.label;notify();
  await stopping;
  if(current!==generation)return;
  await platform.device.keepAwake(true).catch(()=>{});
  try{if(current===generation)await next.run(current)}catch{/* A failed task cannot block the next task. */}
  if(current===generation){await platform.device.keepAwake(false).catch(()=>{});if(current!==generation)return;busy=false;label=null;notify();void drain()}
}
export function runConversation(name:string,run:ConversationTask){
  if(label===name||queue.some(task=>task.label===name))return;
  queue.push({label:name,run});void drain();
}
export function stopConversation(){
  generation++;queue.length=0;
  stopping=Promise.allSettled([platform.voice.stopAll(),platform.speech.abort(),platform.device.keepAwake(false)]);
  busy=false;label=null;notify();
}
