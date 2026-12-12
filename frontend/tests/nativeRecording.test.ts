import {beforeEach,describe,expect,it,vi} from 'vitest';
const fs=vi.hoisted(()=>({readdir:vi.fn(),deleteFile:vi.fn(),readFile:vi.fn()}));
const rec=vi.hoisted(()=>({checkPermissions:vi.fn(),startRecording:vi.fn(),stopRecording:vi.fn(),cancelRecording:vi.fn()}));
const prefs=vi.hoisted(()=>new Map<string,string>());
vi.mock('@capacitor/filesystem',()=>({Filesystem:fs,Directory:{Cache:'CACHE'}}));
vi.mock('@capgo/capacitor-audio-recorder',()=>({CapacitorAudioRecorder:rec}));
vi.mock('../src/platform/storage',()=>({storage:{
  get:vi.fn(async(k:string)=>prefs.get(k)??null),
  set:vi.fn(async(k:string,v:string)=>{prefs.set(k,v)}),
  remove:vi.fn(async(k:string)=>{prefs.delete(k)}),
}}));
import {discardStaleRecordings,recordShortClip,RECORDING_PENDING_KEY} from '../src/platform/nativeRecording';

beforeEach(()=>{
  prefs.clear();vi.clearAllMocks();
  fs.deleteFile.mockResolvedValue(undefined);rec.cancelRecording.mockResolvedValue(undefined);
});

describe('discardStaleRecordings',()=>{
  it('makes no Filesystem call at all on a fresh install, so the plugin never logs an error',async()=>{
    // On Android a missing directory makes readdir reject, and Capacitor logs
    // "Sending plugin error" even though JS catches it. The only way to stay quiet is not to call it.
    fs.readdir.mockRejectedValue(new Error("'readdir' failed because file at '.../capacitor-audio-recorder/' does not exist."));
    await expect(discardStaleRecordings()).resolves.toBeUndefined();
    expect(fs.readdir).not.toHaveBeenCalled();
    expect(fs.deleteFile).not.toHaveBeenCalled();
  });

  it('treats a missing directory as nothing to delete when a recording was interrupted',async()=>{
    prefs.set(RECORDING_PENDING_KEY,'1');
    fs.readdir.mockRejectedValue(new Error('does not exist'));
    await expect(discardStaleRecordings()).resolves.toBeUndefined();
    expect(fs.deleteFile).not.toHaveBeenCalled();
    expect(prefs.has(RECORDING_PENDING_KEY)).toBe(false); // never retried on later launches
  });

  it('deletes only leftover recorder clips after an interrupted recording, then clears the marker',async()=>{
    prefs.set(RECORDING_PENDING_KEY,'1');
    fs.readdir.mockResolvedValue({files:[{name:'recording-1.m4a'},{name:'recording-2.aac'},{name:'other.txt'},{name:'recording-3.wav'}]});
    await discardStaleRecordings();
    expect(fs.readdir).toHaveBeenCalledWith({directory:'CACHE',path:'capacitor-audio-recorder'});
    expect(fs.deleteFile.mock.calls.map(c=>c[0].path)).toEqual(['capacitor-audio-recorder/recording-1.m4a','capacitor-audio-recorder/recording-2.aac']);
    expect(prefs.has(RECORDING_PENDING_KEY)).toBe(false);
  });
});

describe('recordShortClip marker',()=>{
  it('is set before the recorder can create its directory and cleared after a normal recording',async()=>{
    rec.checkPermissions.mockResolvedValue({recordAudio:'granted'});
    rec.startRecording.mockImplementation(async()=>{expect(prefs.get(RECORDING_PENDING_KEY)).toBe('1')});
    rec.stopRecording.mockResolvedValue({uri:'file:///cache/capacitor-audio-recorder/recording-9.m4a'});
    fs.readFile.mockResolvedValue({data:new Blob(['clip'])});
    const blob=await recordShortClip(10);
    expect(await blob.text()).toBe('clip');
    expect(rec.startRecording).toHaveBeenCalledTimes(1);
    expect(prefs.has(RECORDING_PENDING_KEY)).toBe(false);
  });

  it('is cleared when recording fails too',async()=>{
    rec.checkPermissions.mockResolvedValue({recordAudio:'granted'});
    rec.startRecording.mockRejectedValue(new Error('mic busy'));
    await expect(recordShortClip(10)).rejects.toThrow('mic busy');
    expect(prefs.has(RECORDING_PENDING_KEY)).toBe(false);
  });
});
