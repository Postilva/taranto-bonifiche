const {chromium}=require('playwright');const fs=require('fs');(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1200,height:630},deviceScaleFactor:1});
const D=process.argv[2],O=process.argv[3];for(const f of fs.readdirSync(D).filter(f=>f.endsWith('.html'))){await p.goto('file://'+D+'/'+f);await p.evaluate(()=>document.fonts.ready);await p.waitForTimeout(100);
const over=await p.evaluate(()=>{const c=document.querySelector('.c');return c.scrollHeight>c.clientHeight+1||c.scrollWidth>c.clientWidth+1});if(over)console.log('troppo pieno',f);
await p.screenshot({path:O+'/'+f.replace('.html','.jpg'),type:'jpeg',quality:86});}await b.close();})();
