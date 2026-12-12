import {platform,type ScheduleItem} from './index';
import {connection,mediaBlob} from '../lib/connection';
import {queueScope} from '../lib/offline';
import {ReminderVoiceCache,playReminderVoice,type VoiceStore} from './reminderVoiceCache';
import {createNativeVoiceStore} from './nativeVoiceStore';
const demoScopes=new Set<string>();
export function enableDemoVoiceAccess(){demoScopes.add(queueScope())}
const contexts=new Map<string,Promise<{cache:ReminderVoiceCache;scope:string}>>();
export function voiceAudioUrl(path:string){
  const c=connection(),base=c.serverUrl||window.location.origin;
  const url=new URL(path,base);if(url.origin!==new URL(base).origin)throw new Error('Untrusted audio URL');
  const token=c.deviceToken||(demoScopes.has(queueScope())?'dt_demo_elder':'');
  if(token)url.searchParams.set('token',token);
  return url.href;
}
async function context(){
  const scope=queueScope();
  if(!contexts.has(scope))contexts.set(scope,(async()=>{
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(scope)))).map(x=>x.toString(16).padStart(2,'0')).join('');
    let store:VoiceStore;
    if(platform.native){
      const {Filesystem,Directory,Encoding}=await import('@capacitor/filesystem');
      store=createNativeVoiceStore(Filesystem,platform.storage,{root:`reminder-voices/${hash}`,directory:Directory.Data,utf8:Encoding.UTF8,indexKey:`reminder-voice-schedule:${scope}`});
    }else{
      const cache=await caches.open(`smriti-reminder-voices-${hash}`);
      const key=(v:string)=>new URL(`/__reminder_voice_cache__/${v}`,window.location.origin).href;
      store={async get(v){return (await cache.match(key(v)))?.blob()||null},async put(v,b){await cache.put(key(v),new Response(b))},async keys(){return (await cache.keys()).map(r=>new URL(r.url).pathname.split('/').pop()!)},async remove(v){await cache.delete(key(v))}};
    }
    return {scope,cache:new ReminderVoiceCache(store,async url=>{
      if(scope!==queueScope())throw new Error('Account changed');
      const blob=await mediaBlob(voiceAudioUrl(url));
      const version=new URL(url,window.location.origin).searchParams.get('v');
      const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await blob.arrayBuffer()))).map(x=>x.toString(16).padStart(2,'0')).join('').slice(0,16);
      if(version&&digest!==version)throw new Error('Recording changed during download');
      return blob;
    })};
  })());
  return contexts.get(scope)!;
}
export async function syncReminderVoices(items:ScheduleItem[]){
  const ctx=await context();
  // Index after the downloads, like the native app: an index that lists a recording then implies
  // its folder exists (see nativeVoiceStore). sync() never throws; a failed download just stays
  // on the built-in voice.
  await ctx.cache.sync(items);
  await platform.storage.set(`reminder-voice-schedule:${ctx.scope}`,JSON.stringify(items));
}
export async function speakReminder(kind:'dose'|'checkin',refId:number,text:string,lang:string,active:()=>boolean){
  const scope=queueScope();
  let blob:Blob|null=null;
  try{
    const ctx=await context();
    const items:ScheduleItem[]=JSON.parse(await platform.storage.get(`reminder-voice-schedule:${ctx.scope}`)||'[]');
    const item=items.find(i=>i.kind===kind&&i.ref_id===refId);
    blob=await ctx.cache.get(item?.voice_version);
  }catch{/* No cache: built-in voice. Never wait for a network download here. */}
  await playReminderVoice(blob,async audio=>{const url=URL.createObjectURL(audio);try{await platform.voice.playUrl(url)}finally{URL.revokeObjectURL(url)}},()=>platform.voice.speak(text,lang),()=>active()&&scope===queueScope());
}
