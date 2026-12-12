import {registerPush} from './push';
import {platform,type Schedule} from './index';
import {api,flushAnswers} from '../lib/api';
let refresh:Promise<void>|undefined;
export function refreshSchedule(){
  if(refresh)return refresh;
  refresh=(async()=>{if(!platform.native||await platform.storage.get('role')!=='elder')return;const schedule=await api.get<Schedule>('/schedule?days=2');await platform.reminders.syncSchedule(schedule)})().catch(error=>{window.dispatchEvent(new CustomEvent('smriti:error',{detail:String(error)}));}).finally(()=>{refresh=undefined});return refresh;
}
export async function startRuntime(){
  await platform.net.onChange(online=>{if(online){void registerPush();void flushAnswers();void refreshSchedule()}});
  void registerPush();
  window.addEventListener('smriti:setup-done',()=>{void registerPush();void refreshSchedule()});
  void flushAnswers();void refreshSchedule();
  if(platform.native){const {App}=await import('@capacitor/app');await App.addListener('appStateChange',({isActive})=>{if(isActive){void flushAnswers();void refreshSchedule()}});}
}
