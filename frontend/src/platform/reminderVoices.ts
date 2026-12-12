import {platform,type ScheduleItem} from './index';
import {connection,mediaBlob} from '../lib/connection';
import {queueScope} from '../lib/offline';
import {ReminderVoiceCache,playReminderVoice,type VoiceStore} from './reminderVoiceCache';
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
      const root=`reminder-voices/${hash}`,directory=Directory.Data;
      const path=(version:string)=>{if(!/^[a-f0-9]{16}$/.test(version))throw new Error('Invalid version');return `${root}/${version}`};
      store={
        async get(v){try{const {data}=await Filesystem.readFile({directory,path:`${path(v)}.audio`});const mime=await Filesystem.readFile({directory,path:`${path(v)}.mime`,encoding:Encoding.UTF8});return data instanceof Blob?data:new Blob([Uint8Array.from(atob(data),x=>x.charCodeAt(0))],{type:String(mime.data)})}catch{return null}},
        async put(v,blob){const bytes=new Uint8Array(await blob.arrayBuffer());let binary='';for(const byte of bytes)binary+=String.fromCharCode(byte);await Filesystem.writeFile({directory,path:`${path(v)}.audio`,data:btoa(binary),recursive:true});await Filesystem.writeFile({directory,path:`${path(v)}.mime`,data:blob.type,encoding:Encoding.UTF8,recursive:true})},
        async keys(){try{return (await Filesystem.readdir({directory,path:root})).files.filter(f=>f.name.endsWith('.audio')).map(f=>f.name.slice(0,-6))}catch{return []}},
        async remove(v){await Promise.allSettled(['audio','mime'].map(ext=>Filesystem.deleteFile({directory,path:`${path(v)}.${ext}`})))}
      };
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
  await platform.storage.set(`reminder-voice-schedule:${ctx.scope}`,JSON.stringify(items));
  await ctx.cache.sync(items);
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
