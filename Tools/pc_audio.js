// Explicit opt-in for microphone and listening. No external servers.
const role=learner?'learner':'coach';
let audio,playing=false,stream,recorder,nextTime=0,serial=Promise.resolve();
const scheduledSupportAudio=[];
const voiceStreamId=Date.now().toString(36)+'-'+Math.random().toString(36).slice(2);
let voiceSequence=0;
if(learner)el('voiceKindWrap').hidden=true;
async function unlock(){
 audio??=new AudioContext({sampleRate:16000});await audio.resume()
}
function packet(samples,end=false){
 const pcm=btoa(String.fromCharCode(...new Uint8Array(samples.buffer,samples.byteOffset,samples.byteLength)));
 const kind=learner?'conversation':el('voiceKind').value;
 const data={role,kind,stream_id:voiceStreamId,sequence:++voiceSequence,pcm,end,part:el('target').value,asr:el('asr').checked,version:current.token.version};
 if(kind==='support'&&current.hint)data.support_id=current.hint.id;
 serial=serial.then(async()=>{
  let lastError;for(let attempt=0;attempt<3;attempt++){
   try{return await post('voice',data)}catch(e){lastError=e;await new Promise(resolve=>setTimeout(resolve,150*(attempt+1)))}
  }
  throw lastError
 }).catch(e=>el('error').textContent=e.message);
 return serial
}
function playVoice(msg){
 if(!msg.pcm||!current)return;
 let currentVersion=msg.version===current.token.version;
 if(msg.kind==='support'&&!currentVersion){
  if(!msg.state_compatible||msg.compatible_version!==current.token.version){el('audio').textContent='古い支援音声を破棄';return}
  msg.version=current.token.version;currentVersion=true;msg.xyz=null;msg.evidence=null;
 }
 const raw=Uint8Array.from(atob(msg.pcm),c=>c.charCodeAt(0));
 const samples=new Int16Array(raw.buffer),buffer=audio.createBuffer(1,samples.length,16000);
 buffer.copyToChannel(Float32Array.from(samples,x=>x/32768),0);
 const source=audio.createBufferSource();source.buffer=buffer;
 if(msg.kind==='support'){
  scheduledSupportAudio.push({source,version:msg.version});
  source.onended=()=>{const i=scheduledSupportAudio.findIndex(x=>x.source===source);if(i>=0)scheduledSupportAudio.splice(i,1)};
 }
 const latestSupportPoint=msg.kind==='support'&&msg.part
  ?current.token.scene?.points?.find(p=>p.name===msg.part)?.xyz:null;
 const voicePoint=msg.kind==='support'?(latestSupportPoint||msg.xyz):msg.xyz;
 const located=voicePoint&&currentVersion;
 if(located){
  const p=audio.createPanner();p.panningModel='equalpower';
  const head=current.token.tracking?.head;
  const [x,y,z]=voicePoint;
  p.positionX.value=x;p.positionY.value=y;p.positionZ.value=-z;
  const listener=audio.listener,[a,b,c]=head?.xyz||[.5,.5,-.6];
  listener.positionX.value=a;listener.positionY.value=b;listener.positionZ.value=-c;
  const q=head?.rotation||{x:0,y:0,z:0,w:1};
  listener.forwardX.value=2*(q.x*q.z+q.w*q.y);
  listener.forwardY.value=2*(q.y*q.z-q.w*q.x);
  listener.forwardZ.value=-(1-2*(q.x*q.x+q.y*q.y));
  source.connect(p).connect(audio.destination)
 }else source.connect(audio.destination);
 if(Number.isInteger(msg.gap_before)&&msg.gap_before>0){
  // Preserve packet-loss timing as silence instead of playing across the gap.
  nextTime=Math.max(nextTime,audio.currentTime+Math.min(1,msg.gap_before*.2));
 }
 nextTime=Math.max(nextTime,audio.currentTime+.025);
 source.start(nextTime);nextTime+=buffer.duration;
 el('audio').textContent='受信 '+(located?msg.part+' '+msg.evidence:'中央')
}
function invalidateSupportAudio(version,changes){
 const poseOnly=Array.isArray(changes)&&changes.length>0&&changes.every(row=>
  row[2]==='pose'||row[2]==='object_position'||row[2]==='object_orientation');
 for(let i=scheduledSupportAudio.length-1;i>=0;i--){
  const item=scheduledSupportAudio[i];if(item.version!==version){
   if(poseOnly)item.version=version;
   else{try{item.source.stop()}catch{}scheduledSupportAudio.splice(i,1)}
  }
 }
}
async function listen(){
 while(playing){
  try{const msg=await post('listen',{role});if(playing)playVoice(msg)}
  catch(e){el('error').textContent=e.message;playing=false}
 }
}
el('listen').onclick=async()=>{
 await unlock();playing=!playing;el('listen').textContent=playing?'受信停止':'受信開始';
 if(playing)listen()
};
el('talk').onclick=async()=>{
 try{
  if(stream){
   stream.getTracks().forEach(t=>t.stop());stream=null;
   const node=recorder;node.disconnect();node.port.onmessage=e=>packet(e.data,true);
   node.port.postMessage('flush');el('talk').textContent='マイク開始';return
  }
  await unlock();
  if(!recorder)await audio.audioWorklet.addModule('/pc_mic.js');
  recorder=new AudioWorkletNode(audio,'pc-mic');
  stream=await navigator.mediaDevices.getUserMedia({audio:true,video:false});
  recorder.port.onmessage=e=>packet(e.data);
  audio.createMediaStreamSource(stream).connect(recorder).connect(audio.destination);
  el('talk').textContent='送信停止'
 }catch(e){el('error').textContent=e.message}
}
