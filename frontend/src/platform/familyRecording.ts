export const RECORDING_MIME='audio/webm;codecs=opus';
export const RECORDING_LIMIT_MS=14500;
export async function startFamilyRecording(onCountdown:(seconds:number)=>void){
  if(typeof MediaRecorder==='undefined'||!MediaRecorder.isTypeSupported(RECORDING_MIME))throw new Error('unsupported');
  const stream=await navigator.mediaDevices.getUserMedia({audio:true});
  let recorder:MediaRecorder;
  try{recorder=new MediaRecorder(stream,{mimeType:RECORDING_MIME,audioBitsPerSecond:64000})}catch(error){stream.getTracks().forEach(t=>t.stop());throw error}
  const chunks:Blob[]=[];let cancelled=false;
  let timeout:ReturnType<typeof setTimeout>,tick:ReturnType<typeof setInterval>;
  const cleanup=()=>{clearTimeout(timeout);clearInterval(tick);stream.getTracks().forEach(t=>t.stop())};
  const result=new Promise<Blob>((resolve,reject)=>{
    recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
    recorder.onerror=()=>{cleanup();reject(new Error('recording failed'))};
    recorder.onstop=()=>{cleanup();cancelled?reject(new Error('cancelled')):resolve(new Blob(chunks,{type:RECORDING_MIME}))};
  });
  // Attach a rejection handler immediately, including when the component unmounts.
  void result.catch(()=>{});
  const stop=()=>{if(recorder.state==='recording')recorder.stop()};
  try{recorder.start()}catch(error){cleanup();throw error}
  const started=Date.now();onCountdown(14.5);
  tick=setInterval(()=>onCountdown(Math.max(0,Math.ceil((RECORDING_LIMIT_MS-(Date.now()-started))/100)/10)),100);
  timeout=setTimeout(stop,RECORDING_LIMIT_MS);
  return {result,stop,cancel(){cancelled=true;stop();cleanup()}};
}
