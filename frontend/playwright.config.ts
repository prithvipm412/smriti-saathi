import {defineConfig,devices} from '@playwright/test';
export default defineConfig({
  testDir:'./e2e',fullyParallel:true,workers:2,timeout:30000,
  expect:{timeout:7000},reporter:'list',
  use:{baseURL:'http://127.0.0.1:4173',trace:'retain-on-failure',screenshot:'only-on-failure'},
  projects:[{name:'chromium',use:{...devices['Desktop Chrome']}}],
  webServer:{command:'npm run build:e2e && npm run preview:e2e',url:'http://127.0.0.1:4173',reuseExistingServer:false,timeout:120000},
});
