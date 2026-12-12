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
const INDEX='reminder-voice-schedule:scope';
const store=()=>createNativeVoiceStore(fs,{get:async k=>prefs.get(k)??null,set:async(k,v)=>{prefs.set(k,v)}},{root:'reminder-voices/scope',directory:'DATA',utf8:'utf8',indexKey:INDEX});
const item=(v:string|null)=>({id:'dose:1',kind:'dose' as const,ref_id:1,title:'t',scheduled_at:'x',voice_url:v&&`/api/reminder-voices/dose/1?v=${v}`,voice_version:v});
// What ReminderVoiceCache.kt leaves behind: files + Android org.json's index (escapes "/"), no JS marker.
function nativeDownloaded(v:string,body='native'){
  dirs.add('reminder-voices/scope');files.set(`reminder-voices/scope/${v}.audio`,btoa(body));files.set(`reminder-voices/scope/${v}.mime`,'audio/webm');
  prefs.set(INDEX,JSON.stringify([item(v)]).replaceAll('/','\\/'));
}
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

  it('finds a recording the native app downloaded (no JS marker) instead of downloading it again',async()=>{
    nativeDownloaded(V1);
    const download=vi.fn(async()=>new Blob(['web']));
    const cache=new ReminderVoiceCache(store(),download);
    expect(await store().keys()).toEqual([V1]);
    await cache.sync([item(V1)]);
    expect(download).not.toHaveBeenCalled();
    expect(await (await cache.get(V1))?.text()).toBe('native');
    expect(await anyRejected()).toBe(false);
  });

  it('can replace and delete a native-downloaded recording',async()=>{
    nativeDownloaded(V1);
    const cache=new ReminderVoiceCache(store(),async()=>new Blob(['two'],{type:'audio/webm'}));
    await cache.sync([item(V2)]);
    expect(await cache.get(V1)).toBeNull();
    expect(await (await cache.get(V2))?.text()).toBe('two');
    await cache.sync([]);
    expect([...files.keys()]).toEqual([]);
    expect(await anyRejected()).toBe(false);
  });

  it('an index with no recordings never lists the folder',async()=>{
    prefs.set(INDEX,JSON.stringify([item(null)]));
    const s=store();
    expect(await s.keys()).toEqual([]);expect(await s.get(V1)).toBeNull();
    expect(fs.readdir).not.toHaveBeenCalled();
  });

  it('a stale index (every download failed, folder missing) costs one caught readdir until the index changes',async()=>{
    prefs.set(INDEX,JSON.stringify([item(V1)]));
    const s=store();
    expect(await s.keys()).toEqual([]);
    expect(await s.get(V1)).toBeNull();
    await s.remove(V1);
    expect(fs.readdir).toHaveBeenCalledTimes(1);
    expect(fs.readFile).not.toHaveBeenCalled();
    nativeDownloaded(V2);                                            // native retried and succeeded
    expect(await s.keys()).toEqual([V2]);
    expect(fs.readdir).toHaveBeenCalledTimes(2);
  });

  it('ignores a malformed index',async()=>{
    for(const raw of ['not json','{}','[{"voice_url":"/a","voice_version":"../../x"}]']){prefs.set(INDEX,raw);expect(await store().keys()).toEqual([])}
    expect(fs.readdir).not.toHaveBeenCalled();
  });

  it('still rejects malformed versions before touching the disk',async()=>{
    await expect(store().put('../../x',new Blob(['x']))).rejects.toThrow('Invalid version');
    expect(fs.writeFile).not.toHaveBeenCalled();
  });
});
