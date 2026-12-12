import {test as base,expect,type Page} from '@playwright/test';
export type Answer={idempotency_key:string;prompt:string;ref_id:number;state:string;value:string};
export type Harness={answers:Answer[];attempts:Answer[];interpreted:any[];requests:Array<{path:string;headers:Record<string,string>}>;offline:boolean;failAfterAccept:boolean;mode:'demo'|'home';setupMissing:boolean;setupBodies:unknown[];unauthorized:boolean};
export const test=base.extend<{h:Harness}>({h:async({page},use)=>{
  const h:Harness={answers:[],attempts:[],interpreted:[],requests:[],offline:false,failAfterAccept:false,mode:'demo',setupMissing:false,setupBodies:[],unauthorized:false};
  const elder={id:1,name:'Shanti Sharma',address_term:'Mummy',language:'hi-IN',photo_url:null,paused:false,consent_given:true};
  await page.addInitScript(()=>{
    const w=window as any;
    w.__replies=[];w.__voiceLines=[];w.__activeVoices=0;w.__maxVoices=0;w.__listenCalls=0;w.__overlap=false;
    const sources=new Set<EventTarget>();
    w.__streamUrls=[];
    class FakeSource extends EventTarget{url:string;constructor(url:string){super();this.url=url;w.__streamUrls.push(url);sources.add(this)}close(){sources.delete(this)}}
    if(!location.search.includes('real-stream'))w.EventSource=FakeSource;
    w.__emit=(event:string,data:any)=>{sources.forEach(s=>s.dispatchEvent(new MessageEvent(event,{data:JSON.stringify(data)})))};
    let rejectListen:((e:Error)=>void)|undefined;let resolveListen:((x:any)=>void)|undefined;
    w.__reply=(value:any)=>{if(resolveListen){const fn=resolveListen;resolveListen=undefined;rejectListen=undefined;value===null?fn([]):fn(Array.isArray(value)?value:[{text:value,confidence:0}])}else w.__replies.push(value)};
    const stops=new Set<()=>void>();
    const voice={async speak(text:string){w.__voiceLines.push(text);w.__activeVoices++;w.__maxVoices=Math.max(w.__maxVoices,w.__activeVoices);await new Promise<void>(resolve=>{let done=false;const stop=()=>{if(done)return;done=true;clearTimeout(timer);w.__activeVoices--;stops.delete(stop);resolve()};const timer=setTimeout(stop,40);stops.add(stop)})},async playClip(){},async playUrl(){},async stopAll(){for(const f of stops)f()},async preload(){},unlock(){},unlocked(){return true},isSpeaking(){return w.__activeVoices>0}};
    w.__SMRITI_PLATFORM__={voice,speech:{supported:()=>true,async abort(){rejectListen?.(new Error('stopped'));rejectListen=undefined;resolveListen=undefined},async listen(){w.__listenCalls++;if(w.__activeVoices)w.__overlap=true;const next=w.__replies.shift();if(next==='hold')return new Promise((resolve,reject)=>{resolveListen=resolve;rejectListen=reject});if(next===undefined||next===null)throw new Error('no-speech');return Array.isArray(next)?next:[{text:next,confidence:0}];}}};
  });
  await page.route('**/api/**',async route=>{
    const req=route.request(),path=new URL(req.url()).pathname.replace('/api',''),body=req.postDataJSON();h.requests.push({path,headers:req.headers()});
    const json=(value:unknown,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(value)});
    if(path==='/stream')return route.fulfill({status:200,contentType:'text/event-stream',body:''});
    if(h.offline&&path!=='/health')return route.abort('internetdisconnected');
    if(h.unauthorized&&path==='/elder')return json({detail:'device not paired'},401);
    if(path==='/health')return json({status:'ok',app_mode:h.mode,speed:1,virtual_now:new Date().toISOString(),setup_required:h.mode==='home'});
    if(path==='/elder')return json(elder);
    if(path==='/today')return json({date:'2026-12-12',virtual_now:new Date().toISOString(),elder,device_online:true,repeat_count:0,open_alerts:[],doses:[{id:42,medicine_id:1,medicine_name:'BP ki dawai',scheduled_at:new Date().toISOString(),status:h.answers.some(a=>a.state==='confirmed')?'confirmed':'pending',steps:[]}],checkins:[{id:7,slot:'morning',scheduled_at:new Date().toISOString(),status:'pending',answers:{}}]});
    if(path==='/interpret'){
      h.interpreted.push(body);const text=body.alternatives.map((a:any)=>a.text).join(' ').toLowerCase();
      const intent=/gir|help|bachao|मदद|गिर/.test(text)?'distress':/pause|ruko/.test(text)?'pause':body.context.prompt==='checkin_mood'?'mood':/haan|yes|हाँ|हां/.test(text)?'yes':'no';
      return json({intent,value:intent==='mood'?'good':intent,flags:intent==='distress'?['distress']:[]});
    }
    if(path==='/answers'){h.attempts.push(body);const duplicate=h.answers.some(a=>a.idempotency_key===body.idempotency_key);if(!duplicate)h.answers.push(body);if(h.failAfterAccept){h.failAfterAccept=false;return route.abort('connectionreset')}return json({ok:true,duplicate});}
    if(path==='/elder/pause'){elder.paused=body.paused;return json(elder)}
    if(path==='/auth/register')return json({ok:true});
    if(path==='/auth/login')return json({token:'bt_family',caregiver:{id:1,email:'family@example.com',name:'Rohan'}});
    if(path==='/pair/start')return json({code:'483920',expires_at:new Date(Date.now()+600000).toISOString()});
    if(path==='/pair/claim')return json({device_token:body.role==='elder'?'dt_elder':'dt_family',role:body.role,household:{elder_name:'Shanti'}});
    if(path==='/setup'){h.setupBodies.push(body);return json(h.setupMissing?{detail:'Not found'}:{ok:true},h.setupMissing?404:200)}
    if(path==='/summary/today')return json({date:'2026-12-12',generated_at:null,text_en:'Today: one medicine confirmed.',text_hi:'आज एक दवाई ली।',doses_on_time:1,doses_total:2,checkins_done:0,checkins_total:2,open_alerts:0});
    if(path==='/system-health')return json({duplicate_reminders:0,median_distress_latency_ms:0,checkin_valid_rate:1,unclear_rate:0});
    if(path==='/integrations')return json({sms:{configured:false,label:'Not configured'},sarvam:{configured:false,label:'Not configured'},push:{configured:false},stt:{configured:false}});
    if(path==='/settings')return json({checkin_times:{morning:'09:30',evening:'19:00'},quiet_hours:{start:'22:30',end:'06:30'},address_term:'Mummy',language:'hi-IN',sensitivity:'normal'});
    if(path==='/audit')return json({items:[{id:1,at:new Date().toISOString(),action:'dose.remind_1',actor:'system',details:{}}],page:1,pages:1});
    if(path==='/week')return json({days:[],baseline:{}});
    if(path==='/insights/change')return json({status:'learning',learning_progress:{have:0,need:5}});
    if(path==='/contacts')return json([{id:1,name:'Rohan',phone:'+919000000001',role:'primary'}]);
    if(path==='/demo/state'||path==='/demo/speed')return json({speed:body?.speed||1,virtual_now:new Date().toISOString(),simulate_no_response:false});
    if(path==='/report')return json({elder,range:{from:'2026-12-01',to:'2026-12-12'},days:[],alerts:[],summary_en:'',disclaimer:''});
    return json([]);
  });
  await use(h);
}});
export {expect};
export async function replyQueue(page:Page,items:any[]){await page.evaluate(items=>{(window as any).__replies.push(...items)},items)}
export async function trigger(page:Page,id=42){await page.evaluate(id=>{(window as any).__emit('reminder',{dose_id:id,medicine_name:'BP ki dawai',step:'remind_1'})},id)}
export async function ready(page:Page){await page.goto('/elder');await expect(page.getByRole('button',{name:'Baat karein'})).toBeVisible();await expect.poll(()=>page.evaluate(()=>(window as any).__streamUrls.length)).toBeGreaterThan(0)}
