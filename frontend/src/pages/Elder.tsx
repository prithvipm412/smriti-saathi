import {speakReminder} from '../platform/reminderVoices';
import {useEffect,useRef,useState} from 'react';
import {Link,useNavigate} from 'react-router-dom';
import {motion,useReducedMotion} from 'framer-motion';
import {api,submitAnswer} from '../lib/api';
import {queueScope,queueAnswer,pendingAnswers} from '../lib/offline';
import {elder as fallback} from '../mocks/fixtures';
import type {Elder as ElderType,Today} from '../lib/types';
import {platform,type ScheduleItem} from '../platform';
import {readStored,storage} from '../platform/storage';
import {refreshSchedule} from '../platform/runtime';
import {listen} from '../voice/recognizer';
import {speak,unlockAudio,isAudioUnlocked} from '../voice/tts';
import {scriptsHi,toReprompHi} from '../voice/scripts';
import {setLastHeard} from '../lib/lastHeard';
import {connectStream} from '../lib/sse';
import {runConversation,stopConversation,isCurrentGeneration,subscribeConversation,isConversationBusy} from '../voice/conversation';
import {useServerMode} from '../lib/useServerMode';
import DemoPanel from '../components/DemoPanel';
type Prompt='dose'|'checkin_ate'|'checkin_mood'|'checkin_help';
type Decision={intent:string;value:string|null;say?:string;flags:string[]};
type Pending={prompt:Prompt;question:string;reprompt:string;refId:number;key:string;deadline?:number};
const sessionKey=()=>`active-conversation:${queueScope()}`;
export default function Elder(){
  const navigate=useNavigate(),mode=useServerMode(),reduceMotion=useReducedMotion();
  const [person,setPerson]=useState<ElderType>(fallback),[state,setState]=useState<'idle'|'speaking'|'listening'|'paused'>('idle');
  const [busy,setBusy]=useState(isConversationBusy()),[buttons,setButtons]=useState<Pending|null>(null),[pendingAuto,setPendingAuto]=useState(false);
  const [messageWaiting,setMessageWaiting]=useState(false),[online,setOnline]=useState(navigator.onLine),[now,setNow]=useState(new Date()),[error,setError]=useState('');
  const personRef=useRef(person);personRef.current=person;
  const defaults=useRef({dose:1,checkin:1,medicine:'BP ki dawai'}),silences=useRef(0),paused=useRef(false);
  const waiting=useRef<Array<()=>void>>([]),cancelFallback=useRef<(()=>void)|undefined>(undefined),resolveButton=useRef<((value:string)=>void)|undefined>(undefined);
  const alive=useRef(true),restored=useRef(false),answering=useRef(false);
  useEffect(()=>subscribeConversation(setBusy),[]);
  function stop(clear=true){cancelFallback.current?.();waiting.current=[];setPendingAuto(false);setButtons(null);stopConversation();if(clear)void storage.remove(sessionKey());}
  function auto(run:()=>void){if(paused.current)return;if(isAudioUnlocked())run();else{waiting.current.push(run);setPendingAuto(true)}}
  function enqueue(item:ScheduleItem){auto(()=>runConversation(`${item.kind}:${item.ref_id}`,gen=>item.kind==='dose'?runDose(item.ref_id,item.title,gen):runCheckin(item.ref_id,gen)))}
  useEffect(()=>{
    void refreshSchedule();
    alive.current=true;let offNet:(()=>void)|undefined;let disposed=false;
    void platform.net.online().then(v=>{if(!disposed)setOnline(v)});void platform.net.onChange(setOnline).then(f=>{if(disposed)f();else offNet=f});
    void api.get<ElderType>('/elder').then(p=>{if(!disposed){personRef.current=p;setPerson(p);paused.current=p.paused;if(p.paused){stop(false);setState('paused')}}}).catch(()=>{});
    void api.get<Today>('/today').then(t=>{if(!disposed){if(t.elder){personRef.current=t.elder;setPerson(t.elder);paused.current=t.elder.paused}const dose=t.doses.find(d=>d.status!=='confirmed'&&d.status!=='declined');if(dose){defaults.current.dose=dose.id;defaults.current.medicine=dose.medicine_name}if(t.checkins[0])defaults.current.checkin=t.checkins[0].id;}}).catch(()=>{});
    void readStored<Pending|null>(sessionKey(),null).then(async saved=>{if(!saved||disposed||restored.current)return;const queued=await pendingAnswers();if(queued.some(a=>a.idempotency_key===`${saved.key}:answer`)){await storage.remove(sessionKey());return;}if(disposed||restored.current)return;restored.current=true;auto(()=>runConversation(`resume:${saved.prompt}:${saved.refId}`,async gen=>{await runPrompt(saved,gen)}))});
    const close=connectStream('elder',event=>{
      if(event.event==='clock'&&event.data?.virtual_now)setNow(new Date(event.data.virtual_now));
      if((event.event==='schedule_changed'||event.event==='voice_updated'))void refreshSchedule();
      if(event.event==='reminder')enqueue({id:`dose:${event.data.dose_id}`,kind:'dose',ref_id:event.data.dose_id,title:event.data.medicine_name,scheduled_at:new Date().toISOString()});
      if(event.event==='checkin')enqueue({id:`checkin:${event.data.checkin_id}`,kind:'checkin',ref_id:event.data.checkin_id,title:'Check-in',scheduled_at:new Date().toISOString()});
      if(event.event==='game')auto(()=>runConversation('game-nav',async gen=>{if(isCurrentGeneration(gen))navigate('/elder/game')}));
      if(event.event==='message')setMessageWaiting(true);
      if(event.event==='simulate_no_response')silences.current=2;
      if(event.event==='elder_state'){paused.current=!!event.data.paused;if(paused.current){stop(false);setState('paused')}else setState('idle');}
    });
    const offOpen=platform.reminders.onOpen(enqueue);
    const tick=setInterval(()=>setNow(current=>new Date(current.getTime()+1000)),1000);
    return()=>{disposed=true;alive.current=false;offNet?.();offOpen();close();clearInterval(tick);cancelFallback.current?.();stopConversation()};
  },[navigate]);
  const active=(gen:number)=>alive.current&&isCurrentGeneration(gen)&&!paused.current;
  function pending(prompt:Prompt,question:string,reprompt:string,refId:number):Pending{return{prompt,question,reprompt,refId,key:crypto.randomUUID()}}
  async function runDose(id:number,name:string,gen:number){await runPrompt(pending('dose',scriptsHi.dose(personRef.current.address_term,name),toReprompHi('Dawai le li? Haan ya nahi?'),id),gen)}
  async function saveAnswer(p:Pending,value:string,status:'confirmed'|'declined'|'unclear'|'no_response',transcript:string|null,latency:number|null){
    const answer={idempotency_key:`${p.key}:answer`,prompt:p.prompt,ref_id:p.refId,state:status,value,transcript,latency_ms:latency,answered_at:new Date().toISOString()};
    await queueAnswer(answer);await storage.remove(sessionKey());await submitAnswer(answer);
  }
  async function fallbackButtons(p:Pending,gen:number):Promise<Decision|null>{
    if(!active(gen))return null;
    const saved={...p,deadline:p.deadline||Date.now()+30000};await storage.set(sessionKey(),JSON.stringify(saved));
    if(!active(gen))return null;setButtons(saved);setState('listening');
    const value=await new Promise<string|null>(resolve=>{
      let done=false;const finish=(value:string|null)=>{if(done)return;done=true;clearTimeout(timer);resolveButton.current=undefined;cancelFallback.current=undefined;resolve(value)};
      const timer=setTimeout(()=>finish('timeout'),Math.max(0,saved.deadline-Date.now()));
      resolveButton.current=value=>finish(value);cancelFallback.current=()=>finish(null);
    });
    setButtons(null);if(value===null||!active(gen))return null;
    if(value==='timeout'){await saveAnswer(saved,'','no_response',null,30000);if(active(gen))setState('idle');return null}
    const mood=p.prompt==='checkin_mood',confirmed=mood||value==='yes';
    await saveAnswer(saved,value,confirmed?'confirmed':'declined',value,0);
    if(!active(gen))return null;setState('speaking');await speak(confirmed?scriptsHi.yes:scriptsHi.no,personRef.current.language);if(active(gen))setState('idle');
    return {intent:mood?'mood':value,value,flags:[]};
  }
  async function runPrompt(p:Pending,gen:number,attempt=0,allowRepeat=true):Promise<Decision|null>{
    if(!active(gen))return null;
    try{await storage.set(sessionKey(),JSON.stringify(p))}catch{setError('Could not save this conversation. Please check phone storage.');return null}
    if(p.deadline)return fallbackButtons(p,gen);
    setState('speaking');
    if(!attempt&&(p.prompt==='dose'||p.prompt==='checkin_ate'))await speakReminder(p.prompt==='dose'?'dose':'checkin',p.refId,p.question,personRef.current.language,()=>active(gen));
    else await speak(attempt?p.reprompt:p.question,personRef.current.language);
    if(!active(gen))return null;
    setState('listening');if(!platform.speech.supported())return fallbackButtons(p,gen);let alternatives;const listeningAt=Date.now();
    try{if(silences.current>0){silences.current--;throw new Error('no-speech')}alternatives=await listen(personRef.current.language)}catch{
      if(!active(gen))return null;
      setError('Could not hear you. Use Haan/Nahi, or enable Microphone in phone Settings → Apps → Smriti Saathi → Permissions. / आवाज़ नहीं सुनाई दी। हाँ/नहीं दबाएँ या सेटिंग में माइक की अनुमति दें।');
      return attempt===0?runPrompt(p,gen,1,allowRepeat):fallbackButtons(p,gen);
    }
    if(!active(gen))return null;setLastHeard(alternatives);
    const latency=Date.now()-listeningAt;
    await submitAnswer({idempotency_key:`${p.key}:heard:${attempt}`,prompt:p.prompt,ref_id:p.refId,state:'heard',value:'',transcript:alternatives[0]?.text||'',latency_ms:latency,answered_at:new Date().toISOString()});
    let result:Decision;
    try{result=await api.post<Decision>('/interpret',{alternatives,expected:p.prompt==='checkin_mood'?'mood':'yes_no',context:{prompt:p.prompt,ref_id:p.refId}})}catch{if(active(gen))return fallbackButtons(p,gen);return null}
    if(!active(gen))return null;
    if(result.intent==='distress'||result.flags?.includes('distress')){
      await saveAnswer(p,'distress','unclear',alternatives[0]?.text||'',latency);
      if(!active(gen))return null;
      // The interpreter creates the server alert; do not issue a second distress POST.
      stopConversation();setState('speaking');runConversation('distress',async current=>{await speak(scriptsHi.distress);if(isCurrentGeneration(current))setState('idle')});return result;
    }
    if(result.intent==='pause'||result.flags?.includes('pause')){
      await saveAnswer(p,'pause','unclear',alternatives[0]?.text||'',latency);if(!active(gen))return null;
      await speak(scriptsHi.pause);await api.post('/elder/pause',{paused:true,by:'elder'});paused.current=true;stop(false);setState('paused');return result;
    }
    if(result.intent==='repeat'&&allowRepeat){if(result.value==='family')await playMessages(gen);if(result.say&&active(gen))await speak(result.say);return runPrompt(p,gen,attempt,false)}
    if(!['yes','no','mood'].includes(result.intent))return attempt===0?runPrompt(p,gen,1,false):fallbackButtons(p,gen);
    await saveAnswer(p,result.value||result.intent,result.intent==='no'?'declined':'confirmed',alternatives[0]?.text||'',latency);
    if(!active(gen))return null;setState('speaking');await speak(result.say||(p.prompt==='dose'&&result.intent==='yes'?scriptsHi.confirm:result.intent==='no'?scriptsHi.no:scriptsHi.yes));if(active(gen))setState('idle');return result;
  }
  async function runCheckin(refId:number,gen:number){
    const prompts:Array<[Prompt,string,string]>=[['checkin_ate',scriptsHi.checkin.ate(personRef.current.address_term),'Khana kha liya? Haan ya nahi?'],['checkin_mood',scriptsHi.checkin.mood,'Aaj mann achha, theek ya udaas hai?'],['checkin_help',scriptsHi.checkin.help,'Kuch madad chahiye? Haan ya nahi?']];
    for(const [prompt,question,reprompt] of prompts){const result=await runPrompt(pending(prompt,question,toReprompHi(reprompt),refId),gen);if(!result||['distress','pause'].includes(result.intent)||!active(gen))return;}
    await playMessages(gen);
  }
  async function playMessages(gen:number){try{const messages=await api.get<Array<{id:number;from_name:string;audio_url:string}>>('/messages/unplayed');for(const message of messages){if(!active(gen))return;await speak(`${message.from_name} ने आपके लिए एक संदेश भेजा है।`);if(!active(gen))return;await platform.voice.playUrl(message.audio_url);if(!active(gen))return;await api.post(`/messages/${message.id}/played`,{});setMessageWaiting(false)}}catch{/* Next check-in can retry the message. */}}
  function answerButton(value:string){if(answering.current)return;answering.current=true;resolveButton.current?.(value);setButtons(null);queueMicrotask(()=>{answering.current=false})}
  function startConversation(){if(paused.current||busy)return;unlockAudio();setError('');runConversation(`dose:${defaults.current.dose}`,gen=>runDose(defaults.current.dose,defaults.current.medicine,gen))}
  async function callFamily(){stop();setState('idle');void api.post('/distress',{transcript:null,uttered_at:new Date().toISOString(),source:'button'}).catch(()=>setError('Offline: please call your family directly.'));try{const contacts=await api.get<Array<{phone:string;role:string}>>('/contacts');const contact=contacts.find(c=>c.role==='primary')||contacts[0];if(contact)platform.device.call(contact.phone);else setError('Please add a family phone number in Settings.')}catch{setError('Could not load contacts. Please use your phone dialer.')}}
  async function togglePause(){const next=!paused.current;paused.current=next;if(next)stop(false);setState(next?'paused':'idle');try{await api.post('/elder/pause',{paused:next,by:'elder'});if(!next){const saved=await readStored<Pending|null>(sessionKey(),null);if(saved)auto(()=>runConversation('resume',async gen=>{await runPrompt(saved,gen)}))}}catch{setError('Could not update the server. Please retry when connected.')}}
  return <main className="elder-screen"><header><Link to="/" className="back" aria-label="Home / घर">←</Link><span>SMRITI SAATHI</span>{mode==='demo'&&<Link to="/demo" className="elder-demo">Demo</Link>}</header><section className="elder-center"><div className="elder-clock">{now.toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit',timeZone:'Asia/Kolkata'})}</div><div className="elder-date">{now.toLocaleDateString('hi-IN',{weekday:'long',day:'numeric',month:'long',timeZone:'Asia/Kolkata'})}<br/>{now.toLocaleDateString('en-IN',{weekday:'long',day:'numeric',month:'long',timeZone:'Asia/Kolkata'})}</div><div className="avatar">{person.address_term.slice(0,2)}</div><h1>Namaste, {person.address_term}</h1><p className="elder-state" role="status">{state==='listening'?'Sun rahi hoon…':state==='speaking'?'Smriti bol rahi hai…':state==='paused'?'Ruki hui hoon':`Main yahin hoon, ${person.address_term}`}</p><motion.button whileTap={{scale:.96}} animate={state==='listening'&&!reduceMotion?{scale:[1,1.025,1]}:{}} transition={{repeat:Infinity,duration:1.8}} className={`talk-button ${state}`} disabled={busy||state==='paused'} onClick={startConversation}><span className="mic">✳</span><b>Baat karein</b></motion.button>{busy&&<button className="stop-button" onClick={()=>{stop();setState('idle')}}>Ruk jaiye</button>}{pendingAuto&&<button className="talk-button listen-unlock" onClick={()=>{unlockAudio();setPendingAuto(false);const queued=waiting.current;waiting.current=[];queued.forEach(run=>run())}}>सुनने के लिए दबाइए</button>}{!platform.speech.supported()&&<p className="speech-hint">Speech recognition unavailable. Tap Talk to use Haan/Nahi. / आवाज़ पहचान उपलब्ध नहीं है। बात करें दबाएँ, फिर हाँ/नहीं चुनें।</p>}{messageWaiting&&<p className="elder-message-note">Parivaar ne aapke liye ek sandesh bheja hai.</p>}{buttons&&<div className="quick-buttons fallback-buttons">{buttons.prompt==='checkin_mood'?<><button onClick={()=>answerButton('good')}>Achha</button><button onClick={()=>answerButton('okay')}>Theek</button><button onClick={()=>answerButton('low')}>Udaas</button></>:<><button onClick={()=>answerButton('yes')}>Haan</button><button onClick={()=>answerButton('no')}>Nahi</button></>}</div>}<div className="quick-buttons"><Link className={`play-game ${busy||state==='paused'?'disabled':''}`} to="/elder/game" onClick={e=>{if(busy||state==='paused')e.preventDefault()}}>Yaadon ka khel</Link><button disabled={busy||state==='paused'} onClick={()=>{unlockAudio();runConversation(`checkin:${defaults.current.checkin}`,gen=>runCheckin(defaults.current.checkin,gen))}}>Check-in</button><button onClick={()=>void callFamily()}>Parivaar ko call karein</button></div>{error&&<p role="alert">{error}</p>}</section><footer><span>{online?'● Connected':'○ Offline · answers saved on this phone'}</span><button onClick={()=>void togglePause()}>{state==='paused'?'Resume':'Pause'}</button></footer><DemoPanel/></main>;
}
