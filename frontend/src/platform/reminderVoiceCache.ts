import type {ScheduleItem} from './types';
export interface VoiceStore {
  get(version:string):Promise<Blob|null>;
  put(version:string,blob:Blob):Promise<void>;
  keys():Promise<string[]>;
  remove(version:string):Promise<void>;
}
// Serialized reconciliation prevents a slow old download from restoring a deleted slot.
export class ReminderVoiceCache {
  private pending=Promise.resolve();
  constructor(private store:VoiceStore,private download:(url:string)=>Promise<Blob>){}
  sync(items:ScheduleItem[]){
    const run=async()=>{
      const wanted=new Map(items.filter(i=>i.voice_url&&i.voice_version).map(i=>[i.voice_version!,i.voice_url!]));
      for(const [version,url] of wanted){
        try{if(!await this.store.get(version))await this.store.put(version,await this.download(url))}catch{/* Built-in voice remains available. */}
      }
      for(const version of await this.store.keys())if(!wanted.has(version))await this.store.remove(version);
    };
    this.pending=this.pending.catch(()=>{}).then(run);return this.pending;
  }
  async get(version?:string|null){try{return version?await this.store.get(version):null}catch{return null}}
}
export async function playReminderVoice(blob:Blob|null,play:(blob:Blob)=>Promise<void>,builtin:()=>Promise<void>,active:()=>boolean){
  if(!active())return;
  if(blob){try{await play(blob);return}catch{/* Silently fall through to Sarvam, then TTS. */}}
  if(active())await builtin();
}
