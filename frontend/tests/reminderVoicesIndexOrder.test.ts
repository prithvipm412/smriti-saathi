import {describe,expect,it,vi} from 'vitest';
// syncReminderVoices must write the shared schedule index only after its downloads have run, like
// the native ReminderVoiceCache does: nativeVoiceStore treats "index lists a recording" as
// "its folder exists".
const events:string[]=[];
const storage=new Map<string,string>();
vi.mock('../src/platform/index',()=>({platform:{native:true,storage:{
  get:async(k:string)=>storage.get(k)??null,
  set:async(k:string,v:string)=>{events.push(`set ${k.split(':')[0]}`);storage.set(k,v)},
}}}));
vi.mock('../src/lib/offline',()=>({queueScope:()=>'scope'}));
vi.mock('../src/lib/connection',()=>({connection:()=>({serverUrl:'https://localhost:3000',deviceToken:'dt'}),mediaBlob:async()=>{events.push('download');return new Blob(['x'])}}));
vi.mock('@capacitor/filesystem',()=>({Directory:{Data:'DATA'},Encoding:{UTF8:'utf8'},Filesystem:{
  readdir:async()=>{events.push('readdir');throw new Error('does not exist')},
  readFile:async()=>{events.push('readFile');throw new Error('does not exist')},
  writeFile:async()=>{events.push('writeFile')},
  deleteFile:async()=>{events.push('deleteFile')},
}}));

describe('syncReminderVoices',()=>{
  it('writes the index after downloading, and a fresh install lists no missing folder',async()=>{
    const {syncReminderVoices}=await import('../src/platform/reminderVoices');
    // The version won't match the downloaded bytes, so the download is rejected: the "all failed" case.
    await syncReminderVoices([{id:'dose:1',kind:'dose',ref_id:1,title:'t',scheduled_at:'x',voice_url:'/api/reminder-voices/dose/1?v=0123456789abcdef',voice_version:'0123456789abcdef'}]);
    expect(events.indexOf('download')).toBeGreaterThanOrEqual(0);
    expect(events.lastIndexOf('set reminder-voice-schedule')).toBeGreaterThan(events.indexOf('download'));
    expect(events).not.toContain('readdir');
    expect(events).not.toContain('readFile');
  });
});
