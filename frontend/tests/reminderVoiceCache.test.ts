import {describe,it,expect,vi} from 'vitest';
import {ReminderVoiceCache,playReminderVoice,type VoiceStore} from '../src/platform/reminderVoiceCache';
import type {ScheduleItem} from '../src/platform/types';
const item=(version:string):ScheduleItem=>({id:'dose:42',kind:'dose',ref_id:42,title:'Medicine',scheduled_at:'2026-12-12',voice_version:version,voice_url:`/audio?v=${version}`});
function setup(){const files=new Map<string,Blob>();const store:VoiceStore={get:async v=>files.get(v)||null,put:async(v,b)=>{files.set(v,b)},keys:async()=>[...files.keys()],remove:async v=>{files.delete(v)}};const download=vi.fn(async()=>new Blob(['voice']));return {files,download,cache:new ReminderVoiceCache(store,download)}}
describe('reminder voice cache',()=>{
  it('downloads once per version and reads it offline without a network call',async()=>{const {cache,download}=setup();await cache.sync([item('v1'),{...item('v1'),id:'dose:43'}]);await cache.sync([item('v1')]);download.mockRejectedValue(new Error('offline'));expect(await (await cache.get('v1'))?.text()).toBe('voice');expect(download).toHaveBeenCalledTimes(1)});
  it('downloads replacement versions and prunes deleted/unreferenced recordings',async()=>{const {cache,files,download}=setup();await cache.sync([item('v1')]);await cache.sync([item('v2')]);expect([...files.keys()]).toEqual(['v2']);expect(download).toHaveBeenCalledTimes(2);await cache.sync([]);expect(files.size).toBe(0)});
  it('does not use the old recording when the new download fails',async()=>{const {cache,download}=setup();await cache.sync([item('v1')]);download.mockRejectedValue(new Error('offline'));await cache.sync([item('v2')]);expect(await cache.get('v2')).toBeNull();expect(await cache.get('v1')).toBeNull()});
  it('serializes updates so a slow old fetch cannot resurrect a deleted recording',async()=>{const {cache,files,download}=setup();let release!:()=>void;download.mockImplementationOnce(()=>new Promise(r=>{release=()=>r(new Blob(['old']))}));const first=cache.sync([item('v1')]);await vi.waitFor(()=>expect(download).toHaveBeenCalled());const second=cache.sync([]);release();await Promise.all([first,second]);expect(files.size).toBe(0)});
});
describe('family playback selection',()=>{
  it('prefers family audio and falls back silently on error or missing cache',async()=>{const play=vi.fn(async()=>{}),builtin=vi.fn(async()=>{});await playReminderVoice(new Blob(['voice']),play,builtin,()=>true);expect(builtin).not.toHaveBeenCalled();play.mockRejectedValue(new Error('decode'));await playReminderVoice(new Blob(),play,builtin,()=>true);await playReminderVoice(null,play,builtin,()=>true);expect(builtin).toHaveBeenCalledTimes(2)});
  it('never starts a fallback after cancellation',async()=>{let active=true;const builtin=vi.fn(async()=>{});await playReminderVoice(new Blob(),async()=>{active=false;throw new Error('stopped')},builtin,()=>active);expect(builtin).not.toHaveBeenCalled()});
});
