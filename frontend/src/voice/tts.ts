import {platform} from '../platform';
export const speak=(text:string,lang='hi-IN')=>platform.voice.speak(text,lang);
export const stopSpeaking=()=>platform.voice.stopAll();
export const unlockAudio=()=>platform.voice.unlock();
export const isAudioUnlocked=()=>platform.voice.unlocked();
