class PCMic extends AudioWorkletProcessor {
 constructor(){super();this.samples=new Int16Array(3200);this.at=0;
  this.port.onmessage=()=>this.port.postMessage(this.samples.slice(0,this.at))}
 process(inputs){
  const channel=inputs[0]?.[0];
  if(channel)for(const x of channel){
   this.samples[this.at++]=Math.round(Math.min(1,Math.max(-1,x))*32767);
   if(this.at===this.samples.length){this.port.postMessage(this.samples);this.at=0}
  }
  return true
 }
}
registerProcessor('pc-mic',PCMic)
