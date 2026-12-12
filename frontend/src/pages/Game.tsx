import AuthenticatedImage from '../components/AuthenticatedImage';
import {useEffect,useState} from 'react';import {Link} from 'react-router-dom';import {api} from '../lib/api';import {listen} from '../voice/recognizer';import {speak,unlockAudio} from '../voice/tts';import {setLastHeard} from '../lib/lastHeard';import {runConversation,stopConversation,isCurrentGeneration,subscribeConversation,isConversationBusy} from '../voice/conversation';
type GameData={session_id:number;type:'words'|'photo'|'sequence';level:number;words?:Array<{display:string;tts:string}>;filler_question?:string;photo?:{family_id:number;url:string};sequence?:string[]};type Result={correct:number;total:number;score:number;praise:string;next_level:number};
export default function Game(){const [game,setGame]=useState<GameData|null>(null);const [result,setResult]=useState<Result|null>(null);const [busy,setBusy]=useState(isConversationBusy());const [message,setMessage]=useState('');
  useEffect(()=>subscribeConversation(b=>setBusy(b)),[]);
  useEffect(()=>()=>stopConversation(),[]);
  useEffect(()=>{runConversation('game-load',gen=>load(gen))},[]);
  async function load(gen:number){
    if(!isCurrentGeneration(gen))return;
    setResult(null);setMessage('');
    try{
      const g=await api.get<GameData>('/games/next');
      if(!isCurrentGeneration(gen))return;
      setGame(g);
      const prompt=g.type==='sequence'?`मेरे बाद बोलिए: ${(g.sequence||[]).join(', ')}`:g.type==='photo'?'ये कौन हैं? इनका नाम बताइए।':`ध्यान से सुनिए: ${(g.words||[]).map(w=>w.tts).join(', ')}। ${(g.filler_question||'')} अब वो शब्द दोहराइए।`;
      await speak(prompt,'hi-IN');
    }catch{if(isCurrentGeneration(gen))setMessage('Game abhi load nahi ho paaya. Baad mein phir koshish karein.')}
  }
  function answer(){if(!game)return;runConversation('game-answer',gen=>answerTask(gen))}
  async function answerTask(gen:number){
    if(!game||!isCurrentGeneration(gen))return;
    unlockAudio();setMessage('Sun rahi hoon…');
    try{
      const alternatives=await listen('hi-IN');
      if(!isCurrentGeneration(gen))return;
      setLastHeard(alternatives);
      const r=await api.post<Result>('/games/result',{session_id:game.session_id,alternatives});
      if(!isCurrentGeneration(gen))return;
      setResult(r);setMessage(`${r.total} mein se ${r.correct} sahi`);
      await speak(`${r.praise} ${r.total} में से ${r.correct} सही।`, 'hi-IN');
    }catch(e){if(isCurrentGeneration(gen))setMessage(e instanceof Error?e.message:'Awaaz nahi aayi. Phir koshish karein.')}
  }
  function nextRound(){runConversation('game-load',gen=>load(gen))}
  function stopButton(){stopConversation();setMessage('')}
  return <main className="game-screen"><header><Link to="/elder">← Wapas</Link><span>SMRITI SAATHI · YAADON KA KHEL</span><span>LEVEL {game?.level||1}</span></header><section className="game-card"><div className="game-sun">✦</div><span className="eyebrow">AAPKE LIYE CHHOTA SA KHEL</span><h1>{game?.type==='sequence'?'Suniye aur dohraiye':game?.type==='photo'?'Pehchaniye':'Yaad rakhiye'}</h1><p>{game?.type==='sequence'?`Mere baad boliye: ${(game.sequence||[]).join(' · ')}`:game?.type==='photo'?'Yeh kaun hain? Inka naam bataiye.':`In shabdon ko yaad rakhiye: ${(game?.words||[]).map(x=>x.display).join(' · ')}`}</p>{game?.filler_question&&<p className="filler">{game.filler_question}</p>}{game?.type==='photo'&&game.photo&&<><AuthenticatedImage alt="Family member" src={game.photo.url}/><span className="game-photo-caption">Demo photo · families upload real photos in Settings</span></>}<button className="game-listen" disabled={busy} onClick={()=>answer()}>{busy?'Sun rahi hoon…':'🎙  Ab aap boliye'}</button>{busy&&<button className="stop-button" onClick={stopButton}>Ruk jaiye</button>}{message&&<div className="game-result">{message}</div>}{result&&<><div className="score-circles"><b>{result.correct}<small>Sahi</small></b><b>{result.next_level}<small>Agla level</small></b></div><button className="next-game" disabled={busy} onClick={nextRound}>Agla khel →</button></>}</section></main>}
