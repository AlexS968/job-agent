const fs=require('node:fs'), cp=require('node:child_process'), assert=require('node:assert/strict');
const paths=require('node:path'), os=require('node:os');
const root=paths.resolve(__dirname,'../../..');
const evidence=process.env.SKILLS_BROWSER_EVIDENCE
 ? paths.resolve(process.env.SKILLS_BROWSER_EVIDENCE) : fs.mkdtempSync(paths.join(os.tmpdir(),'job-agent-skills-browser-'));
fs.mkdirSync(evidence,{recursive:true});
const pause=ms=>new Promise(r=>setTimeout(r,ms));
const dir=fs.mkdtempSync(paths.join(evidence,'chrome-'));
const python=process.env.SKILLS_BROWSER_PYTHON||'python3';
const chromeBinary=process.env.SKILLS_BROWSER_CHROME||(process.platform==='darwin'
 ? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' : 'google-chrome');
const server=cp.spawn(python,[paths.join(__dirname,'skills_v2_browser_server.py')],
 {cwd:root,env:{...process.env,SKILLS_BROWSER_EVIDENCE:evidence},stdio:['ignore','inherit','inherit']});
const chrome=cp.spawn(chromeBinary,[
 '--headless=new','--disable-gpu','--disable-background-networking','--disable-component-update','--disable-sync',
 '--no-first-run','--disable-default-apps','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost','--remote-debugging-port=0','--user-data-dir='+dir,'about:blank'
],{stdio:'ignore'});
server.on('error',error=>{console.error('Cannot start fixture Python:',error.message);process.exitCode=1;chrome.kill();});
chrome.on('error',error=>{console.error('Cannot start fixture Chrome:',error.message);process.exitCode=1;server.kill();});
console.log('Browser evidence:',evidence);
async function until(fn){for(let i=0;i<400;i++){const value=await fn();if(value)return value;await pause(100);}throw Error('timed out: '+fn.toString());}
(async()=>{
await until(()=>fs.existsSync(dir+'/DevToolsActivePort'));
const port=fs.readFileSync(dir+'/DevToolsActivePort','utf8').split('\n')[0];
const target=await (await fetch('http://127.0.0.1:'+port+'/json/new?about:blank',{method:'PUT'})).json();
const ws=new WebSocket(target.webSocketDebuggerUrl);await new Promise(r=>ws.addEventListener('open',r));
let id=0;const pending=new Map();const errors=[];
ws.addEventListener('message',e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result);}if(m.method==='Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description);});
function call(method,params={}){return new Promise((resolve,reject)=>{const key=++id;pending.set(key,{resolve,reject});ws.send(JSON.stringify({id:key,method,params}));});}
async function run(expression){const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception.description);return r.result.value;}
const wait=async text=>{try{return await until(()=>run(text));}catch(e){throw Error(text+' '+JSON.stringify(await run('({url:location.href,state:document.querySelector("#skills-state")?.textContent,body:document.body.innerText.slice(-1200)})'))+' '+JSON.stringify(errors));}};
const button=text=>run("Array.from(document.querySelectorAll('button')).find(b=>b.textContent==="+JSON.stringify(text)+"&&b.offsetWidth).click()");
const shot=async n=>fs.writeFileSync(paths.join(evidence,n+'.png'),Buffer.from((await call('Page.captureScreenshot',{format:'png'})).data,'base64'));
await call('Runtime.enable');await call('Page.enable');await call('Emulation.setDeviceMetricsOverride',{width:1000,height:850,deviceScaleFactor:1,mobile:false});
await until(()=>fetch('http://127.0.0.1:8765/config').then(r=>r.ok).catch(()=>false));
await call('Page.navigate',{url:'http://127.0.0.1:8765/#skills'});
const count="document.querySelectorAll('.skills-table tbody th').length";
await wait(count+'===20');
const names="Array.from(document.querySelectorAll('.skills-table tbody th'),x=>x.textContent)";
assert.match(await run("Array.from(document.querySelectorAll('.skills-table tr')).find(r=>r.querySelector('th')?.textContent==='Communication').innerText"),/Soft/);
let all=await run(names);await run("document.querySelector('.skills-table').scrollIntoView()");await shot('skills-table');
await button('Next skills');await wait(count+'===12');all.push(...await run(names));assert.deepEqual(all,[...all].sort((a,b)=>a.toLowerCase()<b.toLowerCase()?-1:1));
assert.match(await run("Array.from(document.querySelectorAll('.skills-table tr')).find(r=>r.querySelector('th')?.textContent==='Problem solving').innerText"),/Unclassified/);
await run("document.querySelector('[aria-label=\"Edit Kotlin\"]').click()");await wait("document.querySelector('.skill-editor-row')?.innerText.includes('Suggested')");
assert.equal(await run("document.querySelector('.skill-editor-row').previousElementSibling.querySelector('th').textContent"),"Kotlin");
await run("document.querySelector('.skill-editor-row').scrollIntoView({block:'center'})");await shot('skills-editor');
await run("Array.from(document.querySelectorAll('label')).find(x=>x.textContent.startsWith('H/S classification')).querySelector('select').value='HARD'");
await button('Save');await wait("document.querySelector('.skill-editor-row').innerText.includes('unconfirmed')");
await call('Page.reload');await wait(count+'===20');await button('Review this save');await wait("document.querySelector('.skill-editor-row')?.innerText.includes('Read current assessment')");
await button('Read current assessment');await wait("document.querySelector('.skill-editor-row').innerText.includes('Current server assessment')");
await button('Save');await wait("document.querySelector('.skill-editor-row').innerText.includes('Saved.')");
await button('Cancel');
await run("document.querySelector('[aria-label=\"Edit Kotlin\"]').click()");
await wait("document.querySelector('.skill-editor-row')?.innerText.includes('Suggested')");
await run("Array.from(document.querySelectorAll('label')).find(x=>x.textContent.startsWith('My assessment')).querySelector('select').value='3'");
await button('Save');await wait("document.querySelector('.skill-editor-row').innerText.includes('Saved.')");
await run("Array.from(document.querySelectorAll('summary')).find(x=>x.textContent==='History').click()");await button('Load assessment history');
await wait("document.querySelector('.skill-editor-row details[open]').innerText.includes('Confident')");
await button('Cancel');await button('Enable new skill matching');await wait("!document.querySelector('#skills-matching-controls').innerText.includes('Enable new skill matching')");
await call('Emulation.setDeviceMetricsOverride',{width:375,height:790,deviceScaleFactor:1,mobile:false});
const overflow=await run("({width:innerWidth,scroll:document.documentElement.scrollWidth,offenders:Array.from(document.querySelectorAll('*')).filter(e=>e.getBoundingClientRect().right>innerWidth+1&&e.clientWidth>0).slice(0,12).map(e=>[e.tagName,e.id,e.className,e.clientWidth])})");assert.ok(overflow.scroll<=overflow.width,JSON.stringify(overflow));
await run("location.hash='vacancies'");await wait("document.querySelector('#items')?.innerText.includes('100/100')");
await run("Array.from(document.querySelectorAll('#items summary')).find(e=>e.textContent==='Details').click()");
await wait("document.querySelector('#items').innerText.includes('Eligibility floor 2')");
await run("document.querySelector('#items .skills-comparison').scrollIntoView()");await shot('scored-vacancy');
await run("Array.from(document.querySelectorAll('#items article')).find(e=>e.innerText.includes('Java Backend 2')).querySelector('summary').click()");
await wait("Array.from(document.querySelectorAll('button')).some(e=>e.textContent==='I do not have this: Java')");
const beforeZero=await (await fetch('http://127.0.0.1:8765/__fixture_counts')).json();
await button('I do not have this: Java');
await wait("document.querySelector('.skill-editor-row')?.previousElementSibling.querySelector('th').textContent==='Java'");
assert.equal(await run("Array.from(document.querySelectorAll('label')).find(e=>e.textContent.startsWith('My assessment')).querySelector('select').value"),'0');
assert.deepEqual(await (await fetch('http://127.0.0.1:8765/__fixture_counts')).json(),beforeZero);
await button('Save');await wait("document.querySelector('.skill-editor-row').innerText.includes('Saved.')");
assert.equal((await (await fetch('http://127.0.0.1:8765/__fixture_counts')).json()).current,2);
await call('Page.reload');await wait("document.querySelector('.skills-table')?.innerText.includes('0 — None')");
await run("location.hash='vacancies'");await wait("document.querySelector('#items')?.innerText.includes('100/100')");
assert.equal(await run("document.querySelector('#vacancy-sort').value"),'SKILL_MATCH');
await run("document.querySelector('#vacancy-sort').value='NEWEST';document.querySelector('#vacancy-sort').dispatchEvent(new Event('change'))");
await wait("document.querySelector('#items')?.innerText.includes('100/100')");
assert.equal(await run("document.querySelectorAll('#items>section>h2').length"),0);
await run("document.querySelector('#vacancy-sort').value='SKILL_MATCH';document.querySelector('#vacancy-sort').dispatchEvent(new Event('change'))");
await wait("document.querySelector('#items')?.innerText.includes('100/100')");
await run("Array.from(document.querySelectorAll('#items article')).find(e=>e.innerText.includes('100/100')).querySelector('summary').click()");
await wait("Array.from(document.querySelectorAll('summary')).some(e=>e.textContent==='Correct this requirement')");
await run("Array.from(document.querySelectorAll('#items details')).find(e=>e.querySelector('summary')?.textContent==='Correct this requirement').open=true");
await run("Array.from(document.querySelectorAll('#items label')).find(e=>e.textContent.startsWith('Score target')).querySelector('select').value='4'");
await button('Save correction');await wait("document.querySelector('#items')?.innerText.includes('Saved. Comparison pending.')");
assert.deepEqual(errors,[]);console.log('32 rows, alphabetical pages, row-local confirmation, history, activation, lost-response reload and exact retry passed.');
await call('Page.close');ws.close();
})().catch(err=>{console.error(err.message);process.exitCode=1;}).finally(()=>{chrome.kill();server.kill();});
