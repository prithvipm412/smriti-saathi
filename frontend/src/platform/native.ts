import {improveRecognition,stopServerSpeech} from './serverSpeech';
import {discardStaleRecordings} from './nativeRecording';
import {SpeechRecognition} from '@capgo/capacitor-speech-recognition';
import {TextToSpeech} from '@capacitor-community/text-to-speech';
import {NativeAudio} from '@capacitor-community/native-audio';
import {KeepAwake} from '@capacitor-community/keep-awake';
import {Network} from '@capacitor/network';
import {SplashScreen} from '@capacitor/splash-screen';
import {LocalNotifications} from '@capacitor/local-notifications';
import type {Platform,Alternative} from './types';
import {storage} from './storage';
import {nativeReminders} from './nativeReminders';
import {webPlatform} from './web';
void discardStaleRecordings();
let epoch=0, speaking=false;
let cancelListen: (()=>void)|undefined;
let manifest:Record<string,string>={};
let loaded:Promise<void>|undefined;
const assets=new Set<string>();
const stops=new Set<()=>void>();
async function preload(){
  if(!loaded)loaded=(async()=>{
    const response=await fetch('/voice/manifest.json');if(!response.ok)throw new Error('Voice clips unavailable');
    manifest=await response.json();
    await NativeAudio.configure({focus:true,fade:false});
    for(const [hash,path] of Object.entries(manifest)){
      try{await NativeAudio.preload({assetId:hash,assetPath:`public/${path}`,audioChannelNum:1,isUrl:false});assets.add(hash);}catch{/* Dynamic TTS remains available. */}
    }
  })().catch(()=>{loaded=undefined});
  await loaded;
}
async function playClip(hash:string){
  const mine=epoch;await preload();if(mine!==epoch)return;
  if(!assets.has(hash))throw new Error('Clip unavailable');
  speaking=true;
  try{
    await new Promise<void>((resolve,reject)=>{
      let handle:{remove():Promise<void>}|undefined;let timer:ReturnType<typeof setTimeout>|undefined;let done=false;
      const finish=(error?:unknown)=>{if(done)return;done=true;clearTimeout(timer);stops.delete(stop);void handle?.remove();error?reject(error):resolve();};
      const stop=()=>finish();stops.add(stop);
      void (async()=>{
        handle=await NativeAudio.addListener('complete',e=>{if(e.assetId===hash)finish()});
        if(done||mine!==epoch){await handle.remove();finish();return;}
        const {duration}=await NativeAudio.getDuration({assetId:hash});
        timer=setTimeout(()=>{void NativeAudio.stop({assetId:hash});finish(new Error('Audio playback timed out'))},Math.max(10000,duration*1000+3000));
        await NativeAudio.play({assetId:hash});
      })().catch(finish);
    });
  }finally{if(mine===epoch)speaking=false}
}
async function speak(text:string){
  const mine=epoch;await preload();if(mine!==epoch)return;
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-1',new TextEncoder().encode(text.trim())))).map(x=>x.toString(16).padStart(2,'0')).join('').slice(0,16);
  if(mine!==epoch)return;
  if(assets.has(hash)){try{await playClip(hash);return}catch{/* fall back to TTS */}}
  if(mine!==epoch)return;speaking=true;
  try{await TextToSpeech.speak({text,lang:'hi-IN',rate:0.9})}finally{if(mine===epoch)speaking=false}
}
async function stopAll(){await stopServerSpeech();epoch++;speaking=false;for(const finish of stops)finish();await Promise.allSettled([TextToSpeech.stop(),webPlatform.voice.stopAll(),...Array.from(assets,assetId=>NativeAudio.stop({assetId}))]);}
export const nativePlatform:Platform={
  native:true,storage,
  speech:{supported:()=>true,async abort(){cancelListen?.();await stopServerSpeech();await SpeechRecognition.stop().catch(()=>{})},
    async listen({timeoutMs=8000}){
      if(speaking)throw new Error('Voice is speaking');
      if(!(await SpeechRecognition.available()).available)throw new Error('Speech recognition unavailable');
      const matches=await new Promise<Alternative[]>((resolve,reject)=>{
        let finished=false;
        const finish=(matches?:string[],error='no-speech')=>{if(finished)return;finished=true;clearTimeout(timer);cancelListen=undefined;void SpeechRecognition.stop().catch(()=>{});matches?.length?resolve(matches.map(text=>({text,confidence:0}))):reject(new Error(error));};
        const timer=setTimeout(()=>finish(),timeoutMs);cancelListen=()=>finish(undefined,'stopped');
        // Capgo exposes matches but no native confidence scores. Preserve unknown as 0.
        void SpeechRecognition.start({language:'hi-IN',maxResults:5,popup:false,partialResults:false,muteRecognizerBeep:true}).then(r=>finish(r.matches),e=>finish(undefined,String(e)));
      });
      return improveRecognition(matches,speak);
    }},
  voice:{speak,playClip,preload,stopAll,playUrl:webPlatform.voice.playUrl,unlock(){},unlocked:()=>true,isSpeaking:()=>speaking||webPlatform.voice.isSpeaking()},
  reminders:nativeReminders,
  device:{async keepAwake(on){if(on)await KeepAwake.keepAwake();else await KeepAwake.allowSleep()},call:webPlatform.device.call,async ready(){await SplashScreen.hide()},async exactAlarmSettings(){await LocalNotifications.changeExactNotificationSetting()},async permissions(request=false){
    const mic=await (request?SpeechRecognition.requestPermissions():SpeechRecognition.checkPermissions());
    const notifications=await (request?LocalNotifications.requestPermissions():LocalNotifications.checkPermissions());
    const exact=await LocalNotifications.checkExactNotificationSetting();
    return {microphone:mic.speechRecognition==='granted',notifications:notifications.display==='granted',exactAlarms:exact.exact_alarm==='granted'};
  }},
  net:{async online(){return (await Network.getStatus()).connected},async onChange(handler){const h=await Network.addListener('networkStatusChange',s=>handler(s.connected));return()=>{void h.remove()}}},
};
