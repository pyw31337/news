const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();
for(const [n,w,h] of [['a',1280,880],['b',1280,880],['c',390,844]]){
const p=await b.newPage({viewport:{width:w,height:h},deviceScaleFactor:2});
await p.goto('file://'+process.cwd()+'/'+n+'.html');await p.waitForTimeout(400);
await p.screenshot({path:`mock_${n}.png`});}
await b.close()})();
