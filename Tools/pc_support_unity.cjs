// Only launched by the opt-in Unity automated fixture.
const {chromium}=require("playwright");
const fs=require("node:fs");
(async()=>{
 const browser=await chromium.launch({channel:"msedge",headless:true});
 try{
  const page=await browser.newPage();
  page.setDefaultTimeout(8000);
  await page.goto(process.argv[2]);
  await page.locator("#position").filter({hasText:"upper-board"}).waitFor();
  await page.locator("#geometry").filter({hasText:"Fusion"}).waitFor();
  fs.writeFileSync(process.argv[3],"ready",{flag:"wx"});
  await page.locator("#observed").filter({hasText:"attachment_rejected"}).waitFor();
  await page.click("#approve:enabled");
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
