// Offline browser smoke test. Supply Playwright through NODE_PATH.
const {chromium}=require("playwright");
const {spawn}=require("node:child_process");
const {once}=require("node:events");
const assert=require("node:assert/strict");
(async()=>{
 const start=performance.now();
 const ready=process.argv.includes("--ready-browser");
 let browser=ready?await chromium.launch({channel:"msedge",headless:true}):null;
 const prepared=performance.now();
 const worker=spawn("python",["-B",__dirname+"/pc_support_loop.py"],{stdio:["ignore","pipe","inherit"]});
 try{
  const [line]=await once(worker.stdout,"data");
  console.log(String(line).trim());
  const {unity_endpoint:url}=JSON.parse(String(line));
  browser??=await chromium.launch({channel:"msedge",headless:true});
  const ctx=await browser.newContext();
  const errors=[];
  ctx.on("page",page=>page.on("pageerror",err=>errors.push(String(err))));
  const coach=await ctx.newPage(), learner=await browser.newPage();
  learner.on("pageerror",err=>errors.push(String(err)));
  const ack=()=>coach.waitForFunction(()=>document.querySelector('canvas').dataset.ack===
    document.querySelector('#clock').textContent.split('#')[1]?.split(' ')[0] &&
    !!document.querySelector('canvas').dataset.ack);
  await coach.goto(url);
  await learner.goto(url+"/learner");
  const wait=(page,id,text)=>page.locator("#"+id).filter({hasText:text}).waitFor({timeout:30000});
  const move=async (name,key)=>{
   await learner.getByRole("button",{name,exact:true}).click();
   await wait(learner,"observed",key);
   await wait(coach,"observed",key);
   await ack();
  };
  await wait(learner,"position","magnetic-leg");
  await wait(coach,"geometry","Fusion");
  await wait(coach,"position","magnetic-leg");
  await ack();
  console.log(JSON.stringify({ready,preparation_ms:prepared-start,launch_to_first_ack_ms:performance.now()-start}));
  const before=await coach.locator("canvas").evaluate(c=>c.toDataURL());
  await move("脚をつかむ","grab");
  await move("90°回転","object_orientation");
  await move("上板に取付","attachment_rejected");
  await wait(coach,"failure-list","rank 1");
  const issueText=await coach.locator("#failure-list").innerText();
  assert.match(issueText,/triggering_observation|current_trigger/);
  assert.match(issueText,/event\//);
  assert.notEqual(before,await coach.locator("canvas").evaluate(c=>c.toDataURL()));
  await coach.click("#leg");
  await wait(coach,"history","magnetic-leg");
  await coach.click("#front");
  await coach.click("#free");
  await coach.locator("#approve:enabled").waitFor({timeout:30000});
  const text=await coach.locator("#suggest").innerText();
  await coach.click("#approve");
  await wait(learner,"hint",text);
  await move("脚に取付","process");
  await wait(coach,"position","leg-socket");
  assert.equal(await learner.locator("#hint").innerText(),"");
  await move("上板をつかむ","grab");
  await move("12秒停止を模擬","interval_elapsed");
  await coach.fill("#text","次の取付先を確認しましょう");
  await coach.click("#direct");
  await wait(learner,"hint","次の取付先");
  await move("上板に取付","process");
  await wait(coach,"position","board-slot");
  await move("終了","session_end");
  assert.deepEqual(errors,[]);
  console.log("PASS",text);
 }finally{
  if(browser)await browser.close();
  worker.kill();
 }
})().catch(e=>{console.error(e);process.exitCode=1});
