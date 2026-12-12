import {Capacitor} from '@capacitor/core';
import {connection} from '../lib/connection';
import {api} from '../lib/api';
let initialized=false,listening=false;
let pending:Promise<void>|undefined;
export function registerPush():Promise<void>{
  if(pending)return pending;
  pending=(async()=>{
    if(initialized||!Capacitor.isNativePlatform()||connection().role!=='family'||!connection().deviceToken||import.meta.env.VITE_FIREBASE_CONFIGURED!=='true')return;
    try{
      const features=await api.get<{push?:{configured:boolean}}>('/integrations');if(!features.push?.configured)return;
      const {PushNotifications}=await import('@capacitor/push-notifications');
      if((await PushNotifications.checkPermissions()).receive!=='granted')return;
      if(!listening){
        await PushNotifications.addListener('registration',token=>{void api.post('/push/register',{fcm_token:token.value}).catch(()=>{initialized=false})});
        await PushNotifications.addListener('registrationError',()=>{initialized=false});
        listening=true;
      }
      initialized=true;await PushNotifications.register();
    }catch{initialized=false;/* Firebase is optional; SSE remains active. */}
  })().finally(()=>{pending=undefined});return pending;
}
