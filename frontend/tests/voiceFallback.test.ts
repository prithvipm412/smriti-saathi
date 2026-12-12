import {beforeEach,afterEach,it,expect,vi} from 'vitest';
import {playReminderVoice} from '../src/platform/reminderVoiceCache';
vi.mock('../src/lib/connection',()=>({mediaBlob:vi.fn()}));
let played:string[],failFamily:boolean,failSarvam:boolean;
beforeEach(()=>{
  vi.resetModules();played=[];failFamily=false;failSarvam=false;
  const synth={getVoices:()=>[{name:'Google हिन्दी',lang:'hi-IN'}],addEventListener(){},removeEventListener(){},cancel(){},speak(u:any){played.push('tts');queueMicrotask(()=>u.onend())}};
  vi.stubGlobal('window',{speechSynthesis:synth});
  vi.stubGlobal('SpeechSynthesisUtterance',class {constructor(public text:string){}});
  vi.stubGlobal('fetch',vi.fn(async()=>({ok:true,json:async()=>({aaf4c61ddcc5e8a2:'voice/sarvam.mp3'})})));
  vi.stubGlobal('Audio',class {
    onended:(()=>void)|null=null;onerror:(()=>void)|null=null;
    constructor(public src:string){}pause(){}
    async play(){const kind=this.src.startsWith('blob:')?'family':'sarvam';played.push(kind);queueMicrotask(()=>{if(kind==='family'?failFamily:failSarvam)this.onerror?.();else this.onended?.()})}
  });
});
afterEach(()=>vi.unstubAllGlobals());
for(const [family,sarvam,expected] of [[false,false,['family']],[true,false,['family','sarvam']],[true,true,['family','sarvam','tts']]] as const){
  it(`plays in order ${expected.join(' → ')}`,async()=>{failFamily=family;failSarvam=sarvam;const voice=await import('../src/platform/webVoice');await playReminderVoice(new Blob(),()=>voice.playUrl('blob:family'),()=>voice.speak('hello'),()=>true);expect(played).toEqual(expected)});
}
