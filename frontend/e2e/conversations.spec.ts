import {test,expect,ready,replyQueue,trigger} from './fixtures';
test('confirms a clear zero-confidence alternative and preserves all alternatives',async({page,h})=>{
  await ready(page);await replyQueue(page,[[{text:'hmm',confidence:.3},{text:'haan',confidence:0}]]);await page.getByRole('button',{name:'Baat karein'}).click();
  await expect.poll(()=>h.answers.filter(a=>a.state==='confirmed').length).toBe(1);
  expect(h.interpreted[0].alternatives).toHaveLength(2);await expect(page.getByRole('button',{name:'Baat karein'})).toBeEnabled();
  expect(await page.evaluate(()=>(window as any).__overlap)).toBe(false);
});
test('silence reprompts once then submits no_response for server escalation',async({page,h})=>{
  await page.clock.install();await ready(page);await replyQueue(page,[null,null]);await page.getByRole('button',{name:'Baat karein'}).click();await expect(page.getByRole('button',{name:'Haan',exact:true})).toBeVisible();
  expect(await page.evaluate(()=>(window as any).__listenCalls)).toBe(2);
  await page.clock.fastForward(31000);await expect.poll(()=>h.answers.filter(a=>a.state==='no_response').length).toBe(1);
  expect(h.answers.some(a=>a.state==='confirmed')).toBe(false);await expect(page.getByRole('button',{name:'Baat karein'})).toBeEnabled();
});
test('distress wins during a check-in and clears queued conversations',async({page,h})=>{
  await ready(page);await replyQueue(page,['hold','haan']);await page.getByRole('button',{name:'Check-in',exact:true} ).click();await expect.poll(()=>page.evaluate(()=>(window as any).__listenCalls)).toBe(1);await trigger(page,43);
  await page.evaluate(()=>(window as any).__reply([{text:'haan',confidence:.9},{text:'main gir gayi',confidence:0}]));
  await expect.poll(()=>h.answers.some(a=>a.value==='distress')).toBe(true);await expect(page.getByRole('button',{name:'Baat karein'})).toBeEnabled();
  expect(h.answers.some(a=>a.ref_id===43)).toBe(false);expect(h.interpreted).toHaveLength(1);
});
test('pause cancels listening and queued reminders; resume recovers the pending prompt',async({page,h})=>{
  await ready(page);await replyQueue(page,['hold','haan']);await page.getByRole('button',{name:'Baat karein'}).click();await expect.poll(()=>page.evaluate(()=>(window as any).__listenCalls)).toBe(1);await trigger(page,43);
  await page.getByRole('button',{name:'Pause',exact:true}).click();await expect(page.getByText('Ruki hui hoon')).toBeVisible();expect(h.answers).toHaveLength(0);await page.getByRole('button',{name:'Resume',exact:true}).click();
  await expect.poll(()=>h.answers.filter(a=>a.state==='confirmed').length).toBe(1);expect(h.answers.some(a=>a.ref_id===43)).toBe(false);
});
test('overlapping triggers are serialized and a repeated active dose is deduplicated',async({page,h})=>{
  await ready(page);await replyQueue(page,['hold','haan']);await trigger(page,42);await expect.poll(()=>page.evaluate(()=>(window as any).__listenCalls)).toBe(1);await trigger(page,42);await trigger(page,43);await page.evaluate(()=>(window as any).__reply('haan'));
  await expect.poll(()=>h.answers.filter(a=>a.state==='confirmed').length).toBe(2);expect(h.answers.filter(a=>a.state==='confirmed').map(a=>a.ref_id)).toEqual([42,43]);expect(await page.evaluate(()=>(window as any).__maxVoices)).toBe(1);expect(await page.evaluate(()=>(window as any).__overlap)).toBe(false);
});
test('reload mid-conversation keeps the dose ID and one answer idempotency key',async({page,h})=>{
  await ready(page);await replyQueue(page,['hold']);await trigger(page,73);await expect.poll(()=>page.evaluate(()=>(window as any).__listenCalls)).toBe(1);await page.reload();
  await expect(page.getByRole('button',{name:'Haan',exact:true})).toBeVisible();await page.getByRole('button',{name:'Haan',exact:true}).click();await expect.poll(()=>h.answers.some(a=>a.ref_id===73&&a.state==='confirmed')).toBe(true);
  await page.reload();await expect(page.getByRole('button',{name:'Baat karein'})).toBeEnabled();expect(h.answers.filter(a=>a.state==='confirmed')).toHaveLength(1);
});
test('offline answer survives reload, retries after reconnect, and reuses its key after a lost response',async({page,h})=>{
  await ready(page);await replyQueue(page,[null,null]);await trigger(page,42);await expect(page.getByRole('button',{name:'Haan',exact:true})).toBeVisible();h.offline=true;
  await page.getByRole('button',{name:'Haan',exact:true}).click();await expect(page.getByRole('button',{name:'Baat karein'})).toBeEnabled();expect(h.answers).toHaveLength(0);
  await page.reload();await expect(page.getByRole('button',{name:'Baat karein'})).toBeVisible();h.offline=false;h.failAfterAccept=true;
  await page.evaluate(()=>window.dispatchEvent(new Event('online')));await expect.poll(()=>h.answers.filter(a=>a.state==='confirmed').length).toBe(1);
  await page.evaluate(()=>window.dispatchEvent(new Event('online')));await expect.poll(()=>h.attempts.length).toBe(2);expect(h.attempts[0].idempotency_key).toBe(h.attempts[1].idempotency_key);expect(h.answers).toHaveLength(1);
});
test('fallback retains conversation ownership until an answer, preventing queued voice overlap',async({page,h})=>{
  await ready(page);await replyQueue(page,[null,null,'haan']);await trigger(page,42);await expect(page.getByRole('button',{name:'Haan',exact:true})).toBeVisible();await trigger(page,43);expect(await page.evaluate(()=>(window as any).__listenCalls)).toBe(2);
  await page.getByRole('button',{name:'Haan',exact:true}).click();await expect.poll(()=>h.answers.filter(a=>a.state==='confirmed').length).toBe(2);expect(await page.evaluate(()=>(window as any).__maxVoices)).toBe(1);
});
