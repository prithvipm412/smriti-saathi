import {CapacitorAudioRecorder as Recorder} from '@capgo/capacitor-audio-recorder';
import {Filesystem,Directory} from '@capacitor/filesystem';
import {storage} from './storage';
let cancelActive:(()=>void)|undefined;
// Set just before the recorder plugin may create cache/capacitor-audio-recorder/ and cleared
// once our clip is cleaned up, so it is only still set if the app died mid-recording. Checking
// it first means a fresh install (or `pm clear`, which also wipes Preferences) never calls
// readdir on a directory that doesn't exist; a rejected native call is logged by Capacitor
// ("Sending plugin error") even when JS catches it.
export const RECORDING_PENDING_KEY='native-recording-pending';
const RECORDER_DIR='capacitor-audio-recorder';
export async function discardStaleRecordings(){
  if(await storage.get(RECORDING_PENDING_KEY).catch(()=>null)!=='1')return;
  try{const {files}=await Filesystem.readdir({directory:Directory.Cache,path:RECORDER_DIR});for(const file of files){if(/^recording-.*\.(m4a|aac)$/.test(file.name))await Filesystem.deleteFile({directory:Directory.Cache,path:`${RECORDER_DIR}/${file.name}`})}}
  catch{/* Missing directory (e.g. the OS cleared the cache): nothing to delete. */}
  await storage.remove(RECORDING_PENDING_KEY).catch(()=>{});
}
export async function cancelRecording(){cancelActive?.();await Recorder.cancelRecording().catch(()=>{})}
export async function recordShortClip(timeoutMs=7000):Promise<Blob>{
  if(cancelActive)throw new Error('Recording already active');
  const permission=await Recorder.checkPermissions();if(permission.recordAudio!=='granted')throw new Error('Microphone permission required');
  let cancelled=false;let end:()=>void=()=>{};
  cancelActive=()=>{cancelled=true;end()};
  let uri:string|undefined;
  try{
    await storage.set(RECORDING_PENDING_KEY,'1');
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
    await storage.remove(RECORDING_PENDING_KEY).catch(()=>{});
  }
}
