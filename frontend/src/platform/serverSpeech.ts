import type {Alternative} from './types';
import {api,ApiError} from '../lib/api';
import {connection} from '../lib/connection';
import {recordShortClip,cancelRecording} from './nativeRecording';
let available:boolean|undefined;
let cancelled=0;
export async function stopServerSpeech(){cancelled++;await cancelRecording()}
function decisive(items:Alternative[]){return items.some(a=>/^(haan|han|yes|nahi|nahin|no|हाँ|हां|नहीं|नही)(\b|\s|$)|gir gay|help|bachao|गिर|मदद|बचाओ/i.test(a.text.trim()))}
export async function improveRecognition(items:Alternative[],speak:(text:string)=>Promise<void>):Promise<Alternative[]>{
  if(!connection().deviceToken||decisive(items)||Math.max(...items.map(a=>a.confidence),0)>=.55)return items;
  const generation=cancelled;
  if(available===undefined){try{const integrations=await api.get<{stt?:{configured:boolean}}>('/integrations');available=integrations.stt?.configured===true}catch{return items}}
  if(!available||generation!==cancelled)return items;
  try{
    await speak('एक बार फिर बोलिए। मैं सुन रही हूँ।');
    if(generation!==cancelled)return items;
    const audio=await recordShortClip();if(generation!==cancelled)return items;
    const body=new FormData();body.append('audio',audio,'answer.m4a');
    const result=await api.post<{alternatives:Alternative[]}>('/stt',body);
    if(generation!==cancelled)return items;
    return result.alternatives?.length?result.alternatives:items;
  }catch(error){if(error instanceof ApiError&&error.status===404)available=false;return items}
}
window.addEventListener('smriti:connection',()=>{available=undefined;void stopServerSpeech()});
