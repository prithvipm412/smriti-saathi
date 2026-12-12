import {connection} from '../lib/connection';
import {syncReminderVoices,enableDemoVoiceAccess} from './reminderVoices';
import {registerPush} from './push';
import {platform,type Schedule} from './index';
import {api,flushAnswers} from '../lib/api';
let refresh:Promise<void>|undefined;
let refreshAgain=false;
export function refreshSchedule(){
  if(refresh){refreshAgain=true;return refresh;}
  refresh=(async()=>{
    const c=connection();
    if(platform.native?c.role!=='elder':c.role!=='elder'&&!window.location.pathname.startsWith('/elder'))return;
    let token=c.deviceToken;
    if(!token){
      const health=await api.get<{app_mode:string}>('/health');
      if(health.app_mode!=='demo')return;
      // The contract's seeded elder credential is used only on a confirmed demo server.
      token='dt_demo_elder';enableDemoVoiceAccess();
    }
    const schedule=await api.get<Schedule>('/schedule?days=2',{Authorization:`Bearer ${token}`});
    if(!Array.isArray(schedule.items))return;
    await Promise.all([syncReminderVoices(schedule.items),platform.reminders.syncSchedule(schedule)]);
  })().catch(error=>{window.dispatchEvent(new CustomEvent('smriti:error',{detail:String(error)}));}).finally(()=>{refresh=undefined;if(refreshAgain){refreshAgain=false;void refreshSchedule()}});return refresh;
}
export async function startRuntime(){
  await platform.net.onChange(online=>{if(online){void registerPush();void flushAnswers();void refreshSchedule()}});
  void registerPush();
  window.addEventListener('smriti:setup-done',()=>{void registerPush();void refreshSchedule()});
  void flushAnswers();void refreshSchedule();
  if(platform.native){const {App}=await import('@capacitor/app');await App.addListener('appStateChange',({isActive})=>{if(isActive){void flushAnswers();void refreshSchedule()}});}
}
