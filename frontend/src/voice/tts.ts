let voiceCache:SpeechSynthesisVoice[]=[];
let audioUnlocked=false;
export let speaking=false;

function refreshVoices(){if('speechSynthesis'in window)voiceCache=window.speechSynthesis.getVoices()}
if(typeof window!=='undefined'&&'speechSynthesis'in window){refreshVoices();window.speechSynthesis.addEventListener('voiceschanged',refreshVoices)}

function voicesReady():Promise<SpeechSynthesisVoice[]>{return new Promise(resolve=>{const synth=window.speechSynthesis;const existing=synth.getVoices();if(existing.length){voiceCache=existing;resolve(existing);return}const done=()=>{voiceCache=synth.getVoices();resolve(voiceCache);synth.removeEventListener('voiceschanged',done)};synth.addEventListener('voiceschanged',done);setTimeout(()=>done(),1200)})}

function pickVoice(voices:SpeechSynthesisVoice[]):SpeechSynthesisVoice|undefined{return voices.find(v=>v.name==='Google हिन्दी')||voices.find(v=>v.lang.toLowerCase()==='hi-in')||voices.find(v=>v.lang.toLowerCase()==='en-in')}

export function isAudioUnlocked(){return audioUnlocked}

let manifest:Record<string,string>|null=null;
let manifestLoading:Promise<void>|null=null;
function loadManifest():Promise<void>{
  if(manifest)return Promise.resolve();
  if(!manifestLoading)manifestLoading=fetch('/voice/manifest.json').then(r=>r.ok?r.json():{}).then(m=>{manifest=m}).catch(()=>{manifest={}});
  return manifestLoading;
}

async function lineHash(text:string):Promise<string>{
  const bytes=new TextEncoder().encode(text.trim());
  const digest=await crypto.subtle.digest('SHA-1',bytes);
  return Array.from(new Uint8Array(digest)).map(b=>b.toString(16).padStart(2,'0')).join('').slice(0,16);
}

function playClip(url:string):Promise<void>{return new Promise(resolve=>{const audio=new Audio(url);audio.onended=()=>resolve();audio.onerror=()=>resolve();void audio.play().catch(()=>resolve())})}

export function unlockAudio(){if(audioUnlocked||!('speechSynthesis'in window))return;audioUnlocked=true;try{const u=new SpeechSynthesisUtterance('');u.volume=0;window.speechSynthesis.speak(u)}catch{/* ignore */}}

function splitSentences(text:string):string[]{return text.split(/(?<=[.।!?])\s+/).map(s=>s.trim()).filter(Boolean)}
function wait(ms:number):Promise<void>{return new Promise(r=>setTimeout(r,ms))}

function speakOne(text:string,lang:string,voice:SpeechSynthesisVoice|undefined):Promise<void>{return new Promise(resolve=>{const u=new SpeechSynthesisUtterance(text);u.lang=lang;u.rate=.9;u.pitch=1;if(voice)u.voice=voice;u.onend=()=>resolve();u.onerror=()=>resolve();window.speechSynthesis.speak(u)})}

export async function speak(text:string,lang='hi-IN'):Promise<void>{
  await loadManifest();
  if(manifest){
    try{
      const clip=manifest[await lineHash(text)];
      if(clip){speaking=true;try{await playClip(`/${clip}`)}finally{speaking=false}return}
    }catch{/* fall through to browser voice */}
  }
  if(!('speechSynthesis'in window))return;
  const voices=voiceCache.length?voiceCache:await voicesReady();
  const preferred=pickVoice(voices);
  const sentences=splitSentences(text);
  speaking=true;
  try{
    for(let i=0;i<sentences.length;i++){
      await speakOne(sentences[i],lang,preferred);
      if(i<sentences.length-1)await wait(300);
    }
  }finally{speaking=false}
}
