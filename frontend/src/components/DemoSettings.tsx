import {useEffect,useState} from 'react';
import {api} from '../lib/api';
import {useServerMode} from '../lib/useServerMode';
export default function DemoSettings(){
  const mode=useServerMode();const [speed,setSpeed]=useState(1);const [busy,setBusy]=useState(false);const [error,setError]=useState('');
  useEffect(()=>{if(mode==='demo')void api.get<{speed:number}>('/demo/state').then(s=>setSpeed(s.speed)).catch(()=>{})},[mode]);
  if(mode!=='demo')return null;
  async function change(value:number){setBusy(true);setError('');try{await api.caregiver.post('/demo/speed',{speed:value});setSpeed(value)}catch{setError('Could not change demo speed.')}finally{setBusy(false)}}
  async function reseed(){setBusy(true);setError('');try{await api.caregiver.post('/demo/reseed',{});setSpeed(1)}catch{setError('Could not reseed demo.')}finally{setBusy(false)}}
  return <section className="demo-settings"><h3>Demo mode</h3><label><input type="checkbox" checked={speed===60} disabled={busy} onChange={e=>void change(e.target.checked?60:1)}/> 60× demo clock</label><button disabled={busy} onClick={()=>void reseed()}>Reseed demo</button>{error&&<p role="alert">{error}</p>}</section>;
}
