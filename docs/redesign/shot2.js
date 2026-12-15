const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();
for(const [n,w,h] of [['a2',1280,960],['b2',1280,1130],['c2',1336,900],['d2',1280,1130]]){
const p=await b.newPage({viewport:{width:w,height:h},deviceScaleFactor:2});
await p.goto('file://'+process.cwd()+'/'+n+'.html');await p.waitForTimeout(800);
await p.screenshot({path:`mock_${n}.png`});}
await b.close()})();
