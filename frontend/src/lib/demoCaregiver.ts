import {api} from './api';
import {connection,saveConnection} from './connection';
let pending:Promise<void>|undefined;
// Caller must first confirm /health reports demo. Deduplicate StrictMode mounts.
export function signInDemoCaregiver(){
  if(connection().caregiverToken)return Promise.resolve();
  if(!pending){const server=connection().serverUrl;pending=api.post<{token:string}>('/auth/login',{email:'demo@smritisaathi.app',password:'demo12345'}).then(async login=>{if(connection().serverUrl===server)await saveConnection({caregiverToken:login.token})}).finally(()=>{pending=undefined})}
  return pending;
}
