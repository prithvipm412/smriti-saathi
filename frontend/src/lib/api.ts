import {reportFailure} from './failure';
import {apiUrl,authHeaders,invalidateToken,connection} from './connection';
import {platform} from '../platform';
import {queueScope,cacheSchedule,getCachedSchedule,queueAnswer,pendingAnswers,removeQueued,type QueuedAnswer} from './offline';
import {mockEvents} from './mockEvents';
import {today,elder,journey} from '../mocks/fixtures';

const mock=import.meta.env.VITE_USE_MOCK==='true';
const mockSettings={checkin_times:{morning:'09:30',evening:'19:00'},quiet_hours:{start:'22:30',end:'06:30'},sensitivity:'normal' as const,address_term:'Mummy',language:'hi-IN' as const};
const mockMedicines=[{id:1,name:'BP ki dawai',times:['09:00','21:00'],active:true},{id:2,name:'Sugar ki dawai',times:['14:00'],active:true}];
const mockIntegrations={sms:{configured:false,label:'SMS: key not set — simulated'},sarvam:{configured:false,label:'Sarvam: key not set — using browser voice'}};
let mockDemo={speed:1 as 1|60,virtual_now:today.virtual_now,simulate_no_response:false};

export class ApiError extends Error {constructor(public status:number,message:string){super(message)}}
async function request<T>(path:string,init?:RequestInit,caregiver=false):Promise<T>{
  if(mock)return fake<T>(path,init);
  if(path==='/today'&&!await platform.net.online()){const cached=await getCachedSchedule<T>();if(cached)return cached;}
  let response:Response;
  try{
    response=await fetch(apiUrl(path),{credentials:'include',...init,headers:{...authHeaders(caregiver),...(init?.body instanceof FormData?{}:{'Content-Type':'application/json'}),...init?.headers}});
  }catch(error){reportFailure('Cannot reach the server. Check Wi-Fi and try again. / सर्वर से संपर्क नहीं हुआ। इंटरनेट जाँचें और फिर कोशिश करें।');if(path==='/today'){const cached=await getCachedSchedule<T>();if(cached)return cached;}throw error;}
  if(!response.ok){if(response.status===401)reportFailure('Your session expired. Please log in or pair again. / सत्र खत्म हो गया। फिर लॉग इन करें या फ़ोन जोड़ें।');if(response.status===401&&(caregiver?connection().caregiverToken:connection().deviceToken))await invalidateToken(caregiver);let detail=`API ${response.status}`;try{detail=(await response.json()).detail||detail}catch{}throw new ApiError(response.status,typeof detail==='string'?detail:JSON.stringify(detail));}
  const result=await response.json() as T;
  if(path==='/today')await cacheSchedule(result);
  return result;
}

function fake<T>(path:string,init?:RequestInit):Promise<T>{
  const route=path.split('?')[0];
  if(route==='/today')return Promise.resolve(today as T);
  if(route==='/elder')return Promise.resolve(elder as T);
  if(route==='/week')return Promise.resolve({days:journey(),baseline:{checkin_completion:{mean:.97,std:.04},dose_adherence:{mean:.95,std:.05},unclear_rate:{mean:.06,std:.03},repeat_count:{mean:.8,std:.6},game_score:{mean:.8,std:.07},median_latency_ms:{mean:2200,std:300}}} as T);
  if(route==='/insights/change')return Promise.resolve({status:'changed',days_of_data:14,learning_progress:{have:14,need:5},card:{what_changed_en:['Missed 2 check-ins in the last 3 days (usually 0).','Repeated questions 4–5 times a day (usually about 1).'],what_changed_hi:['Pichhle 3 dinon mein 2 check-in miss hue.'],since:'2026-11-27',based_on_days:14,next_actions:[{label:'Call Mummy',action:'call_elder'},{label:'Open doctor summary',action:'open_report'}],unknowns_en:'This may have a simple reason, like a bad night’s sleep or a cold.',unknowns_hi:'Iski koi simple wajah bhi ho sakti hai.'}} as T);
  if(route==='/health')return Promise.resolve({status:'ok',app_mode:'demo',virtual_now:today.virtual_now,speed:mockDemo.speed} as T);
  if(route==='/system-health')return Promise.resolve({duplicate_reminders:0,median_distress_latency_ms:640,checkin_valid_rate:.93,unclear_rate:.07} as T);
  if(route==='/settings'){if(init?.method==='PUT')return Promise.resolve(JSON.parse(String(init.body)) as T);return Promise.resolve(mockSettings as T);}
  if(route==='/medicines')return Promise.resolve(mockMedicines as T);
  if(route==='/contacts')return Promise.resolve([{id:1,name:'Rohan Sharma',relation:'beta',phone:'+91 90000 00001',role:'primary'},{id:2,name:'Meera Sharma',relation:'beti',phone:'+91 90000 00002',role:'backup'}] as T);
  if(route==='/integrations')return Promise.resolve(mockIntegrations as T);
  if(route==='/alerts')return Promise.resolve(today.open_alerts as T);
  if(route==='/messages'&&init?.method==='POST')return Promise.resolve({id:1,from_name:'Rohan',created_at:today.virtual_now,duration_s:0,played:false,audio_url:'/api/messages/1/audio'} as T);
  if(route==='/messages'||route==='/messages/unplayed')return Promise.resolve([] as T);
  if(route==='/audit')return Promise.resolve({items:[{id:1,at:today.virtual_now,actor:'system',action:'dose.remind_1',details:{dose_id:1}}],page:1,pages:1} as T);
  if(route==='/report')return Promise.resolve({range:{from:'2026-11-15',to:'2026-11-29'},elder,days:journey(),alerts:today.open_alerts,summary_en:'A 14-day care overview.',disclaimer:'This summary supports a conversation with a doctor.'} as T);
  if(route==='/outbox')return Promise.resolve([] as T);
  if(route==='/consent'||route==='/elder/pause'){
    const body=init?.body?JSON.parse(String(init.body)):{};
    if(route==='/consent')elder.consent_given=body.given;
    if(route==='/elder/pause')elder.paused=body.paused;
    return Promise.resolve(elder as T);
  }
  if(route==='/demo/state')return Promise.resolve(mockDemo as T);
  if(route==='/demo/speed'){mockDemo={...mockDemo,...JSON.parse(String(init?.body||'{}'))};return Promise.resolve(mockDemo as T);}
  if(route==='/demo/reseed'){mockDemo={speed:1,virtual_now:today.virtual_now,simulate_no_response:false};mockEvents.emit({event:'reseed',data:{}});return Promise.resolve({ok:true} as T);}
  if(route.startsWith('/demo/trigger/')){
    const kind=route.split('/').pop();
    const event=kind==='dose'?'reminder':kind==='checkin'?'checkin':kind==='game'?'game':'simulate_no_response';
    mockEvents.emit({event,data:kind==='dose'?{dose_id:1,medicine_name:'BP ki dawai',step:'remind_1'}:kind==='checkin'?{checkin_id:1,slot:'morning'}:{}});
    return Promise.resolve({ok:true} as T);
  }
  if(route==='/games/next')return Promise.resolve({session_id:41,type:'words',level:2,words:[{display:'chai',tts:'chai'},{display:'phool',tts:'phool'},{display:'ghar',tts:'ghar'}],filler_question:'Aaj mausam kaisa hai?'} as T);
  if(route==='/games/result')return Promise.resolve({correct:2,total:3,score:.67,praise:'Bahut achha!',next_level:2} as T);
  if(route==='/interpret'){
    const body=JSON.parse(String(init?.body||'{}'));const prompt=body.context?.prompt;
    if(prompt==='checkin_mood')return Promise.resolve({intent:'mood',value:'good',confidence:.9,flags:[]} as T);
    return Promise.resolve({intent:'yes',value:'yes',confidence:.9,flags:[]} as T);
  }
  if(route==='/answers')return Promise.resolve({ok:true,duplicate:false} as T);
  if(route==='/distress')return Promise.resolve({alert_id:1,latency_ms:0} as T);
  if(route.startsWith('/alerts/')&&route.endsWith('/ack'))return Promise.resolve(today.open_alerts[0] as T);
  if(route.startsWith('/alerts/')&&route.endsWith('/handle'))return Promise.resolve(today.open_alerts[0] as T);
  return Promise.resolve([] as T);
}

export async function submitAnswer(answer:QueuedAnswer){
  const scope=queueScope();await queueAnswer(answer);if(scope!==queueScope())return{ok:true,duplicate:false,queued:true};
  try{const result=await request<{ok:boolean;duplicate:boolean}>('/answers',{method:'POST',body:JSON.stringify(answer)});await removeQueued(answer.idempotency_key,scope);return result;}
  catch{return{ok:true,duplicate:false,queued:true};}
}
let flushing:Promise<void>|undefined;
export function flushAnswers(){
  if(flushing)return flushing;
  flushing=(async()=>{if(!await platform.net.online())return;const scope=queueScope();for(const item of await pendingAnswers(scope)){if(scope!==queueScope())break;try{await request('/answers',{method:'POST',body:JSON.stringify(item)});await removeQueued(item.idempotency_key,scope);}catch{break;}}})().finally(()=>{flushing=undefined});return flushing;
}
export const api={caregiver:{get:<T>(path:string)=>request<T>(path,undefined,true),post:<T>(path:string,body?:unknown)=>request<T>(path,{method:'POST',body:JSON.stringify(body)},true),put:<T>(path:string,body:unknown)=>request<T>(path,{method:'PUT',body:body instanceof FormData?body:JSON.stringify(body)},true),delete:<T>(path:string)=>request<T>(path,{method:'DELETE'},true)},get:<T>(path:string,headers?:Record<string,string>)=>request<T>(path,headers?{headers}:undefined),post:<T>(path:string,body?:unknown)=>request<T>(path,{method:'POST',body:body instanceof FormData?body:JSON.stringify(body)}),put:<T>(path:string,body:unknown)=>request<T>(path,{method:'PUT',body:JSON.stringify(body)}),delete:<T>(path:string)=>request<T>(path,{method:'DELETE'})};
