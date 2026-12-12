import {useEffect,useRef,useState} from 'react';
import {api,ApiError} from '../lib/api';
import {authHeaders} from '../lib/connection';
import {signInDemoCaregiver} from '../lib/demoCaregiver';
import {connectStream} from '../lib/sse';
import {startFamilyRecording} from '../platform/familyRecording';
import {voiceAudioUrl} from '../platform/reminderVoices';
import {platform} from '../platform';
import {runConversation,stopConversation,isCurrentGeneration} from '../voice/conversation';
type Voice={kind:string;medicine_id:number|null;voice_url:string;voice_version:string};
type Slot={kind:string;medicine_id?:number;label:string;example:string};
export function voiceError(error:unknown){
  if(error instanceof ApiError){
    if(error.status===413)return 'Recording is too big. Please record a shorter line. / रिकॉर्डिंग बड़ी है। छोटी लाइन रिकॉर्ड करें।';
    if(error.status===422)return 'Recording is too long or empty. Try a short line under 15 seconds. / 15 सेकंड से छोटी लाइन फिर रिकॉर्ड करें।';
    if(error.status===415)return 'This audio format is not supported. Record again using Chrome. / यह ऑडियो नहीं चलेगा। Chrome में फिर रिकॉर्ड करें।';
    if(error.status===401)return 'Please sign in to save your voice. / आवाज़ सेव करने के लिए लॉग इन करें।';
  }
  if(error instanceof Error&&['NotAllowedError','SecurityError'].includes(error.name))return 'Allow Microphone in browser or phone Settings → Apps → Smriti Saathi → Permissions, then try again. / सेटिंग में माइक की अनुमति दें, फिर कोशिश करें।';
  if(error instanceof Error&&error.message==='unsupported')return 'Voice recording needs Chrome with WebM audio support. / आवाज़ रिकॉर्ड करने के लिए Chrome खोलें।';
  return 'Could not complete this. Please try again. / पूरा नहीं हुआ। फिर कोशिश करें।';
}
export default function ReminderVoices(){
  const [elder,setElder]=useState<number>(),[slots,setSlots]=useState<Slot[]>([]),[voices,setVoices]=useState<Voice[]>([]);
  const [busy,setBusy]=useState<string|null>(null),[recording,setRecording]=useState(false),[remaining,setRemaining]=useState(14.5),[drafts,setDrafts]=useState<Record<string,Blob>>({}),[error,setError]=useState(''),[status,setStatus]=useState('');
  const alive=useRef(true),recorder=useRef<Awaited<ReturnType<typeof startFamilyRecording>>|undefined>(undefined);
  const key=(s:Slot)=>`${s.kind}:${s.medicine_id??'all'}`;
  const path=(s:Slot)=>`/elders/${elder}/reminder-voices/${s.kind}${s.medicine_id?`?medicine_id=${s.medicine_id}`:''}`;
  async function list(id:number){const r=await api.caregiver.get<{voices:Voice[]}>(`/elders/${id}/reminder-voices`);if(alive.current)setVoices(r.voices||[])}
  async function load(){try{
    setError('');const health=await api.get<{app_mode:string}>('/health');
    if(health.app_mode==='demo')await signInDemoCaregiver();
    const [person,medicines]=await Promise.all([api.get<{id:number}>('/elder'),api.get<Array<{id:number;name:string}>>('/medicines')]);
    if(!alive.current)return;setElder(person.id);
    setSlots([{kind:'medicine',label:'All medicines',example:'Mummy, dawai ka time ho gaya, le lijiye.'},...medicines.map(m=>({kind:'medicine',medicine_id:m.id,label:m.name,example:`Mummy, ${m.name} ka time ho gaya, le lijiye.`})),{kind:'checkin_morning',label:'Morning check-in',example:'Good morning Mummy, khana kha liya? Haan ya nahi batayein.'},{kind:'checkin_evening',label:'Evening check-in',example:'Mummy, shaam ho gayi, khana kha liya? Haan ya nahi batayein.'}]);await list(person.id);
  }catch(e){if(alive.current)setError(voiceError(e))}}
  useEffect(()=>{alive.current=true;void load();return()=>{alive.current=false;recorder.current?.cancel();stopConversation()}},[]);
  useEffect(()=>elder?connectStream('caregiver',e=>{if(e.event==='voice_updated')void list(elder).catch(e=>setError(voiceError(e)))}):undefined,[elder]);
  async function record(slot:Slot){
    stopConversation();setBusy(key(slot));setError('');setStatus('');
    try{
      const r=await startFamilyRecording(setRemaining);recorder.current=r;
      if(!alive.current){r.cancel();return}setRecording(true);
      const blob=await r.result;
      if(alive.current){setDrafts(d=>({...d,[key(slot)]:blob}));setStatus('Ready to play back and save. / सुनकर सेव करें।')}
    }catch(e){if(alive.current)setError(voiceError(e))}finally{recorder.current=undefined;if(alive.current){setRecording(false);setBusy(null)}}
  }
  function preview(slot:Slot,voice?:Voice){
    setError('');setBusy(key(slot));platform.voice.unlock();
    runConversation('family-voice-preview',async gen=>{let url:string|undefined;try{
      let blob=drafts[key(slot)];
      if(!blob&&voice){const response=await fetch(voiceAudioUrl(voice.voice_url),{headers:authHeaders(true),credentials:'include'});if(!response.ok)throw new Error('Audio unavailable');blob=await response.blob()}
      if(!blob||!isCurrentGeneration(gen))return;
      url=URL.createObjectURL(blob);await platform.voice.playUrl(url);
    }catch(e){if(alive.current)setError(voiceError(e))}finally{if(url)URL.revokeObjectURL(url);if(alive.current)setBusy(null)}});
  }
  async function save(slot:Slot,remove=false){setBusy(key(slot));setError('');try{
    if(remove)await api.caregiver.delete(path(slot));else{const form=new FormData();form.append('audio',drafts[key(slot)],'reminder.webm');await api.caregiver.put(path(slot),form)}
    setDrafts(d=>{const copy={...d};delete copy[key(slot)];return copy});await list(elder!);setStatus(remove?'Recording deleted. / रिकॉर्डिंग हट गई।':'Voice saved for Mummy. / मम्मी के लिए आवाज़ सेव हो गई।');
  }catch(e){setError(voiceError(e))}finally{setBusy(null)}}
  return <section aria-label="Family reminder voices"><h3>Mummy ke reminders mein aapki awaaz</h3><p>Record your voice — up to 14.5 seconds. / अपनी आवाज़ में छोटा संदेश रिकॉर्ड करें।</p>
    {error&&<p role="alert">{error} <button onClick={()=>void load()} disabled={!!busy}>Retry / फिर कोशिश करें</button></p>}{status&&<p role="status">{status}</p>}
    {slots.map(slot=>{const id=key(slot),voice=voices.find(v=>v.kind===slot.kind&&(v.medicine_id??undefined)===slot.medicine_id);return <fieldset className="voice-slot" key={id}><legend>{slot.label}</legend><p>Try saying / कहें: “{slot.example}”</p><p>{voice?'Recorded / रिकॉर्ड हो गया':'No recording yet / अभी रिकॉर्ड नहीं किया'}</p>
      {recording&&busy===id?<><p role="timer" aria-label="Recording time remaining">{remaining.toFixed(1)} s left / बाकी</p><button onClick={()=>recorder.current?.stop()}>Stop recording / रोकें</button></>:<button disabled={!!busy} onClick={()=>void record(slot)}>{drafts[id]||voice?'Re-record / फिर रिकॉर्ड करें':'Record your voice / अपनी आवाज़ रिकॉर्ड करें'}</button>}
      <button disabled={!!busy||(!drafts[id]&&!voice)} onClick={()=>preview(slot,voice)}>Play back / सुनें</button>
      <button disabled={!!busy||!drafts[id]} onClick={()=>void save(slot)}>Save voice / सेव करें</button>
      <button disabled={!!busy||!voice} onClick={()=>void save(slot,true)}>Delete voice / हटाएँ</button>
    </fieldset>})}
  </section>;
}
