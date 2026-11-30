/* Real browser-session.js + app.js. Only HTTP, DOM and retry waits are synthetic. */
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {randomUUID} = require('node:crypto');

class Element {
  constructor(tag='div') { this.tag=tag; this.children=[]; this._text=''; this.value='ALL'; this.listeners={}; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children=items; }
  set textContent(value) { this._text=value; this.children=[]; }
  get textContent() { return this._text+this.children.map(c=>c.textContent??c).join(' '); }
  setAttribute() {}
  get selectedOptions() { return [{textContent:this.value}]; }
  addEventListener(name, handler) { this.listeners[name]=handler; }
}
class Storage {
  constructor() { this.data=new Map(); }
  get length() { return this.data.size; }
  key(index) { return [...this.data.keys()][index]??null; }
  getItem(key) { return this.data.get(key)??null; }
  setItem(key,value) { this.data.set(key,value); }
  removeItem(key) { this.data.delete(key); }
}
const reply=(body,status=200)=>({ok:status>=200&&status<300,status,json:async()=>body});
const tick=()=>new Promise(resolve=>setImmediate(resolve));
async function settle() { await tick(); await tick(); }
const namespace=subject=>JSON.stringify(['https://issuer.example.test',subject]);
const metadata=(subject,csrf)=>({state:'ACTIVE',issuer:'https://issuer.example.test',subject,csrf,
  expires:Math.floor(Date.now()/1000)+7200});
const card=title=>({vacancyId:1,title,source:'HIMALAYAS',url:'https://example.test/job',
  reasons:[],unknowns:[],ownerDecision:null,reviewed:false,
  reviewContext:{version:'review-v1',hash:'a'.repeat(64)},
  explanation:{decisionLabel:'No current assessment',assessment:'Assessment unavailable.',
    relevance:'Stored role evidence.',questions:[],exclusions:[],nextAction:'Inspect the posting.'}});

async function page() {
  const nodes=new Map();
  const node=key=>{ if(!nodes.has(key)) nodes.set(key,new Element()); return nodes.get(key); };
  const storage=new Storage();
  const transport={session:metadata('owner-a','session-a'),posts:[],refreshes:0,
    sessionReply:null,refreshReply:null,vacancyReply:null,writeReply:null,logoutReply:null};
  const fetch=async(url,options={})=>{
    if(url==='/config') return reply({feedbackEnabled:true});
    if(url==='/session') return transport.sessionReply?transport.sessionReply():reply({...transport.session});
    if(url==='/logout') return transport.logoutReply?transport.logoutReply():reply({state:'ENDED'});
    if(url==='/auth/refresh') { transport.refreshes++; return transport.refreshReply(); }
    if(url==='/feedback') {
      transport.posts.push(JSON.parse(options.body));
      return transport.writeReply?transport.writeReply(options):reply({},503);
    }
    if(url.startsWith('/vacancies')) {
      if(transport.vacancyReply) return transport.vacancyReply();
      return reply({profile:'alex-de',items:[card('Visible '+transport.session.subject)],total:1,nextOffset:null});
    }
    // Ancillary diagnostic data is irrelevant to these authority tests.
    return reply({},503);
  };
  const context=vm.createContext({document:{querySelector:node,querySelectorAll:()=>[],createElement:tag=>new Element(tag)},
    URL,URLSearchParams,AbortController,setTimeout,clearTimeout,queueMicrotask,
    sessionStorage:storage,crypto:{randomUUID},fetch,location:{href:'https://page.example.test/',hash:''},
    history:{replaceState(){}},window:{addEventListener(){}},
    createReadRecovery:()=>({cancel(){},read:(url,options)=>fetch(url,options)})});
  const run=source=>vm.runInContext(source,context);
  run(fs.readFileSync(path.join(__dirname,'../lambda/browser-session.js'),'utf8'));
  // Preserve the real client/state machine; remove only wall-clock polling waits.
  run('const realSessionClient=createBrowserSession; createBrowserSession=options=>realSessionClient({...options,delay:async()=>{}});');
  run(fs.readFileSync(path.join(__dirname,'../lambda/app.js'),'utf8'));
  run('for (const control of Object.values(vacancyControls)) document.querySelector("#"+control.id).value=control.initial;');
  await settle();
  assert.match(node('#items').textContent,/Visible owner-a/);
  return {context,run,node,storage,transport};
}
function retain(p) {
  p.run('retainPendingDecision(feedbackOwner,{requestId:"00000000-0000-4000-8000-000000000001",profile:"alex-de",vacancyId:1,context:{version:"review-v1",hash:"'+'a'.repeat(64)+'"},decision:"INTERESTED",reason:null})');
}
function editor(p) {
  p.context.reviewCard=card('Visible owner-a');
  return p.run('feedbackEditor(reviewCard,"alex-de")');
}
async function clickSave(section) {
  const select=section.children.find(n=>n.tag==='label').children[0];
  select.value='INTERESTED';select.listeners.change();
  await section.children.find(n=>n.tag==='button').listeners.click();
}

test('ordinary write reconciliation replaces owner namespace without posting the old decision',async()=>{
  const p=await page();
  const old=editor(p);retain(p);
  const original=[...p.storage.data.values()];
  p.transport.session=metadata('owner-b','session-b');
  await clickSave(old);await settle();
  assert.equal(p.transport.posts.length,0);
  assert.equal(p.run('feedbackOwner'),namespace('owner-b'));
  assert.match(p.node('#items').textContent,/Visible owner-b/);
  assert.doesNotMatch(p.node('#items').textContent,/Visible owner-a/);
  assert.deepEqual([...p.storage.data.values()],original);
  assert.equal(p.node('#pending-decisions').hidden,true);
});

test('old late read cannot render after ordinary reconciliation changes owner',async()=>{
  const p=await page();
  let release;
  p.transport.vacancyReply=()=>{
    p.transport.vacancyReply=null;
    return new Promise(resolve=>{release=resolve;});
  };
  const oldRead=p.run('load()');await settle();
  assert.equal(typeof release,'function');
  p.transport.session=metadata('owner-b','session-b');
  await p.run('loadQuality()');await settle();
  release(reply({items:[card('Obsolete owner-a response')],total:1,nextOffset:null}));
  await oldRead;await settle();
  assert.match(p.node('#items').textContent,/Visible owner-b/);
  assert.doesNotMatch(p.node('#items').textContent,/Obsolete/);
});

test('same-owner new session fences a late save without clearing its unresolved UUID',async()=>{
  const p=await page();
  const oldEpoch=p.run('sessionEpoch');
  let release;
  p.transport.writeReply=()=>({ok:true,status:200,json:()=>new Promise(resolve=>{release=resolve;})});
  const save=clickSave(editor(p));await settle();
  assert.equal(p.transport.posts.length,1);
  const retained=[...p.storage.data.values()];
  p.transport.session={...p.transport.session,csrf:'replacement-same-owner'};
  await p.run('loadQuality()');await settle();
  assert.notEqual(p.run('sessionEpoch'),oldEpoch);
  assert.equal(p.run('feedbackOwner'),namespace('owner-a'));
  const submitted=p.transport.posts[0];
  release({feedbackId:7,reviewed:true,decision:submitted.decision,reason:submitted.reason,context:submitted.context});
  await save;await settle();
  assert.equal(p.transport.posts.length,1);
  assert.deepEqual([...p.storage.data.values()],retained);
});

test('late same-owner bootstrap cannot restore the page after logout',async()=>{
  const p=await page();retain(p);
  const replacement={...p.transport.session,csrf:'replacement-same-owner'};
  let release,held=false;
  p.transport.sessionReply=()=>{
    if(!held){held=true;return new Promise(resolve=>{release=resolve;});}
    return reply(replacement);
  };
  const pending=p.run('loadQuality()');await settle();
  assert.equal(typeof release,'function');
  await p.node('#signout').listeners.click();
  release(reply(replacement));await pending;await settle();
  assert.equal(p.node('#items').children.length,0);
  assert.equal(p.run('feedbackOwner'),undefined);
  assert.equal(p.node('#signin').hidden,false);
  assert.equal(p.storage.length,1);
  assert.equal(p.transport.posts.length,0);
});

test('terminal refresh responses reconcile authority and clear populated private UI',async t=>{
  for(const code of ['SESSION_ENDED','PROVIDER_REJECTED','REAUTHENTICATE']) await t.test(code,async()=>{
    const p=await page();retain(p);
    const retained=[...p.storage.data.values()];
    p.transport.session={...p.transport.session,state:'REFRESH_REQUIRED'};
    p.transport.refreshReply=()=>{
      p.transport.session={state:code==='REAUTHENTICATE'?'REAUTHENTICATE':'ENDED'};
      return reply({code},401);
    };
    await p.run('loadQuality()');await settle();
    assert.equal(p.node('#items').children.length,0);
    assert.equal(p.node('#signin').hidden,false);
    assert.equal(p.run('feedbackOwner'),undefined);
    assert.deepEqual([...p.storage.data.values()],retained);
    assert.equal(p.transport.posts.length,0);
  });
});

test('transient refresh/storage failure preserves private authority and pending decisions',async()=>{
  const p=await page();retain(p);
  let failed=false;
  p.transport.sessionReply=()=>failed?reply({code:'SESSION_UNAVAILABLE'},503):reply({...p.transport.session,state:'REFRESH_REQUIRED'});
  p.transport.refreshReply=()=>{failed=true;return reply({code:'SESSION_UNAVAILABLE'},503);};
  await p.run('loadQuality()');await settle();
  assert.match(p.node('#items').textContent,/Visible owner-a/);
  assert.equal(p.run('feedbackOwner'),namespace('owner-a'));
  assert.equal(p.storage.length,1);
  assert.equal(p.transport.posts.length,0);
  assert.match(p.node('#quality-state').textContent,/temporarily unavailable/);
  assert.equal(p.node('#signin').hidden,true);
});

test('busy refresh uses bounded status polls, keeps the populated page and never reports permanent sign-in failure',async()=>{
  const p=await page();retain(p);
  let polls=0;
  p.transport.sessionReply=()=>{polls++;return reply({...p.transport.session,state:'REFRESH_REQUIRED'});};
  p.transport.refreshReply=()=>reply({code:'REFRESH_IN_PROGRESS'},409);
  await p.run('loadQuality()');await settle();
  assert.equal(p.transport.refreshes,1);
  assert.equal(polls,5); // Initial bootstrap, authoritative result check, three polls.
  assert.match(p.node('#quality-state').textContent,/Another tab is refreshing access/);
  assert.match(p.node('#items').textContent,/Visible owner-a/);
  assert.equal(p.node('#signin').hidden,true);
  assert.equal(p.storage.length,1);
  assert.equal(p.transport.posts.length,0);
});

test('a terminal-looking reply followed by unavailable authority is not claimed as logout',async()=>{
  const p=await page();
  let refreshDone=false;
  p.transport.sessionReply=()=>refreshDone?reply({},503):reply({...p.transport.session,state:'REFRESH_REQUIRED'});
  p.transport.refreshReply=()=>{refreshDone=true;return reply({code:'SESSION_ENDED'},401);};
  await p.run('loadQuality()');await settle();
  assert.match(p.node('#items').textContent,/Visible owner-a/);
  assert.equal(p.run('feedbackOwner'),namespace('owner-a'));
  assert.match(p.node('#quality-state').textContent,/temporarily unavailable/);
  assert.equal(p.node('#signin').hidden,true);
});
