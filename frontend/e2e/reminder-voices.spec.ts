import {test,expect} from './fixtures';
test('family records Opus, auto-stops, previews, saves, re-records and deletes',async({page,h})=>{
  let saved=false,uploads=0;
  await page.addInitScript(()=>{
    Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:async()=>({getTracks:()=>[{stop(){}}]})}});
    (window as any).MediaRecorder=class {
      static isTypeSupported(type:string){return type==='audio/webm;codecs=opus'}
      state='inactive';ondataavailable:any;onstop:any;
      constructor(_stream:any,options:any){if(options.mimeType!=='audio/webm;codecs=opus')throw new Error('Wrong mime type')}
      start(){this.state='recording'}stop(){this.state='inactive';this.ondataavailable({data:new Blob(['mock opus audio'],{type:'audio/webm;codecs=opus'})});this.onstop()}
    };
  });
  await page.route('**/api/elders/1/reminder-voices**',async r=>{
    if(r.request().method()==='PUT'){uploads++;expect(r.request().headers()['content-type']).toContain('multipart/form-data');expect(r.request().postData()).toContain('name="audio"');expect(r.request().postData()).toContain('audio/webm');expect(r.request().headers().authorization).toBe('Bearer bt_family');saved=true}
    if(r.request().method()==='DELETE')saved=false;
    await r.fulfill({contentType:'application/json',body:JSON.stringify({voices:saved?[{kind:'medicine',medicine_id:null,voice_url:'/api/reminder-voices/3/audio?v=one',voice_version:'one'}]:[]})});
  });
  await page.goto('/caregiver');await page.getByRole('button',{name:'Settings',exact:true}).click();
  const slot=page.getByRole('group',{name:'All medicines',exact:true});await expect(slot).toBeVisible();
  await page.clock.install();await slot.getByRole('button',{name:'Record your voice / अपनी आवाज़ रिकॉर्ड करें'}).click();
  await expect(slot.getByRole('timer')).toContainText('14.5');await page.clock.fastForward(14500);
  await expect(slot.getByRole('button',{name:'Save voice / सेव करें'})).toBeEnabled();
  await slot.getByRole('button',{name:'Play back / सुनें'}).click();
  await slot.getByRole('button',{name:'Save voice / सेव करें'}).click();await expect(slot).toContainText('Recorded / रिकॉर्ड हो गया');expect(uploads).toBe(1);
  await slot.getByRole('button',{name:'Re-record / फिर रिकॉर्ड करें'}).click();await slot.getByRole('button',{name:'Stop recording / रोकें'}).click();await slot.getByRole('button',{name:'Save voice / सेव करें'}).click();expect(uploads).toBe(2);
  await slot.getByRole('button',{name:'Delete voice / हटाएँ'}).click();await expect(slot).toContainText('No recording yet');
  expect(h.requests.some(r=>r.path==='/auth/login')).toBe(true);
});

test('elder caches versioned audio, plays offline and refreshes on voice_updated',async({page,h})=>{
  const {createHash}=await import('node:crypto');
  let contents='family voice one',downloads=0,deleted=false,offline=false;
  const version=()=>createHash('sha256').update(contents).digest('hex').slice(0,16);
  await page.addInitScript(()=>{(window as any).__familyPlays=0; (window as any).__SMRITI_PLATFORM__.voice.playUrl=async()=>{(window as any).__familyPlays++}});
  await page.route('**/api/schedule?**',r=>offline?r.abort():r.fulfill({contentType:'application/json',body:JSON.stringify({schedule_version:1,items:[{id:'dose:42',kind:'dose',ref_id:42,title:'BP ki dawai',scheduled_at:new Date().toISOString(),voice_url:deleted?null:`/api/reminder-voices/3/audio?v=${version()}`,voice_version:deleted?null:version()}]})}));
  await page.route('**/api/reminder-voices/3/audio?**',async r=>{downloads++;expect(new URL(r.request().url()).searchParams.get('token')).toBe('dt_demo_elder');await r.fulfill({contentType:'audio/webm',body:contents})});
  // The idle "Baat karein" pulse never settles, so Playwright can't click it; the app honours reduced motion.
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.goto('/elder');
  const cached=()=>page.evaluate(async()=>{const names=(await caches.keys()).filter(n=>n.startsWith('smriti-reminder-voices-'));const urls=await Promise.all(names.map(async n=>(await (await caches.open(n)).keys()).map(r=>r.url)));return urls.flat()});
  await expect.poll(cached).toEqual([expect.stringContaining(version())]);expect(downloads).toBe(1);
  offline=true;await page.reload();await page.getByRole('button',{name:'Baat karein'}).click();await expect.poll(()=>page.evaluate(()=>(window as any).__familyPlays)).toBe(1);expect(downloads).toBe(1);
  await page.getByRole('button',{name:'Ruk jaiye'}).click();offline=false;contents='family voice two';
  await page.evaluate(()=>(window as any).__emit('voice_updated',{action:'replaced'}));await expect.poll(cached).toEqual([expect.stringContaining(version())]);expect(downloads).toBe(2);
  deleted=true;await page.evaluate(()=>(window as any).__emit('voice_updated',{action:'deleted'}));await expect.poll(cached).toEqual([]);
  await page.getByRole('button',{name:'Baat karein'}).click();await expect.poll(()=>page.evaluate(()=>(window as any).__voiceLines.length)).toBeGreaterThan(0);expect(await page.evaluate(()=>(window as any).__familyPlays)).toBe(1);
});

for(const [code,message] of [[413,'Recording is too big'],[422,'Recording is too long or empty'],[415,'This audio format is not supported']] as const)test(`friendly voice upload error ${code}`,async({page,h})=>{
  await page.addInitScript(()=>{
    Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:async()=>({getTracks:()=>[{stop(){}}]})}});
    (window as any).MediaRecorder=class {static isTypeSupported(){return true}state='inactive';ondataavailable:any;onstop:any;start(){this.state='recording'}stop(){this.state='inactive';this.ondataavailable({data:new Blob(['opus'])});this.onstop()}};
  });
  await page.route('**/api/elders/1/reminder-voices**',r=>r.fulfill({status:r.request().method()==='PUT'?code:200,contentType:'application/json',body:JSON.stringify({voices:[],detail:'rejected'})}));
  await page.goto('/caregiver');await page.getByRole('button',{name:'Settings',exact:true}).click();const slot=page.getByRole('group',{name:'All medicines',exact:true});
  await slot.getByRole('button',{name:'Record your voice / अपनी आवाज़ रिकॉर्ड करें'}).click();await slot.getByRole('button',{name:'Stop recording / रोकें'}).click();await slot.getByRole('button',{name:'Save voice / सेव करें'}).click();
  await expect(page.getByRole('alert')).toContainText(message);await expect(slot.getByRole('button',{name:'Save voice / सेव करें'})).toBeEnabled();
});
test('microphone denial offers Hindi and English recovery',async({page,h})=>{
  await page.addInitScript(()=>Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:async()=>{throw new DOMException('Denied','NotAllowedError')}}}));
  await page.goto('/caregiver');await page.getByRole('button',{name:'Settings',exact:true}).click();await page.getByRole('group',{name:'All medicines',exact:true}).getByRole('button',{name:'Record your voice / अपनी आवाज़ रिकॉर्ड करें'}).click();
  await expect(page.getByRole('alert')).toContainText('Allow Microphone');await expect(page.getByRole('alert')).toContainText('माइक की अनुमति दें');
});
