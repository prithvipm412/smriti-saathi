import {beforeEach,expect,test,vi} from 'vitest';
const f=vi.hoisted(()=>({get:vi.fn(),post:vi.fn(),record:vi.fn(),cancel:vi.fn(),register:vi.fn(),addListener:vi.fn(),checkPermissions:vi.fn()}));
vi.mock('@capacitor/core',()=>({Capacitor:{isNativePlatform:()=>true}}));
vi.mock('@capacitor/push-notifications',()=>({PushNotifications:f}));
vi.mock('../src/lib/connection',()=>({connection:()=>({deviceToken:'dt_test',role:'family'})}));
vi.mock('../src/lib/api',()=>({api:f,ApiError:class extends Error{constructor(public status:number){super()}}}));
vi.mock('../src/platform/nativeRecording',()=>({recordShortClip:f.record,cancelRecording:f.cancel}));
beforeEach(()=>{vi.resetModules();vi.resetAllMocks();vi.stubGlobal('window',{addEventListener:vi.fn()});vi.stubEnv('VITE_FIREBASE_CONFIGURED','true');f.checkPermissions.mockResolvedValue({receive:'granted'})});
test('push skips silently without Firebase build configuration',async()=>{
 vi.stubEnv('VITE_FIREBASE_CONFIGURED','false');const {registerPush}=await import('../src/platform/push');await registerPush();expect(f.get).not.toHaveBeenCalled();expect(f.register).not.toHaveBeenCalled();
});
test('push registers once when available even with concurrent calls',async()=>{
 f.get.mockResolvedValue({push:{configured:true}});const {registerPush}=await import('../src/platform/push');await Promise.all([registerPush(),registerPush()]);expect(f.register).toHaveBeenCalledTimes(1);expect(f.addListener).toHaveBeenCalledTimes(2);
});
test('uncertain speech records and uploads when server STT is available',async()=>{
 f.get.mockResolvedValue({stt:{configured:true}});f.record.mockResolvedValue(new Blob(['audio'],{type:'audio/mp4'}));f.post.mockResolvedValue({alternatives:[{text:'theek',confidence:.9}]});
 const {improveRecognition}=await import('../src/platform/serverSpeech');const result=await improveRecognition([{text:'uncertain',confidence:.1}],vi.fn());expect(f.record).toHaveBeenCalledOnce();expect(f.post).toHaveBeenCalledWith('/stt',expect.any(FormData));expect(result[0].confidence).toBe(.9);
});
test('unconfigured STT leaves native alternatives intact without recording',async()=>{
 f.get.mockResolvedValue({stt:{configured:false}});const {improveRecognition}=await import('../src/platform/serverSpeech');const items=[{text:'uncertain',confidence:.1}];expect(await improveRecognition(items,vi.fn())).toBe(items);expect(f.record).not.toHaveBeenCalled();
});
test('STT 404 disables subsequent recording attempts',async()=>{
 f.get.mockResolvedValue({stt:{configured:true}});f.record.mockResolvedValue(new Blob(['audio']));const {ApiError}=await import('../src/lib/api');f.post.mockRejectedValue(new ApiError(404));const {improveRecognition}=await import('../src/platform/serverSpeech');const items=[{text:'uncertain',confidence:.1}];await improveRecognition(items,vi.fn());await improveRecognition(items,vi.fn());expect(f.record).toHaveBeenCalledTimes(1);
});
