import {readFileSync,readdirSync,statSync} from 'node:fs';
import {join} from 'node:path';
import {expect,it} from 'vitest';
import config from '../capacitor.config';

// SystemBars 'css' (Capacitor's default) injects --safe-area-inset-* via a script that throws
// "Error injecting safe area CSS" on cold start. We use 'native', which still provides
// env(safe-area-inset-*) — safe only as long as no style reads the injected variables.
it('uses native insets handling instead of the CSS-variable injection',()=>{
  expect((config.plugins as any)?.SystemBars?.insetsHandling).toBe('native');
});

it('styles use env(safe-area-inset-*) and never the --safe-area-inset-* variables',()=>{
  const files:string[]=[];
  const walk=(dir:string)=>{for(const name of readdirSync(dir)){const p=join(dir,name);if(statSync(p).isDirectory())walk(p);else if(/\.(css|tsx?|html)$/.test(name))files.push(p)}};
  walk('src');files.push('index.html');
  const text=files.map(f=>readFileSync(f,'utf8')).join('\n');
  expect(text).not.toMatch(/--safe-area-inset-/);
  expect(text).toMatch(/env\(safe-area-inset-top\)/);
});
