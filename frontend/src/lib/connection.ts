import {storage} from '../platform/storage';
export type Role='elder'|'family';
export type Connection={serverUrl:string;deviceToken:string;caregiverToken:string;role:Role|null;onboarded:boolean};
let current:Connection={serverUrl:'',deviceToken:'',caregiverToken:'',role:null,onboarded:false};
export function connection(){return current}
export async function loadConnection(){
  const [serverUrl,deviceToken,caregiverToken,role,onboarded]=await Promise.all(['server-url','device-token','caregiver-token','role','onboarded'].map(k=>storage.get(k)));
  current={serverUrl:serverUrl||'',deviceToken:deviceToken||'',caregiverToken:caregiverToken||'',role:role==='elder'||role==='family'?role:null,onboarded:onboarded==='true'};return current;
}
export async function saveConnection(patch:Partial<Connection>){
  const keys:Record<keyof Connection,string>={serverUrl:'server-url',deviceToken:'device-token',caregiverToken:'caregiver-token',role:'role',onboarded:'onboarded'};
  for(const [key,value] of Object.entries(patch)){const k=key as keyof Connection;if(value===null||value==='')await storage.remove(keys[k]);else await storage.set(keys[k],String(value));}
  current={...current,...patch};window.dispatchEvent(new Event('smriti:connection'));return current;
}
// Plain HTTP on the phone only reaches this same device (e.g. `adb reverse tcp:3000 tcp:3000`
// during development), so nothing crosses the network unencrypted. Compared against the
// parsed, normalised hostname, so look-alikes such as localhost.evil.com never match.
const NATIVE_HTTP_HOSTS=new Set(['localhost','127.0.0.1']);
export function serverUrl(value:string,native:boolean){
  const u=new URL(value);if(u.username||u.password||u.search||u.hash)throw new Error('Use a server URL without a password, query, or fragment.');
  if(u.protocol==='http:'){if(native&&!NATIVE_HTTP_HOSTS.has(u.hostname))throw new Error('Use an HTTPS server URL.');}
  else if(u.protocol!=='https:')throw new Error('Use an HTTPS server URL.');
  return u.href.replace(/\/$/,'');
}
export function apiUrl(path:string){return `${current.serverUrl}/api${path}`}
export function authHeaders(caregiver=false){
  const token=caregiver?current.caregiverToken:current.deviceToken;
  return {...(token?{Authorization:`Bearer ${token}`}:{ }),...(current.deviceToken?{'X-Device-Token':current.deviceToken}:{})};
}
export async function invalidateToken(caregiver=false){await saveConnection(caregiver?{caregiverToken:'',onboarded:false}:{deviceToken:'',onboarded:false});window.dispatchEvent(new Event('smriti:reauth'));}
export async function mediaBlob(path:string){
  const url=new URL(path,current.serverUrl||window.location.origin);
  if(url.origin!==new URL(current.serverUrl||window.location.origin).origin)throw new Error('Untrusted media URL');
  const response=await fetch(url,{headers:authHeaders(),credentials:'include'});
  if(!response.ok)throw new Error(`Audio ${response.status}`);return response.blob();
}
