import {apiUrl,connection} from './connection';
import {api} from './api';
import {mockEvents} from './mockEvents';
export type StreamEvent={event:string;data:any};
export function connectStream(role:'elder'|'caregiver'|'family',onEvent:(e:StreamEvent)=>void){
  if(import.meta.env.VITE_USE_MOCK==='true'){const off=mockEvents.subscribe(onEvent);const id=window.setInterval(()=>onEvent({event:'clock',data:{virtual_now:new Date().toISOString(),speed:1}}),5000);return()=>{clearInterval(id);off()};}
  let source:EventSource|undefined;
  const open=()=>{source?.close();const c=connection();const actual=role==='caregiver'&&c.role==='family'?'family':role;const query=new URLSearchParams({role:actual});if(c.deviceToken)query.set('token',c.deviceToken);source=new EventSource(`${apiUrl('/stream')}?${query}`,{withCredentials:true});
    for(const event of ['clock','reminder','checkin','game','elder_state','dose_update','checkin_update','alert','alert_update','message','insights_update','schedule_changed','daily_summary'])source.addEventListener(event,e=>{try{onEvent({event,data:JSON.parse((e as MessageEvent).data)})}catch{}});
    source.onerror=()=>{if(c.deviceToken)void api.get('/elder').catch(()=>{});};
  };
  open();window.addEventListener('smriti:connection',open);
  return()=>{source?.close();window.removeEventListener('smriti:connection',open)};
}
