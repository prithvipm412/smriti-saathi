import type {Alert} from './types';
export type AlertLabel={en:string;hi:string};
// Distress alerts from the Android fall detector (POST /api/distress source "fall") usually carry
// no transcript, so they get their own label instead of reading like a voice SOS.
const DISTRESS_LABELS:Partial<Record<NonNullable<Alert['distress_source']>,AlertLabel>>={
  fall:{en:'Possible fall',hi:'गिरने की आशंका'},
};
export function alertLabel(a:Pick<Alert,'kind'|'distress_source'>):AlertLabel|null{
  if(a.kind!=='distress'||!a.distress_source)return null;
  return DISTRESS_LABELS[a.distress_source]??null;
}
