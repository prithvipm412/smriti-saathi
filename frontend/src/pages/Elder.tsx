import {useEffect,useReducer,useRef,useState} from 'react';
import {Link,useNavigate} from 'react-router-dom';
import {motion} from 'framer-motion';
import {api,submitAnswer} from '../lib/api';
import {elder as fallback} from '../mocks/fixtures';
import type {Elder as ElderType,Today} from '../lib/types';
import {voiceReducer,initialVoiceState} from '../voice/machine';
import {listen} from '../voice/recognizer';
import {speak,unlockAudio,isAudioUnlocked} from '../voice/tts';
import {scriptsHi,toReprompHi} from '../voice/scripts';
import {setLastHeard} from '../lib/lastHeard';
import {connectStream} from '../lib/sse';
import DemoPanel from '../components/DemoPanel';

type Prompt='dose'|'checkin_ate'|'checkin_mood'|'checkin_help';
type Expected='yes_no'|'mood';
type Decision={intent:string;value:string|null;say?:string;flags:string[]};
export default function Elder(){
  const [person,setPerson]=useState<ElderType>(fallback);
  const [state,setState]=useState<'idle'|'speaking'|'listening'|'paused'>('idle');
  const [fallbackPrompt,setFallbackPrompt]=useState<Prompt>('dose');
  const [fallbackRef,setFallbackRef]=useState(1);
  const [showFallback,setShowFallback]=useState(false);
  const [messageWaiting,setMessageWaiting]=useState(false);
  const [pendingAuto,setPendingAuto]=useState<(()=>void)|null>(null);
  const [now,setNow]=useState(new Date());
  const [voice,dispatch]=useReducer(voiceReducer,initialVoiceState);
  const timer=useRef<number|undefined>(undefined);
  const defaultDose=useRef(1);
  const defaultCheckin=useRef(1);
  const simulateSilences=useRef(0);
  const navigate=useNavigate();

  useEffect(()=>{
    const unlock=()=>{unlockAudio();window.removeEventListener('pointerdown',unlock)};
    window.addEventListener('pointerdown',unlock,{once:true});
    return()=>window.removeEventListener('pointerdown',unlock);
  },[]);
  function triggerAutoPrompt(run:()=>unknown){if(isAudioUnlocked())void run();else setPendingAuto(()=>run)}
  useEffect(()=>{
    api.get<ElderType>('/elder').then(setPerson).catch(()=>{});
    api.get<Today>('/today').then(t=>{if(t.elder)setPerson(t.elder);if(t.doses[0])defaultDose.current=t.doses[0].id;if(t.checkins[0])defaultCheckin.current=t.checkins[0].id}).catch(()=>{});
    const close=connectStream('elder',event=>{
      if(event.event==='clock'&&event.data?.virtual_now)setNow(new Date(event.data.virtual_now));
      if(event.event==='reminder')void triggerAutoPrompt(()=>runPrompt('dose',scriptsHi.dose(person.address_term,event.data.medicine_name),toReprompHi('Dawai le li? Haan ya nahi?'),event.data.dose_id||defaultDose.current));
      if(event.event==='checkin')void triggerAutoPrompt(()=>runCheckin(event.data.checkin_id||defaultCheckin.current));
      if(event.event==='game')navigate('/elder/game');
      if(event.event==='message')setMessageWaiting(true);
      if(event.event==='simulate_no_response')simulateSilences.current=2;
      if(event.event==='elder_state'){setState(event.data?.paused?'paused':'idle');}
    });
    const tick=window.setInterval(()=>setNow(current=>new Date(current.getTime()+1000)),1000);
    return()=>{close();clearInterval(tick);if(timer.current)clearTimeout(timer.current)};
  },[person.address_term,navigate]);

  const supported='SpeechRecognition'in window||'webkitSpeechRecognition'in window;
  async function runPrompt(prompt:Prompt,question:string,reprompt:string,refId:number,attempt=0,allowRepeat=true):Promise<Decision|null>{
    const expected:Expected=prompt==='checkin_mood'?'mood':'yes_no';
    dispatch({type:'START',prompt});setState('speaking');await speak(question,person.language);dispatch({type:'SPOKEN'});setState('listening');
    try{
      if(simulateSilences.current>0){simulateSilences.current-=1;throw new Error('no-speech')}
      const listeningAt=Date.now();const alternatives=await listen(person.language);const latencyMs=Date.now()-listeningAt;setLastHeard(alternatives);
      dispatch({type:'HEARD'});
      await submitAnswer({idempotency_key:crypto.randomUUID(),prompt,ref_id:refId,state:'heard',value:'',transcript:alternatives[0]?.text||'',latency_ms:latencyMs,answered_at:new Date().toISOString()});
      const result=await api.post<Decision>('/interpret',{alternatives,expected,context:{prompt,ref_id:refId}});
      if(result.intent==='distress'||result.flags?.includes('distress')){await submitAnswer({idempotency_key:crypto.randomUUID(),prompt,ref_id:refId,state:'unclear',value:'distress',transcript:alternatives[0]?.text||'',latency_ms:latencyMs,answered_at:new Date().toISOString()});await speak(scriptsHi.distress,person.language);setState('idle');return result;}
      if(result.intent==='pause'||result.flags?.includes('pause')){await submitAnswer({idempotency_key:crypto.randomUUID(),prompt,ref_id:refId,state:'unclear',value:'pause',transcript:alternatives[0]?.text||'',latency_ms:latencyMs,answered_at:new Date().toISOString()});await speak(scriptsHi.pause,person.language);try{await api.post('/elder/pause',{paused:true,by:'elder'})}catch{}setState('paused');return result;}
      if(result.intent==='repeat'){
        await submitAnswer({idempotency_key:crypto.randomUUID(),prompt,ref_id:refId,state:'unclear',value:'repeat',transcript:alternatives[0]?.text||'',latency_ms:latencyMs,answered_at:new Date().toISOString()});
        if(result.value==='family')await playUnplayedMessages();
        if(result.say)await speak(result.say,person.language);
        if(allowRepeat)return runPrompt(prompt,question,reprompt,refId,attempt,false);
        setState('idle');return result;
      }
      const stateValue=result.intent==='yes'||result.intent==='mood'?'confirmed':result.intent==='no'?'declined':'unclear';
      await submitAnswer({idempotency_key:crypto.randomUUID(),prompt,ref_id:refId,state:stateValue,value:result.value||result.intent,transcript:alternatives[0]?.text||'',latency_ms:latencyMs,answered_at:new Date().toISOString()});
      const response=result.say||(prompt==='dose'&&result.intent==='yes'?scriptsHi.confirm:result.intent==='yes'?scriptsHi.yes:result.intent==='no'?scriptsHi.no:scriptsHi.unclear(reprompt));
      await speak(response,person.language);dispatch({type:'FINISH'});setState('idle');return result;
    }catch{
      if(attempt===0){dispatch({type:'SILENCE'});return runPrompt(prompt,reprompt,reprompt,refId,1,allowRepeat);}
      dispatch({type:'SILENCE'});setFallbackPrompt(prompt);setFallbackRef(refId);setShowFallback(true);setState('listening');
      timer.current=window.setTimeout(()=>{void submitAnswer({idempotency_key:crypto.randomUUID(),prompt,ref_id:refId,state:'no_response',value:'',transcript:'',latency_ms:8000,answered_at:new Date().toISOString()});setShowFallback(false);dispatch({type:'FINISH'});setState('idle')},30000);
      return null;
    }
  }
  async function runCheckin(checkinId:number){
    const ate=await runPrompt('checkin_ate',scriptsHi.checkin.ate(person.address_term),toReprompHi('Khana kha liya? Haan ya nahi?'),checkinId);
    if(!ate||ate.intent==='distress'||ate.intent==='pause')return;
    const mood=await runPrompt('checkin_mood',scriptsHi.checkin.mood,toReprompHi('Aaj mann achha, theek ya udaas hai?'),checkinId);
    if(!mood||mood.intent==='distress'||mood.intent==='pause')return;
    const help=await runPrompt('checkin_help',scriptsHi.checkin.help,toReprompHi('Kuch madad chahiye? Haan ya nahi?'),checkinId);
    if(help?.intent!=='pause'&&help?.intent!=='distress')await playUnplayedMessages();
  }
  async function playUnplayedMessages(){
    try{const messages=await api.get<Array<{id:number;from_name:string;audio_url:string}>>('/messages/unplayed');for(const message of messages){await speak(`${message.from_name} ने आपके लिए एक संदेश भेजा है।`,person.language);const audio=new Audio(message.audio_url);await new Promise<void>(resolve=>{audio.onended=()=>resolve();audio.onerror=()=>resolve();void audio.play().catch(()=>resolve())});await api.post(`/messages/${message.id}/played`,{});setMessageWaiting(false);}}catch{}
  }
  async function answerButton(value:'yes'|'no'|'good'|'okay'|'low'){
    if(timer.current)clearTimeout(timer.current);
    const mood=fallbackPrompt==='checkin_mood';const accepted=mood||value==='yes';const answerValue=mood?value:value;
    await submitAnswer({idempotency_key:crypto.randomUUID(),prompt:fallbackPrompt,ref_id:fallbackRef,state:accepted?'confirmed':'declined',value:answerValue,transcript:answerValue,latency_ms:0,answered_at:new Date().toISOString()});
    await speak(mood?({good:'अच्छा, मैंने नोट कर लिया।',okay:'ठीक है, मैंने नोट कर लिया।',low:'मैंने नोट कर लिया।'}[value as 'good'|'okay'|'low']):(value==='yes'?scriptsHi.yes:scriptsHi.no),person.language);setShowFallback(false);dispatch({type:'FINISH'});setState('idle');
  }
  async function startConversation(){unlockAudio();await runPrompt('dose',scriptsHi.dose(person.address_term,'BP ki dawai'),toReprompHi('Dawai le li? Haan ya nahi?'),defaultDose.current)}
  async function distressButton(){unlockAudio();try{await api.post('/distress',{transcript:null,uttered_at:new Date().toISOString(),source:'button'})}catch{}setState('speaking');await speak(scriptsHi.distress,person.language);setState('idle')}
  async function togglePause(){const paused=state!=='paused';setState(paused?'paused':'idle');try{await api.post('/elder/pause',{paused,by:'elder'})}catch{}}

  return <main className="elder-screen"><header><Link to="/" className="back">←</Link><span>SMRITI SAATHI</span><Link to="/demo" className="elder-demo">Demo</Link></header><section className="elder-center"><div className="elder-clock">{now.toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit'})}</div><div className="elder-date">{now.toLocaleDateString('hi-IN',{weekday:'long',day:'numeric',month:'long'})}<br/>{now.toLocaleDateString('en-IN',{weekday:'long',day:'numeric',month:'long'})}</div><div className="avatar">शां</div><h1>Namaste, {person.address_term}</h1><p className="elder-state">{state==='listening'?'Sun rahi hoon…':state==='speaking'?'Bol rahi hoon…':state==='paused'?'Ruki hui hoon':'Main yahin hoon, Mummy'}</p><motion.button whileTap={{scale:.96}} animate={state==='listening'?{boxShadow:['0 0 0 0 #f2b54455','0 0 0 22px #f2b54400']}:{}} transition={{repeat:Infinity,duration:1.8}} className={`talk-button ${state}`} onClick={()=>void startConversation()}><span className="mic">✳</span><b>Baat karein</b></motion.button>{pendingAuto&&<motion.button whileTap={{scale:.96}} animate={{boxShadow:['0 0 0 0 #f2b54455','0 0 0 22px #f2b54400']}} transition={{repeat:Infinity,duration:1.2}} className="talk-button listen-unlock" onClick={()=>{unlockAudio();const run=pendingAuto;setPendingAuto(null);run()}}><b>सुनने के लिए दबाइए</b></motion.button>}{!supported&&<p className="speech-hint">Kripya Chrome browser use karein. Neeche ke buttons kaam karenge.</p>}{messageWaiting&&<p className="elder-message-note">Rohan ne aapke liye ek sandesh bheja hai.</p>}{showFallback&&<div className="quick-buttons fallback-buttons">{fallbackPrompt==='checkin_mood'?<><button onClick={()=>void answerButton('good')}>Achha</button><button onClick={()=>void answerButton('okay')}>Theek</button><button onClick={()=>void answerButton('low')}>Udaas</button></>:<><button onClick={()=>void answerButton('yes')}>Haan</button><button onClick={()=>void answerButton('no')}>Nahi</button></>}</div>}<div className="quick-buttons"><Link className="play-game" to="/elder/game">Yaadon ka khel</Link><button onClick={()=>void runCheckin(defaultCheckin.current)}>Check-in</button><button onClick={()=>void distressButton()}>Rohan ko call karein</button></div></section><footer><span>● Connected</span><button onClick={()=>void togglePause()}>{state==='paused'?'Resume':'Pause'}</button></footer><DemoPanel/></main>
}
