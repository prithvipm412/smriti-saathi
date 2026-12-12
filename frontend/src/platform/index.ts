import {Capacitor} from '@capacitor/core';
import {webPlatform} from './web';
import type {Platform} from './types';
export type {Alternative,Schedule,ScheduleItem,Platform} from './types';
export let platform: Platform = webPlatform;
export async function initializePlatform() {
  if (Capacitor.isNativePlatform()) platform = (await import('./native')).nativePlatform;
  // Only E2E builds accept a fake provider; production builds cannot inject one.
  if (import.meta.env.VITE_E2E === 'true') {
    const fake = (window as Window & {__SMRITI_PLATFORM__?: Partial<Platform>}).__SMRITI_PLATFORM__;
    if (fake) platform = {...platform,...fake};
  }
  await platform.reminders.initialize().catch(error=>{console.error('Reminder setup failed',error)});
}
