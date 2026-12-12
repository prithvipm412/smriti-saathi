import AxeBuilder from '@axe-core/playwright';
import {test,expect} from './fixtures';
const base={severity:'critical',status:'open',created_at:new Date().toISOString(),ack_at:null,handled_at:null,steps:[{step:'distress_detected',executed_at:new Date().toISOString()}],source_ref:{type:'utterance',id:null},next_actions:[]};
const fall={...base,id:91,kind:'distress',distress_source:'fall',reason:'Mummy may have fallen and did not respond.',reason_hi:'Mummy shayad gir gaye aur jawab nahi diya.'};
const voice={...base,id:92,kind:'distress',distress_source:'voice',reason:'Mummy may need help: said "bachao".',reason_hi:'Mummy ko madad ki zarurat ho sakti hai: "bachao" kaha.'};
test('fall alerts show "Possible fall / गिरने की आशंका"; voice SOS does not',async({page,h})=>{
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.goto('/caregiver');await expect(page.getByRole('button',{name:'Today',exact:true})).toBeVisible();
  await expect.poll(()=>page.evaluate(()=>(window as any).__streamUrls.length)).toBeGreaterThan(0);
  await page.evaluate(([a,b])=>{(window as any).__emit('alert',a);(window as any).__emit('alert',b)},[fall,voice]);
  const fallCard=page.locator('article.alert-card',{hasText:'may have fallen'});
  const voiceCard=page.locator('article.alert-card',{hasText:'bachao'});
  await expect(fallCard).toContainText('Possible fall / गिरने की आशंका');
  await expect(fallCard.locator('[lang="hi"]')).toHaveText('गिरने की आशंका');
  await expect(voiceCard).toBeVisible();await expect(voiceCard).not.toContainText('Possible fall');
  await page.waitForTimeout(400);
  const result=await new AxeBuilder({page}).include('article.alert-card').analyze();
  expect(result.violations.filter(v=>v.impact==='serious'||v.impact==='critical').map(v=>v.id)).toEqual([]);
  await page.getByRole('button',{name:'Alerts',exact:true}).click();
  await expect(page.locator('.alert-list-row',{hasText:'may have fallen'})).toContainText('Possible fall / गिरने की आशंका');
  // The label sits at the start of the alert's title, not floated off with the "critical · open" status.
  const row=page.locator('.alert-list-row',{hasText:'may have fallen'});
  const [title,label]=await Promise.all([row.locator('strong').boundingBox(),row.locator('.alert-label').boundingBox()]);
  expect(Math.abs(label!.x-title!.x)).toBeLessThan(4);
  await expect(page.locator('.alert-list-row',{hasText:'bachao'})).not.toContainText('Possible fall');
});
