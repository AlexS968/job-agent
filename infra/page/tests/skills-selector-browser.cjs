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
const server=cp.spawn(python,[process.env.SKILLS_SELECTOR_SERVER||paths.join(__dirname,'skills_exclusion_browser_server.py')],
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
const wait=async text=>{try{return await until(()=>run(text));}catch(e){throw Error(text+' '+JSON.stringify(await run('({url:location.href,state:document.querySelector("#state")?.textContent,body:document.body.innerText.slice(-1200)})'))+' '+JSON.stringify(errors));}};
const button=text=>run("Array.from(document.querySelectorAll('button')).find(b=>b.textContent==="+JSON.stringify(text)+"&&b.offsetWidth).click()");
const shot=async n=>fs.writeFileSync(paths.join(evidence,n+'.png'),Buffer.from((await call('Page.captureScreenshot',{format:'png'})).data,'base64'));
await call('Runtime.enable');await call('Page.enable');await call('Emulation.setDeviceMetricsOverride',{width:1000,height:850,deviceScaleFactor:1,mobile:false});
await until(()=>fetch('http://127.0.0.1:8765/config').then(r=>r.ok).catch(()=>false));
await call('Page.addScriptToEvaluateOnNewDocument',{source:`{
 const original=window.fetch.bind(window);
 window.fetch=(...args)=>window.fixtureIntercept ? window.fixtureIntercept(original,...args) : original(...args);
}`});
await call('Page.navigate',{url:'http://127.0.0.1:8765/#vacancies'});
const counts="(document.querySelector('#skills-list-counts')?.innerText || '')";
const set=async(id,value)=>run(`{const node=document.querySelector('#${id}');node.value=${JSON.stringify(value)};node.dispatchEvent(new Event('change'));}`);
const openDetails=async()=>{
 await run("{const group=document.querySelector('#items>details');if(group)group.open=true;const card=document.querySelector('[data-vacancy=\"88001\"]');Array.from(card.children).find(e=>e.tagName==='DETAILS'&&e.querySelector('summary').textContent==='Details').open=true;}");
};
await wait(counts+".includes('Normal: 1 · Excluded by Skills: 1')");
assert.equal(await run("document.querySelector('#vacancy-skills').value"),'NORMAL');
assert.equal(await run("document.querySelector('#items [data-vacancy]').dataset.vacancy"),'88002');
await set('vacancy-sort','OLDEST');await set('vacancy-skills','EXCLUDED');
await wait("document.querySelector('#items [data-vacancy]')?.dataset.vacancy==='88001'");
assert.equal(await run("document.querySelector('#vacancy-sort').value"),'OLDEST');
assert.match(await run(counts),/Selected list total: 1/);
await openDetails();await wait("document.querySelector('#items').innerText.includes('Your assessment:')");
assert.match(await run("document.querySelector('#items').innerText"),/Excluded by Skills.*mandatory requirement/);
await shot('excluded-skills-details');console.log('PASS: partition/counts/current Details');
// Actual handler response is held, not replaced, to verify list race fencing.
await run("window.fixtureSessionRead=browserSession.read.bind(browserSession);browserSession.read=async(url,...args)=>{const response=await window.fixtureSessionRead(url,...args);const q=new URL(url,location.href).searchParams;if(!q.has('vacancyId')&&q.get('skills')==='NORMAL')await new Promise(resolve=>window.releaseOld=resolve);return response;}");
await set('vacancy-skills','NORMAL');await wait("typeof window.releaseOld==='function'");
await set('vacancy-skills','EXCLUDED');await wait("document.querySelector('#items [data-vacancy]')?.dataset.vacancy==='88001'");
await run("browserSession.read=window.fixtureSessionRead;window.releaseOld()");await pause(150);
assert.equal(await run("document.querySelector('#items [data-vacancy]').dataset.vacancy"),'88001');
// Local backend fixture transitions; no production writes or owner assessments.
const control=async action=>{const response=await fetch('http://127.0.0.1:8765/__fixture_skills?action='+action,{headers:{'X-Scenario-Key':'local-skills-only'}});assert.equal(response.status,200);return response.json();};
console.log('PASS: late authenticated response fence');
await control('replace_calculation');
await openDetails();await wait("document.querySelector('#items').innerText.includes('current calculation, not the earlier exclusion reason')");
await shot('updated-skills-reason');console.log('PASS: UPDATED current calculation evidence');
await run("document.querySelector('#vacancy-skills').dispatchEvent(new Event('change'))");
await wait("document.querySelector('#items [data-vacancy]')?.dataset.vacancy==='88001'");
await control('change_source');
await openDetails();await wait("document.querySelector('#items').innerText.includes('Current card refreshed; open Details')");
assert.equal(await run("Array.from(document.querySelectorAll('#items .comparison-entry')).length"),0);
await shot('changed-source-recovery');
await set('vacancy-skills','NORMAL');await wait(counts+".includes('Normal: 2 · Excluded by Skills: 0')");
await set('vacancy-skills','EXCLUDED');await wait(counts+".includes('Selected list total: 0')");
assert.equal(await run("document.querySelectorAll('#items article').length"),0);
assert.equal(await run("document.querySelector('#vacancy-status').value"),'ALL');
assert.deepEqual(errors,[]);
console.log('PASS: real handler/PostgreSQL NORMAL/EXCLUDED; counts/selected totals; unchanged sort/status; late-response fence; protected current/UPDATED Details; changed-source exact refetch; empty partition.');
await call('Page.close');ws.close();
})().catch(err=>{console.error(err.message);process.exitCode=1;}).finally(()=>{chrome.kill();server.kill();});
