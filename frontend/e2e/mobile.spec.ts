import {test,expect} from './fixtures';
async function seedDevice(page:import('@playwright/test').Page,role='family'){
  await page.addInitScript(role=>{for(const [key,value] of Object.entries({'server-url':'http://127.0.0.1:4173','device-token':`dt_${role}`,'caregiver-token':'bt_family',role,onboarded:'true'}))localStorage.setItem(`CapacitorStorage.${key}`,value)},role);
}
test('all caregiver tabs fit a 360px phone and summary is visible',async({page,h})=>{
  await page.setViewportSize({width:360,height:800});await page.emulateMedia({reducedMotion:'reduce'});await page.goto('/caregiver');
  await expect(page.getByRole('region',{name:'Daily family summary'})).toBeVisible();
  for(const tab of ['Today','This week','Alerts','Messages','Settings','Audit log']){
    await page.getByRole('button',{name:tab,exact:true}).click();await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  }
  await page.goto('/caregiver/report');await expect(page.getByRole('heading',{name:'Doctor summary',exact:true})).toBeVisible();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.screenshot({path:'test-results/mobile-report.png',fullPage:true});
});
test('home server hides every demo control and uses device token in API and SSE',async({page,h})=>{
  h.mode='home';await seedDevice(page);await page.goto('/caregiver');await expect(page.getByRole('button',{name:'Settings',exact:true})).toBeVisible();await page.getByRole('button',{name:'Settings',exact:true}).click();await expect(page.getByRole('heading',{name:'Settings',exact:true})).toBeVisible();await expect(page.getByText('60× demo clock')).toHaveCount(0);await expect(page.getByRole('button',{name:'Demo',exact:true})).toHaveCount(0);
  expect(h.requests.find(r=>r.path==='/today')?.headers.authorization).toBe('Bearer dt_family');
  expect(await page.evaluate(()=>(window as any).__streamUrls.some((url:string)=>url.includes('role=family')&&url.includes('token=dt_family')))).toBe(true);
  await page.goto('/demo');await expect(page.getByText('Demo controls are only available on a demo server.')).toBeVisible();
});
test('elder pairing saves the server/token and explains permissions',async({page,h})=>{
  await page.goto('/setup');await page.getByRole('button',{name:/Elder device/}).click();await page.getByLabel('Server URL').fill('http://127.0.0.1:4173');await page.getByRole('button',{name:'Connect',exact:true}).click();await page.getByLabel('Pairing code').fill('483920');await page.getByRole('button',{name:'Pair device',exact:true}).click();await expect(page.getByRole('heading',{name:/Allow care reminders/})).toBeVisible();
  expect(await page.evaluate(()=>localStorage.getItem('CapacitorStorage.device-token'))).toBe('dt_elder');
  expect(h.requests.find(r=>r.path==='/pair/claim')?.headers.authorization).toBeUndefined();
});
test('family registration and home wizard retain a draft when the setup endpoint is missing',async({page,h})=>{
  h.mode='home';h.setupMissing=true;await page.goto('/setup');await page.getByRole('button',{name:/Family member/}).click();await page.getByLabel('Server URL').fill('http://127.0.0.1:4173');await page.getByRole('button',{name:'Connect',exact:true}).click();await page.getByRole('button',{name:'First time? Register'}).click();await page.getByLabel('Your name').fill('Rohan');await page.getByLabel('Email',{exact:true}).fill('family@example.com');await page.getByLabel('Password',{exact:true}).fill('a-test-password-123');await page.getByRole('button',{name:'Create account',exact:true}).click();
  await page.getByLabel(/Elder name/).fill('Shanti');await page.getByLabel('Primary contact name',{exact:true}).fill('Rohan');await page.getByLabel('Primary contact phone',{exact:true}).fill('+919000000001');await page.getByLabel(/Medicines and times/).fill('BP medicine | 09:00,21:00');await page.getByRole('checkbox').check();await page.getByRole('button',{name:'Save care plan'}).click();
  await expect(page.getByRole('alert')).toContainText('Your draft is saved');expect(h.setupBodies).toHaveLength(1);expect(await page.evaluate(()=>localStorage.getItem('CapacitorStorage.home-setup-draft'))).toContain('Shanti');
  h.setupMissing=false;await page.getByRole('button',{name:'Save care plan'}).click();await expect(page.getByText('483920',{exact:true})).toBeVisible();expect(h.requests.find(r=>r.path==='/setup')?.headers.authorization).toBe('Bearer bt_family');expect(h.requests.find(r=>r.path==='/setup')?.headers['x-device-token']).toBe('dt_family');
});
test('revoked device credentials return to pairing and are removed',async({page,h})=>{
  h.mode='home';h.unauthorized=true;await seedDevice(page,'elder');await page.goto('/elder');await expect(page.getByRole('heading',{name:'Let’s get connected'})).toBeVisible();expect(await page.evaluate(()=>localStorage.getItem('CapacitorStorage.device-token'))).toBeNull();
});
test('elder screen fits 360px with reachable large fallback and pause controls',async({page,h})=>{
  await page.setViewportSize({width:360,height:800});await page.emulateMedia({reducedMotion:'reduce'});await page.goto('/elder');await page.getByRole('button',{name:'Baat karein'}).click();await expect(page.getByRole('button',{name:'Haan',exact:true})).toBeVisible();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);const box=await page.getByRole('button',{name:'Haan',exact:true}).boundingBox();expect(box!.height).toBeGreaterThanOrEqual(60);await page.screenshot({path:'test-results/mobile-elder.png',fullPage:true});await page.getByRole('button',{name:'Pause',exact:true}).click();await expect(page.getByText('Ruki hui hoon')).toBeVisible();
});
test('blocked SSE updates dashboard through polling within fifteen seconds',async({page,h})=>{
 await page.route('**/api/stream?**',route=>route.abort());
 await page.clock.install();await page.goto('/caregiver?real-stream');await expect(page.getByText('0/1 done')).toBeVisible();
 h.answers.push({idempotency_key:'remote',prompt:'dose',ref_id:42,state:'confirmed',value:'yes'});
 await page.clock.runFor(15500);await expect(page.getByText('1/1 done')).toBeVisible();
 const count=h.requests.filter(r=>r.path==='/today').length;
 await page.clock.runFor(3000);await expect.poll(()=>h.requests.filter(r=>r.path==='/today').length).toBeGreaterThan(count);
});
test('daily summary refreshes when the server announces a new summary',async({page,h})=>{
 await page.goto('/caregiver');await expect(page.getByText('Today: one medicine confirmed.')).toBeVisible();const count=h.requests.filter(r=>r.path==='/summary/today').length;await page.evaluate(()=>(window as any).__emit('daily_summary',{}));await expect.poll(()=>h.requests.filter(r=>r.path==='/summary/today').length).toBeGreaterThan(count);
});
test('unreachable server shows bilingual recovery, URL and retry',async({page,h})=>{
 await page.route('**/api/health',route=>route.abort());await page.goto('/caregiver');const alert=page.getByRole('alert');await expect(alert).toContainText('Cannot reach the server');await expect(alert).toContainText('सर्वर');await expect(alert).toContainText('127.0.0.1:4173');await expect(alert.getByRole('button',{name:/Retry/})).toBeVisible();
});
test('expired pairing code explains how to recover',async({page,h})=>{
 await page.route('**/api/pair/claim',route=>route.fulfill({status:410,contentType:'application/json',body:JSON.stringify({detail:'code expired'})}));await page.goto('/setup');await page.getByRole('button',{name:/Elder device/}).click();await page.getByRole('button',{name:'Connect',exact:true}).click();await page.getByLabel('Pairing code').fill('123456');await page.getByRole('button',{name:'Pair device',exact:true}).click();await expect(page.getByRole('alert')).toContainText('Ask family for a new code');await expect(page.getByRole('alert')).toContainText('नया कोड');
});
