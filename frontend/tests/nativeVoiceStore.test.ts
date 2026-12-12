import {beforeEach,describe,expect,it,vi} from 'vitest';
import {createNativeVoiceStore,type VoiceFs} from '../src/platform/nativeVoiceStore';
import {ReminderVoiceCache} from '../src/platform/reminderVoiceCache';

const V1='0123456789abcdef',V2='fedcba9876543210';
// A fake Directory.Data that rejects like the Android plugin does for anything missing.
// Like Android: writeFile(recursive) creates the folder, and it stays after its last file is deleted.
let files:Map<string,string>,dirs:Set<string>,prefs:Map<string,string>,fs:VoiceFs&{[k:string]:any};
const dirExists=(dir:string)=>dirs.has(dir);
beforeEach(()=>{
  files=new Map();dirs=new Set();prefs=new Map();
  fs={
    readdir:vi.fn(async({path})=>{if(!dirExists(path))throw new Error(`'readdir' failed because file at '${path}' does not exist.`);return {files:[...files.keys()].filter(p=>p.startsWith(path+'/')).map(p=>({name:p.slice(path.length+1)}))}}),
    readFile:vi.fn(async({path})=>{if(!files.has(path))throw new Error(`'readFile' failed because file at '${path}' does not exist.`);return {data:files.get(path)!}}),
    writeFile:vi.fn(async({path,data})=>{dirs.add(path.slice(0,path.lastIndexOf('/')));files.set(path,data)}),
    deleteFile:vi.fn(async({path})=>{if(!files.delete(path))throw new Error('does not exist')}),
  };
});
const store=()=>createNativeVoiceStore(fs,{get:async k=>prefs.get(k)??null,set:async(k,v)=>{prefs.set(k,v)}},{root:'reminder-voices/scope',directory:'DATA',utf8:'utf8'});
const anyRejected=async()=>{for(const f of Object.values(fs))for(const r of (f as any).mock.results)if(r.type==='return'&&await Promise.resolve(r.value).then(()=>false,()=>true))return true;return false};

describe('native reminder voice store',()=>{
  it('never calls readdir or readFile before anything was saved (fresh install, nothing recorded)',async()=>{
    const s=store();
    expect(await s.keys()).toEqual([]);
    expect(await s.get(V1)).toBeNull();
    await s.remove(V1);
    expect(fs.readdir).not.toHaveBeenCalled();
    expect(fs.readFile).not.toHaveBeenCalled();
    expect(fs.deleteFile).not.toHaveBeenCalled();
  });

  it('a whole sync on a fresh install with no recordings makes no failing native call',async()=>{
    const cache=new ReminderVoiceCache(store(),async()=>new Blob(['x']));
    await cache.sync([{id:'dose:1',kind:'dose',ref_id:1,title:'t',scheduled_at:'x',voice_url:null,voice_version:null}]);
    expect(fs.readdir).not.toHaveBeenCalled();
    expect(await anyRejected()).toBe(false);
  });

  it('first download, replace and delete only ever touch files that exist',async()=>{
    let body='one';
    const cache=new ReminderVoiceCache(store(),async()=>new Blob([body],{type:'audio/webm'}));
    const item=(v:string)=>({id:'dose:1',kind:'dose' as const,ref_id:1,title:'t',scheduled_at:'x',voice_url:`/a?v=${v}`,voice_version:v});
    await cache.sync([item(V1)]);
    expect(await (await cache.get(V1))?.text()).toBe('one');
    body='two';await cache.sync([item(V2)]);                       // replace
    expect(await cache.get(V1)).toBeNull();
    expect(await (await cache.get(V2))?.text()).toBe('two');
    await cache.sync([]);                                           // delete
    expect(await cache.get(V2)).toBeNull();
    expect([...files.keys()]).toEqual([]);
    expect(await anyRejected()).toBe(false);
  });

  it('keeps working if the folder vanished underneath it',async()=>{
    prefs.set('reminder-voices-dir:reminder-voices/scope','1');      // marker set, folder gone
    const s=store();
    expect(await s.keys()).toEqual([]);
    expect(await s.get(V1)).toBeNull();
  });

  it('still rejects malformed versions before touching the disk',async()=>{
    await expect(store().put('../../x',new Blob(['x']))).rejects.toThrow('Invalid version');
    expect(fs.writeFile).not.toHaveBeenCalled();
  });
});
