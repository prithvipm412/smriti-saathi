import type {Platform} from './types';
import {storage} from './storage';
import {webSpeech} from './webSpeech';
import * as voice from './webVoice';
export const webPlatform: Platform = {
  native:false, storage, speech:webSpeech,
  voice:{speak:voice.speak,playClip:hash=>voice.playUrl(`/voice/${hash}.mp3`),playUrl:voice.playUrl,stopAll:async()=>voice.stopSpeaking(),preload:voice.loadManifest,unlock:voice.unlockAudio,unlocked:voice.isAudioUnlocked,isSpeaking:()=>voice.speaking},
  reminders:{async initialize(){},async syncSchedule(){},onOpen:()=>()=>{}},
  device:{async keepAwake(){},call(phone){window.location.href=`tel:${phone.replace(/[^+\d]/g,'')}`},async ready(){},async exactAlarmSettings(){},async permissions(request=false){
    let microphone=false;try {if(request){const s=await navigator.mediaDevices.getUserMedia({audio:true});s.getTracks().forEach(t=>t.stop());microphone=true;}else{microphone=(await navigator.permissions.query({name:'microphone' as PermissionName})).state==='granted';}}catch{/* show permission guidance */}
    let notifications=false;if('Notification'in window){if(request&&Notification.permission==='default')await Notification.requestPermission();notifications=Notification.permission==='granted';}
    return {microphone,notifications,exactAlarms:true};
  }},
  net:{async online(){return navigator.onLine},async onChange(handler){const change=()=>handler(navigator.onLine);window.addEventListener('online',change);window.addEventListener('offline',change);return()=>{window.removeEventListener('online',change);window.removeEventListener('offline',change)}}},
};
