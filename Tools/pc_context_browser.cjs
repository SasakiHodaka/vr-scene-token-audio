// The only microphone allowed here is Chromium's simulated device.
const {chromium}=require('playwright');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const fs=require('node:fs'),assert=require('node:assert/strict');
(async()=>{
 const worker=spawn("python",["-B",__dirname+"/pc_support_loop.py","--synthetic-head"],{stdio:["ignore","pipe","inherit"]});
 let browser;
 try{
  const [line]=await once(worker.stdout,'data');
  const {unity_endpoint:url,session_folder:folder}=JSON.parse(String(line));
  console.log(folder);
  const report={};
  browser=await chromium.launch({channel:'msedge',headless:true,args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream']});
  const ctx=await browser.newContext();
  const errors=[];
  ctx.on('page',p=>{p.on('pageerror',e=>errors.push(e.message));p.setDefaultTimeout(12000)});
  const coach=await ctx.newPage(),learner=await ctx.newPage();
  const wait=(p,id,text)=>p.locator('#'+id).filter({hasText:text}).waitFor();
  await coach.goto(url);
  await wait(coach,'geometry','Fusion');
  await coach.click('#first:enabled');
  await wait(coach,'view','頭部追従');
  report.tracking=await coach.evaluate(()=>Object.keys(current.integrated_expert_view.tracking));
  assert.deepEqual(report.tracking.sort(),['head','left','right']);
  await coach.click('#free');
  await coach.click('#drone');
  await wait(coach,'view','完成形');
  report.triangles=await coach.evaluate(()=>droneMesh.indices.length/3);
  await coach.click('#free');
  await learner.goto(url+'/learner');
  await wait(learner,'geometry','Fusion');
  report.sharedCache=await learner.evaluate(()=>performance.getEntriesByType('resource').filter(e=>e.name.includes('/model/')).map(e=>e.transferSize));
  for(const p of [learner,coach])await p.click('#listen');
  await coach.selectOption('#target','upper-board');
  await coach.click('#talk');
  await wait(learner,'audio','upper-board');
  await coach.click('#talk');
  await learner.selectOption('#target','magnetic-leg');
  await learner.check('#asr');
  const pcm=fs.readFileSync(process.argv[2]);
  await learner.evaluate(async encoded=>{
   const arr=Uint8Array.from(atob(encoded),x=>x.charCodeAt(0));
   for(let i=0;i<arr.length;i+=6400){
    const part=arr.slice(i,i+6400);
    await packet(new Int16Array(part.buffer),i+6400>=arr.length);
    await new Promise(r=>setTimeout(r,part.length/32))
   }
  },pcm.toString('base64'));
  await wait(coach,'audio','magnetic-leg');
  await coach.waitForFunction(()=>!!current.caption);
  report.transcript=await coach.locator('#caption').innerText();
  if(report.transcript==='上田を確認してください'){
    await learner.locator('#useCandidate').waitFor();
    assert.equal(await learner.inputValue('#question'),'');
    await learner.click('#useCandidate');
    report.reviewed=await learner.inputValue('#question');
    assert.equal(report.reviewed,'上板を確認してください');
  }
  console.log(report);
  await learner.fill('#question','上板を何回つかみましたか');
  await learner.click('#ask');
  await wait(coach,'suggest','0回');
  report.history=await coach.locator('#history').innerText();
  await coach.click('#reject');
  await learner.fill('#question','上板について教えてください');
  await learner.click('#ask');
  await wait(coach,'caption','上板について');
  await coach.waitForFunction(()=>current.ai!=='pending');
  report.generated=await coach.locator('#suggest').innerText();
  assert.deepEqual(errors,[]);
  fs.writeFileSync(folder+'/context-test.json',JSON.stringify(report,null,2));
  console.log('PASS',report);
 }finally{if(browser)await browser.close();worker.kill()}
})().catch(e=>{console.error(e);process.exitCode=1});
