import AxeBuilder from '@axe-core/playwright';
import type {Page} from '@playwright/test';
import {test,expect,ready,replyQueue} from './fixtures';
async function audit(page:Page){
  // Scan settled colors after the short opacity entrance animation.
  await page.waitForTimeout(400);
  // Keep all rules enabled, including color-contrast; never exclude page regions.
  const result=await new AxeBuilder({page}).analyze();
  expect(result.violations.filter(v=>v.impact==='serious'||v.impact==='critical')
    .map(v=>({id:v.id,nodes:v.nodes.map(n=>({target:n.target,summary:n.failureSummary}))}))).toEqual([]);
}
for(const route of ['/','/elder','/elder/game','/caregiver/report','/caregiver/consent','/demo','/setup'])test(`axe route ${route}`,async({page,h})=>{await page.emulateMedia({reducedMotion:'reduce'});await page.goto(route);await expect(page.locator('main')).toBeVisible();await audit(page)});
for(const tab of ['Today','This week','Alerts','Messages','Settings','Audit log'])test(`axe caregiver ${tab}`,async({page,h})=>{await page.goto('/caregiver');await page.getByRole('button',{name:tab,exact:true}).click();await expect(page.getByText('Loading…',{exact:true})).toHaveCount(0);await audit(page)});
test('axe conversation and microphone fallback',async({page,h})=>{await ready(page);await replyQueue(page,[null,null]);await page.getByRole('button',{name:'Baat karein'}).click();await expect(page.getByRole('button',{name:'Haan',exact:true})).toBeVisible();await audit(page)});
test('axe unreachable server error',async({page,h})=>{await page.route('**/api/health',r=>r.abort());await page.goto('/caregiver');await expect(page.getByRole('alert')).toBeVisible();await audit(page)});
test('axe setup server, pairing error and permissions',async({page,h})=>{await page.goto('/setup');await page.getByRole('button',{name:/Elder device/}).click();await audit(page);await page.getByRole('button',{name:'Connect',exact:true}).click();await audit(page);await page.route('**/api/pair/claim',r=>r.fulfill({status:410,contentType:'application/json',body:'{"detail":"expired"}'}));await page.getByLabel('Pairing code').fill('123456');await page.getByRole('button',{name:'Pair device'}).click();await expect(page.getByRole('alert')).toBeVisible();await audit(page);await page.unroute('**/api/pair/claim');await page.getByRole('button',{name:'Pair device'}).click();await expect(page.getByRole('heading',{name:/Allow care reminders/})).toBeVisible();await audit(page)});

test('axe session expired',async({page,h})=>{
  h.mode='home';h.unauthorized=true;
  await page.addInitScript(()=>{for(const [key,value] of Object.entries({'server-url':location.origin,'device-token':'dt_elder',role:'elder',onboarded:'true'}))localStorage.setItem(`CapacitorStorage.${key}`,value)});
  await page.goto('/elder');await expect(page.getByRole('heading',{name:'Let’s get connected'})).toBeVisible();await audit(page);
});
test('axe reminder permissions warning',async({page,h})=>{
  await ready(page);await page.evaluate(()=>window.dispatchEvent(new Event('smriti:error')));
  await expect(page.getByRole('alert')).toContainText('Reminders need attention');await audit(page);
});
test('axe crash recovery',async({page,h})=>{
  await page.route('**/api/today',r=>r.fulfill({contentType:'application/json',body:'{"doses":null}'}));
  await page.goto('/caregiver');await expect(page.getByRole('heading',{name:'Let’s try again'})).toBeVisible();await audit(page);
});
test('axe family login, registration and home setup',async({page,h})=>{
  h.mode='home';await page.goto('/setup');await page.getByRole('button',{name:/Family member/}).click();await page.getByRole('button',{name:'Connect',exact:true}).click();await audit(page);
  await page.getByRole('button',{name:'First time? Register'}).click();await audit(page);
  await page.getByLabel('Your name').fill('Rohan');await page.getByLabel('Email',{exact:true}).fill('family@example.com');await page.getByLabel('Password',{exact:true}).fill('a-test-password-123');await page.getByRole('button',{name:'Create account',exact:true}).click();
  await expect(page.getByLabel(/Elder name/)).toBeVisible();await audit(page);
});
for(const failure of ['permission denied','unavailable'])test(`axe speech ${failure}`,async({page,h})=>{
  await ready(page);
  await page.evaluate(failure=>{
    const speech=(window as any).__SMRITI_PLATFORM__.speech;
    if(failure==='unavailable')speech.supported=()=>false;
    else speech.listen=async()=>{throw new Error('not-allowed')};
  },failure);
  await page.getByRole('button',{name:'Baat karein'}).click();
  await expect(page.getByRole('button',{name:'Haan',exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:'Nahi',exact:true})).toBeVisible();
  if(failure==='permission denied')await expect(page.getByRole('alert')).toContainText('enable Microphone');
  else await expect(page.getByText(/Speech recognition unavailable/)).toBeVisible();
  await audit(page);
});
