import {apiUrl,connection} from './connection';
import {api} from './api';
import {mockEvents} from './mockEvents';
export type StreamEvent={event:string;data:any};
const STALE_MS=12000,POLL_MS=3000;
export function connectStream(role:'elder'|'caregiver'|'family',onEvent:(e:StreamEvent)=>void){
  if(import.meta.env.VITE_USE_MOCK==='true'){const off=mockEvents.subscribe(onEvent);const id=window.setInterval(()=>onEvent({event:'clock',data:{virtual_now:new Date().toISOString(),speed:1}}),5000);return()=>{clearInterval(id);off()};}
  let source:EventSource|undefined,lastEventAt=Date.now(),staleTimer:number|undefined,pollTimer:number|undefined,stopped=false;
  const emit=(e:StreamEvent)=>{lastEventAt=Date.now();stopPolling();onEvent(e)};
  // If a proxy (e.g. a Cloudflare quick tunnel — see docs/DEMO_SCRIPT.md)
  // buffers/drops the SSE stream, live updates must never silently stop:
  // fall back to polling every 3s (re-opening the EventSource each tick too)
  // until an SSE event, including the server's own heartbeat, proves the
  // stream is flowing again.
  function startPolling(){
    if(pollTimer||stopped)return;
    const c=connection();
    pollTimer=window.setInterval(()=>{
      void api.get<{virtual_now:string;speed:number}>('/health').then(h=>{if(!stopped)onEvent({event:'clock',data:{virtual_now:h.virtual_now,speed:h.speed}})}).catch(()=>{});
      if(role!=='elder')void api.get<import('./types').Today>('/today').then(t=>{if(stopped)return;t.doses.forEach(data=>onEvent({event:'dose_update',data}));t.checkins.forEach(data=>onEvent({event:'checkin_update',data}));t.open_alerts.forEach(data=>onEvent({event:'alert_update',data}));}).catch(()=>{});
      if(c.deviceToken)void api.get('/elder').catch(()=>{});
      open();
    },POLL_MS);
  }
  function stopPolling(){if(pollTimer){clearInterval(pollTimer);pollTimer=undefined}}
  function watchStale(){
    if(staleTimer)clearInterval(staleTimer);
    staleTimer=window.setInterval(()=>{if(Date.now()-lastEventAt>=STALE_MS)startPolling()},1000);
  }
  const open=()=>{
    if(stopped)return;
    source?.close();const c=connection();const actual=role==='caregiver'&&c.role==='family'?'family':role;const query=new URLSearchParams({role:actual});if(c.deviceToken)query.set('token',c.deviceToken);source=new EventSource(`${apiUrl('/stream')}?${query}`,{withCredentials:true});
    for(const event of ['clock','reminder','checkin','game','elder_state','dose_update','checkin_update','alert','alert_update','message','insights_update','schedule_changed','daily_summary','voice_updated'])source.addEventListener(event,e=>{try{emit({event,data:JSON.parse((e as MessageEvent).data)})}catch{}});
    source.onerror=()=>{if(c.deviceToken)void api.get('/elder').catch(()=>{});};
  };
  lastEventAt=Date.now();open();watchStale();window.addEventListener('smriti:connection',open);
  return()=>{stopped=true;source?.close();stopPolling();if(staleTimer)clearInterval(staleTimer);window.removeEventListener('smriti:connection',open)};
}
