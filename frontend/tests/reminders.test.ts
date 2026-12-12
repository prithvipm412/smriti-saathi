import {beforeEach,afterEach,expect,test,vi} from 'vitest';
const f=vi.hoisted(()=>({schedule:vi.fn(),cancel:vi.fn(),submitAnswer:vi.fn(),set:vi.fn(),remove:vi.fn()}));
vi.mock('@capacitor/local-notifications',()=>({LocalNotifications:f}));
vi.mock('../src/lib/api',()=>({submitAnswer:f.submitAnswer}));
vi.mock('../src/platform/storage',()=>({storage:f,readStored:vi.fn()}));
import {handleNotificationAction} from '../src/platform/nativeReminders';
const item={id:'dose:42',kind:'dose',ref_id:42,title:'Medicine',scheduled_at:'2026-12-12T10:00:00Z'};
beforeEach(()=>{vi.clearAllMocks();vi.useFakeTimers();vi.setSystemTime(new Date('2026-12-12T10:00:00Z'))});
afterEach(()=>vi.useRealTimers());
test('snooze posts snoozed and reschedules the same ID ten minutes later',async()=>{
 await handleNotificationAction({actionId:'snooze',notification:{extra:{smriti:true,item}}});
 expect(f.submitAnswer).toHaveBeenCalledWith(expect.objectContaining({state:'snoozed',value:null,ref_id:42,idempotency_key:expect.stringMatching(/^[0-9a-f-]{36}$/)}));
 expect(f.schedule).toHaveBeenCalledWith({notifications:[expect.objectContaining({id:84,channelId:'smriti_reminders',sound:'reminder_voice',schedule:{at:new Date('2026-12-12T10:10:00Z'),allowWhileIdle:true}})]});
});
test('confirm posts confirmed and cancels the same ID',async()=>{
 await handleNotificationAction({actionId:'confirm',notification:{extra:{smriti:true,item}}});
 expect(f.submitAnswer).toHaveBeenCalledWith(expect.objectContaining({state:'confirmed',value:'yes',ref_id:42,idempotency_key:expect.stringMatching(/^[0-9a-f-]{36}$/)}));
 expect(f.cancel).toHaveBeenCalledWith({notifications:[{id:84}]});expect(f.schedule).not.toHaveBeenCalled();
});
