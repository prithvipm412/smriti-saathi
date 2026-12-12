import {mediaBlob} from '../lib/connection';
let voiceCache:SpeechSynthesisVoice[]=[];
let audioUnlocked=false;
export let speaking=false;
let epoch=0;
const activeAudios=new Set<HTMLAudioElement>();
const pendingStops=new Set<()=>void>();

export function registerAudio(el:HTMLAudioElement){activeAudios.add(el)}
export function unregisterAudio(el:HTMLAudioElement){activeAudios.delete(el)}

// Hard-stops any speech/clip in flight: cancels the browser TTS queue,
// pauses+resets every tracked <audio> element, and bumps the epoch so
// speak()'s own in-flight sentence loop notices and stops too.
export function stopSpeaking(){
  epoch++;
  speaking=false;
  try{window.speechSynthesis?.cancel()}catch{/* ignore */}
  for(const el of activeAudios){try{el.pause();el.currentTime=0}catch{/* ignore */}}
  activeAudios.clear();
  for(const done of pendingStops)done();
  pendingStops.clear();
}

function refreshVoices(){if('speechSynthesis'in window)voiceCache=window.speechSynthesis.getVoices()}
if(typeof window!=='undefined'&&'speechSynthesis'in window){refreshVoices();window.speechSynthesis.addEventListener('voiceschanged',refreshVoices)}

function voicesReady():Promise<SpeechSynthesisVoice[]>{return new Promise(resolve=>{const synth=window.speechSynthesis;const existing=synth.getVoices();if(existing.length){voiceCache=existing;resolve(existing);return}const done=()=>{voiceCache=synth.getVoices();resolve(voiceCache);synth.removeEventListener('voiceschanged',done)};synth.addEventListener('voiceschanged',done);setTimeout(()=>done(),1200)})}

function pickVoice(voices:SpeechSynthesisVoice[]):SpeechSynthesisVoice|undefined{return voices.find(v=>v.name==='Google हिन्दी')||voices.find(v=>v.lang.toLowerCase()==='hi-in')||voices.find(v=>v.lang.toLowerCase()==='en-in')}

export function isAudioUnlocked(){return audioUnlocked}

let manifest:Record<string,string>|null=null;
let manifestLoading:Promise<void>|null=null;
export function loadManifest():Promise<void>{
  if(manifest)return Promise.resolve();
  if(!manifestLoading)manifestLoading=fetch('/voice/manifest.json').then(r=>r.ok?r.json():{}).then(m=>{manifest=m}).catch(()=>{manifest={}});
  return manifestLoading;
}

async function lineHash(text:string):Promise<string>{
  const bytes=new TextEncoder().encode(text.trim());
  const digest=await crypto.subtle.digest('SHA-1',bytes);
  return Array.from(new Uint8Array(digest)).map(b=>b.toString(16).padStart(2,'0')).join('').slice(0,16);
}

function playClip(url:string,myEpoch:number):Promise<void>{return new Promise((resolve,reject)=>{
  if(myEpoch!==epoch){resolve();return}
  const audio=new Audio(url);registerAudio(audio);let finished=false;
  const done=(error?:Error)=>{if(finished)return;finished=true;clearTimeout(timer);audio.pause();unregisterAudio(audio);pendingStops.delete(stop);audio.onended=null;audio.onerror=null;error?reject(error):resolve()};
  const stop=()=>done();pendingStops.add(stop);
  const timer=setTimeout(()=>done(new Error('Audio playback timed out')),45000);
  audio.onended=()=>done();audio.onerror=()=>done(new Error('Audio unavailable'));
  void audio.play().catch(()=>done(new Error('Audio unavailable')));
})}

export function unlockAudio(){if(audioUnlocked||!('speechSynthesis'in window))return;audioUnlocked=true;try{const u=new SpeechSynthesisUtterance('');u.volume=0;window.speechSynthesis.speak(u)}catch{/* ignore */}}

function splitSentences(text:string):string[]{return text.split(/(?<=[.।!?])\s+/).map(s=>s.trim()).filter(Boolean)}
function wait(ms:number):Promise<void>{return new Promise(r=>setTimeout(r,ms))}

function speakOne(text:string,lang:string,voice:SpeechSynthesisVoice|undefined):Promise<void>{return new Promise(resolve=>{const done=()=>{pendingStops.delete(done);resolve()};pendingStops.add(done);const u=new SpeechSynthesisUtterance(text);u.lang=lang;u.rate=.9;u.pitch=1;if(voice)u.voice=voice;u.onend=done;u.onerror=done;window.speechSynthesis.speak(u)})}

export async function speak(text:string,lang='hi-IN'):Promise<void>{
  const myEpoch=epoch;
  await loadManifest();
  if(myEpoch!==epoch)return;
  if(manifest){
    try{
      const clip=manifest[await lineHash(text)];
      if(myEpoch!==epoch)return;
      if(clip){speaking=true;try{await playClip(`/${clip}`,myEpoch)}finally{speaking=false}return}
    }catch{/* fall through to browser voice */}
  }
  if(!('speechSynthesis'in window))return;
  const voices=voiceCache.length?voiceCache:await voicesReady();
  if(myEpoch!==epoch)return;
  const preferred=pickVoice(voices);
  const sentences=splitSentences(text);
  speaking=true;
  try{
    for(let i=0;i<sentences.length;i++){
      if(myEpoch!==epoch)break;
      await speakOne(sentences[i],lang,preferred);
      if(myEpoch!==epoch)break;
      if(i<sentences.length-1)await wait(300);
    }
  }finally{speaking=false}
}

export async function playUrl(url:string){const current=epoch;const owned=url.startsWith('/api/')||url.startsWith('https:')||url.startsWith('http:');const resolved=owned?URL.createObjectURL(await mediaBlob(url)):url;speaking=true;try{await playClip(resolved,current)}finally{if(owned)URL.revokeObjectURL(resolved);if(current===epoch)speaking=false}}
