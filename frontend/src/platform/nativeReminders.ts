import {LocalNotifications,type LocalNotificationSchema} from '@capacitor/local-notifications';
import type {Schedule,ScheduleItem,Platform} from './types';
import {storage,readStored} from './storage';
const CHANNEL='smriti_reminders', ACTION='smriti_dose';
const listeners=new Set<(item:ScheduleItem)=>void>();
let pending:ScheduleItem|undefined,initialized:Promise<void>|undefined;
let sync:Promise<void>=Promise.resolve();
function notificationId(item:ScheduleItem){
  const id=item.ref_id*2+(item.kind==='checkin'?1:0);
  if(!Number.isSafeInteger(id)||id<1||id>2147483647)throw new Error('Reminder ID is out of range');
  return id;
}
function notification(item:ScheduleItem,at:Date):LocalNotificationSchema{
  return {id:notificationId(item),title:'Smriti Saathi',body:item.title,channelId:CHANNEL,sound:'reminder_voice',smallIcon:'ic_stat_smriti',actionTypeId:item.kind==='dose'?ACTION:undefined,schedule:{at,allowWhileIdle:true},extra:{smriti:true,item}};
}
async function initialize(){
  if(initialized)return initialized;
  initialized=(async()=>{
    await LocalNotifications.createChannel({id:CHANNEL,name:'Medicine and check-in reminders',importance:4,sound:'reminder_voice',vibration:true,visibility:0});
    // Foreground actions guarantee JS is started after a cold launch. Mac B can
    // replace this with a native persisted worker for truly headless delivery.
    await LocalNotifications.registerActionTypes({types:[{id:ACTION,actions:[{id:'confirm',title:'Le li',foreground:true},{id:'snooze',title:'Baad mein',foreground:true}]}]});
    await LocalNotifications.addListener('localNotificationActionPerformed',event=>{
      void (async()=>{
        const item=event.notification.extra?.item as ScheduleItem|undefined;
        if(!item||!event.notification.extra?.smriti)return;
        if(event.actionId==='confirm'||event.actionId==='snooze'){
          const {submitAnswer}=await import('../lib/api');
          if(event.actionId==='snooze'){
            const at=new Date(Date.now()+10*60*1000);
            await storage.set(`snooze:${item.id}`,at.toISOString());
            await LocalNotifications.schedule({notifications:[notification(item,at)]});
          }else{
            await storage.remove(`snooze:${item.id}`);
            await LocalNotifications.cancel({notifications:[{id:notificationId(item)}]});
          }
          // Persist before trying the network; retries retain this action's key.
          // 'snoozed' is a distinct, non-escalating answer state — it must
          // never be sent as 'declined', which starts the declined-dose
          // escalation on the backend (see docs/MOBILE_CONTRACT.md).
          await submitAnswer({idempotency_key:crypto.randomUUID(),prompt:'dose',ref_id:item.ref_id,state:event.actionId==='confirm'?'confirmed':'snoozed',value:event.actionId==='confirm'?'yes':null,transcript:null,latency_ms:null,answered_at:new Date().toISOString()});
        }else{
          if(listeners.size)listeners.forEach(f=>f(item));else{pending=item;await storage.set('notification-open',JSON.stringify(item));}
          window.dispatchEvent(new Event('smriti:open-reminder'));
        }
      })().catch(error=>window.dispatchEvent(new CustomEvent('smriti:error',{detail:String(error)})));
    });
    await LocalNotifications.addListener('localNotificationReceived',event=>{const item=event.extra?.item as ScheduleItem|undefined;if(event.extra?.smriti&&item){if(listeners.size)listeners.forEach(f=>f(item));else{pending=item;void storage.set('notification-open',JSON.stringify(item));}window.dispatchEvent(new Event('smriti:open-reminder'));}});
    pending=await readStored<ScheduleItem|undefined>('notification-open',undefined);
  })();
  return initialized;
}
export const nativeReminders:Platform['reminders']={initialize,
  onOpen(handler){listeners.add(handler);if(pending){const item=pending;pending=undefined;void storage.remove('notification-open');handler(item)}return()=>{listeners.delete(handler)}},
  syncSchedule(schedule:Schedule){
    const run=async()=>{
      await initialize();
      const permission=await LocalNotifications.checkExactNotificationSetting();
      if(permission.exact_alarm!=='granted')throw new Error('Enable exact alarms for on-time reminders');
      const existing=await LocalNotifications.getPending();
      const future:LocalNotificationSchema[]=[];
      for(const item of schedule.items){const snooze=await storage.get(`snooze:${item.id}`);const at=new Date(snooze||item.scheduled_at);if(at.getTime()>Date.now())future.push(notification(item,at));}
      const desired=new Set(future.map(n=>n.id));
      // Preserve an outstanding ten-minute snooze even when it left the feed.
      for(const old of existing.notifications){if(old.extra?.smriti&&!desired.has(old.id)){const item=old.extra.item as ScheduleItem;const at=await storage.get(`snooze:${item.id}`);if(at&&Date.parse(at)>Date.now()){future.push(notification(item,new Date(at)));desired.add(old.id);}}}
      if(future.length)await LocalNotifications.schedule({notifications:future});
      const stale=existing.notifications.filter(n=>n.extra?.smriti&&!desired.has(n.id));
      if(stale.length)await LocalNotifications.cancel({notifications:stale.map(n=>({id:n.id}))});
      await storage.set('schedule-version',String(schedule.schedule_version));
    };
    sync=sync.catch(()=>{}).then(run);return sync;
  },
};
