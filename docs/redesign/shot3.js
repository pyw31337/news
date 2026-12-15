const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();
for(const [n,w,h] of [['diag',1280,780],['e3',1280,2010],['f3',1280,1090],['m3',1336,900]]){
const p=await b.newPage({viewport:{width:w,height:h},deviceScaleFactor:2});
await p.goto('file://'+process.cwd()+'/'+n+'.html');await p.waitForTimeout(800);
await p.screenshot({path:`mock_${n}.png`});}
await b.close()})();
