import {describe,expect,it} from 'vitest';
import {alertLabel} from '../src/lib/alertLabels';
describe('alertLabel',()=>{
  it('labels fall distress alerts in English and Hindi',()=>{
    expect(alertLabel({kind:'distress',distress_source:'fall'})).toEqual({en:'Possible fall',hi:'गिरने की आशंका'});
  });
  it('leaves voice, button, unknown and legacy distress alerts unlabelled',()=>{
    for(const distress_source of ['voice','button','other',null,undefined] as const)expect(alertLabel({kind:'distress',distress_source})).toBeNull();
  });
  it('never labels non-distress alerts, even if a source is somehow present',()=>{
    expect(alertLabel({kind:'missed_dose',distress_source:'fall'})).toBeNull();
  });
});
