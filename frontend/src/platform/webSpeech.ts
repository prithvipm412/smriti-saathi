import type {Alternative} from './types';
import {speaking} from './webVoice';
type Recognition = {lang: string; interimResults: boolean; maxAlternatives: number; onresult: ((e: {results: ArrayLike<ArrayLike<{transcript:string;confidence:number}>>})=>void)|null; onerror: ((e:{error:string})=>void)|null; onend: (()=>void)|null; start():void; abort():void};
type Ctor = new()=>Recognition;
const constructor = ()=>{const w = window as Window & {SpeechRecognition?:Ctor; webkitSpeechRecognition?:Ctor};return w.SpeechRecognition || w.webkitSpeechRecognition;};
let cancel: (()=>void)|undefined;
export const webSpeech = {
  supported: ()=>!!constructor(),
  async abort() { cancel?.(); },
  listen({lang='hi-IN', timeoutMs=8000}: {lang?:string;timeoutMs?:number}): Promise<Alternative[]> {
    cancel?.();
    return new Promise((resolve,reject)=>{
      const C = constructor();
      if (!C) return reject(new Error('Microphone recognition unavailable'));
      if (speaking) return reject(new Error('Voice is speaking'));
      const r = new C(); let settled=false;
      const finish = (items?:Alternative[], error='no-speech')=>{
        if(settled)return; settled=true; clearTimeout(timer); cancel=undefined;
        r.onend=null;r.onresult=null;r.onerror=null;try{r.abort()}catch{/* already stopped */}
        if(items?.length)resolve(items);else reject(new Error(error));
      };
      const timer=setTimeout(()=>finish(),timeoutMs);
      cancel=()=>finish(undefined,'stopped');
      r.lang=lang;r.interimResults=false;r.maxAlternatives=5;
      r.onresult=e=>finish(Array.from(e.results[0]||[]).map(x=>({text:x.transcript,confidence:x.confidence})));
      r.onerror=e=>finish(undefined,e.error);r.onend=()=>finish();
      try{r.start()}catch(e){finish(undefined,String(e))}
    });
  },
};
