import type {VoiceStore} from './reminderVoiceCache';

// Only the parts of @capacitor/filesystem and our storage this store needs, so tests can fake them.
export type VoiceFs={
  readFile(o:{directory:any;path:string;encoding?:any}):Promise<{data:string|Blob}>;
  writeFile(o:{directory:any;path:string;data:string;encoding?:any;recursive?:boolean}):Promise<unknown>;
  readdir(o:{directory:any;path:string}):Promise<{files:Array<{name:string}>}>;
  deleteFile(o:{directory:any;path:string}):Promise<unknown>;
};
export type VoicePrefs={get(key:string):Promise<string|null>;set(key:string,value:string):Promise<void>};

// Capacitor logs every rejected native call ("Sending plugin error") even when JS catches it,
// so this store never asks the Filesystem about a folder or file it hasn't written:
// - the folder is only listed once a Preferences marker says a clip was saved into it
//   (Directory.Data survives everything except uninstall / `pm clear`, which also clear Preferences);
// - get() checks that listing before reading, so a version that isn't cached is never readFile'd.
export function createNativeVoiceStore(fs:VoiceFs,prefs:VoicePrefs,opts:{root:string;directory:unknown;utf8:unknown}):VoiceStore{
  const {root,directory,utf8}=opts;
  const marker=`reminder-voices-dir:${root}`;
  const path=(version:string)=>{if(!/^[a-f0-9]{16}$/.test(version))throw new Error('Invalid version');return `${root}/${version}`};
  async function keys(){
    if(await prefs.get(marker).catch(()=>null)!=='1')return [];
    try{return (await fs.readdir({directory,path:root})).files.filter(f=>f.name.endsWith('.audio')).map(f=>f.name.slice(0,-6))}catch{return []}
  }
  return {
    keys,
    async get(v){
      try{
        if(!(await keys()).includes(v))return null;
        const {data}=await fs.readFile({directory,path:`${path(v)}.audio`});
        const mime=await fs.readFile({directory,path:`${path(v)}.mime`,encoding:utf8});
        return data instanceof Blob?data:new Blob([Uint8Array.from(atob(data),x=>x.charCodeAt(0))],{type:String(mime.data)});
      }catch{return null}
    },
    async put(v,blob){
      const bytes=new Uint8Array(await blob.arrayBuffer());let binary='';for(const byte of bytes)binary+=String.fromCharCode(byte);
      await fs.writeFile({directory,path:`${path(v)}.mime`,data:blob.type,encoding:utf8,recursive:true});
      await fs.writeFile({directory,path:`${path(v)}.audio`,data:btoa(binary),recursive:true});
      await prefs.set(marker,'1');
    },
    async remove(v){
      if(!(await keys()).includes(v))return;
      await Promise.allSettled(['audio','mime'].map(ext=>fs.deleteFile({directory,path:`${path(v)}.${ext}`})));
    },
  };
}
