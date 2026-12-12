import {CapacitorAudioRecorder as Recorder} from '@capgo/capacitor-audio-recorder';
import {Filesystem,Directory} from '@capacitor/filesystem';
let cancelActive:(()=>void)|undefined;
export async function discardStaleRecordings(){
  try{const {files}=await Filesystem.readdir({directory:Directory.Cache,path:'capacitor-audio-recorder'});for(const file of files){if(/^recording-.*\.(m4a|aac)$/.test(file.name))await Filesystem.deleteFile({directory:Directory.Cache,path:`capacitor-audio-recorder/${file.name}`})}}catch{/* Directory does not exist on first launch. */}
}
export async function cancelRecording(){cancelActive?.();await Recorder.cancelRecording().catch(()=>{})}
export async function recordShortClip(timeoutMs=7000):Promise<Blob>{
  if(cancelActive)throw new Error('Recording already active');
  const permission=await Recorder.checkPermissions();if(permission.recordAudio!=='granted')throw new Error('Microphone permission required');
  let cancelled=false;let end:()=>void=()=>{};
  cancelActive=()=>{cancelled=true;end()};
  let uri:string|undefined;
  try{
    await Recorder.startRecording({format:'m4a',sampleRate:16000,bitRate:64000});
    if(cancelled)throw new Error('stopped');
    await new Promise<void>(resolve=>{const timer=setTimeout(resolve,Math.min(timeoutMs,30000));end=()=>{clearTimeout(timer);resolve()}});
    if(cancelled)throw new Error('stopped');
    const result=await Recorder.stopRecording();uri=result.uri;if(!uri)throw new Error('Recording unavailable');
    const {data}=await Filesystem.readFile({path:uri});
    if(cancelled)throw new Error('stopped');
    if(data instanceof Blob)return data;
    return new Blob([Uint8Array.from(atob(data),x=>x.charCodeAt(0))],{type:'audio/mp4'});
  }finally{
    cancelActive=undefined;
    if(uri)await Filesystem.deleteFile({path:uri}).catch(()=>{});
    else await Recorder.cancelRecording().catch(()=>{});
  }
}
