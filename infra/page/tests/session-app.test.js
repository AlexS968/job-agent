/* Real browser-session.js + app.js. Only HTTP, DOM and retry waits are synthetic. */
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {randomUUID} = require('node:crypto');

class Element {
  constructor(tag='div') { this.tag=tag; this.children=[]; this._text=''; this.value='ALL'; this.listeners={}; this.dataset={}; }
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

async function page({realReads=false}={}) {
  const events=new Map();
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
      if(transport.vacancyReply) return transport.vacancyReply(url,options);
      return reply({profile:'alex-de',items:[card('Visible '+transport.session.subject)],total:1,nextOffset:null,skills:'NORMAL',skillsCounts:{normal:1,excluded:0}});
    }
    // Ancillary diagnostic data is irrelevant to these authority tests.
    return reply({},503);
  };
  const context=vm.createContext({document:{querySelector:node,querySelectorAll:()=>[],createElement:tag=>new Element(tag)},
    URL,URLSearchParams,TextEncoder,Response,AbortController,setTimeout,clearTimeout,queueMicrotask,
    sessionStorage:storage,crypto:{randomUUID},fetch,location:{href:'https://page.example.test/',hash:''},
    history:{replaceState(){}},window:{addEventListener:(name,handler)=>events.set(name,handler)},
    createReadRecovery:()=>({cancel(){},read:(url,options)=>fetch(url,options)})});
  const run=source=>vm.runInContext(source,context);
  if(realReads) {
    context.recoveryFetch=async(url,options)=>{
      const response=await fetch(url,options);
      return new Response(JSON.stringify(await response.json()),{status:response.status});
    };
    run(fs.readFileSync(path.join(__dirname,'../lambda/read-recovery.js'),'utf8'));
    run('const realRecovery=createReadRecovery; createReadRecovery=options=>realRecovery({...options,fetcher:recoveryFetch});');
  }
  run(fs.readFileSync(path.join(__dirname,'../lambda/browser-session.js'),'utf8'));
  // Preserve the real client/state machine; remove only wall-clock polling waits.
  run('const realSessionClient=createBrowserSession; createBrowserSession=options=>realSessionClient({...options,delay:async()=>{}});');
  run(fs.readFileSync(path.join(__dirname,'../lambda/app.js'),'utf8'));
  run('for (const control of Object.values(vacancyControls)) document.querySelector("#"+control.id).value=control.initial;');
  await settle();
  assert.match(node('#items').textContent,/Visible owner-a/);
  return {context,run,node,storage,transport,events};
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


test('same-authority focus preserves the actual draft, reasons and open Details',async()=>{
  const p=await page();
  const original=p.node('#items').children[0];
  const details=original.children.find(n=>n.tag==='details' && n.children[0].textContent==='Details');
  const decide=original.children.find(n=>n.tag==='details' && n.children[0].textContent==='Decide');
  const form=decide.children[1], choice=form.children.find(n=>n.tag==='label').children[0];
  choice.value='NEED_MORE_INFO';choice.listeners.change();decide.open=true;
  const checks=form.children.find(n=>n.tag==='fieldset').children.filter(n=>n.tag==='label').map(n=>n.children[0]);
  checks[1].checked=true;checks[2].checked=true;
  details.open=true;await details.listeners.toggle();
  p.transport.vacancyReply=()=>{throw Error('Focus must not reload the list');};
  await p.events.get('focus')();await settle();
  assert.equal(p.node('#items').children[0],original);
  assert.equal(choice.value,'NEED_MORE_INFO');
  assert.deepEqual(checks.filter(n=>n.checked).map(n=>n.value),['SALARY_UNKNOWN','REMOTE_POLICY_UNKNOWN']);
  assert.equal(details.open,true);assert.equal(decide.open,true);
  assert.equal(p.storage.length,0);assert.equal(p.transport.posts.length,0);
});

test('same-authority focus preserves an opened saved-request recovery card',async()=>{
  const p=await page();retain(p);p.run('renderPendingDecisions()');
  await p.node('#pending-decision-controls').children[0].listeners.click();
  const recovery=p.node('#pending-decision-card').children[0];assert.ok(recovery);
  p.transport.vacancyReply=()=>{throw Error('Focus must not reload recovery');};
  await p.events.get('focus')();await settle();
  assert.equal(p.node('#pending-decision-card').children[0],recovery);
  assert.equal(p.storage.length,1);assert.equal(p.transport.posts.length,0);
});

test('focus still clears private views on ended or replaced authority',async t=>{
  for(const kind of ['ended','other-owner','same-owner-replacement']) await t.test(kind,async()=>{
    const p=await page();retain(p);p.run('renderPendingDecisions()');
    await p.node('#pending-decision-controls').children[0].listeners.click();
    const old=p.node('#items').children[0], oldRecovery=p.node('#pending-decision-card').children[0];
    const oldEpoch=p.run('sessionEpoch');
    p.transport.session=kind==='ended'?{state:'ENDED'}:
      metadata(kind==='other-owner'?'owner-b':'owner-a','replacement-session');
    await p.events.get('focus')();await settle();
    assert.notEqual(p.node('#items').children[0],old);
    assert.notEqual(p.node('#pending-decision-card').children[0],oldRecovery);
    assert.equal(p.storage.length,1);assert.equal(p.transport.posts.length,0);
    if(kind==='ended') {assert.equal(p.run('sessionEpoch'),undefined);assert.equal(p.node('#items').children.length,0);}
    else {assert.notEqual(p.run('sessionEpoch'),oldEpoch);assert.match(p.node('#items').textContent,kind==='other-owner'?/Visible owner-b/:/Visible owner-a/);}
  });
});

test('real app Details reads complete independently of another card and pending Next',async()=>{
  const p=await page({realReads:true});
  const first=card('First card'),second={...card('Second card'),vacancyId:2};
  first.detailsAvailable=true;second.detailsAvailable=true;
  p.context.testCards=[first,second];
  p.run('items.replaceChildren(...testCards.map(item=>renderVacancy(item,"alex-de"))); nextOffset=2;');
  const disclosures=p.node('#items').children.map(c=>c.children.find(n=>n.tag==='details' && n.children[0].textContent==='Details'));
  let releaseNext;const calls=[];
  p.transport.vacancyReply=(url)=>{
    calls.push(url);const query=new URL(url,'https://example.test').searchParams;
    if(!query.has('vacancyId'))return new Promise(resolve=>{releaseNext=()=>resolve(reply({profile:'alex-de',items:[{...card('Next page'),vacancyId:3}],total:3,nextOffset:null,skills:'NORMAL',skillsCounts:{normal:3,excluded:0}}));});
    const id=Number(query.get('vacancyId'));
    return reply({profile:'alex-de',items:[{...(id===1?first:second),descriptionExcerpt:'Stored details '+id}],nextOffset:null});
  };
  const next=p.node('#more').listeners.click();await settle();assert.equal(typeof releaseNext,'function');
  const reads=disclosures.map(d=>{d.open=true;return d.listeners.toggle();});
  await settle();releaseNext();await Promise.all([next,...reads]);await settle();
  assert.match(p.node('#items').textContent,/Next page/);
  assert.doesNotMatch(p.node('#state').textContent,/could not be loaded|Loading/);
  for(let i=0;i<2;i++)assert.match(disclosures[i].textContent,new RegExp('Stored details '+(i+1)));
  assert.equal(calls.length,3);assert.equal(p.transport.posts.length,0);
});


test('skills writes reuse real session/CSRF client and remain pending after authorization failure',async()=>{
  const p=await page();p.context.location.hash='#skills';
  p.transport.vacancyReply=async()=>reply({items:[],nextOffset:null,inventoryRevision:'00000000-0000-0000-0000-000000000000',dictionaryVersion:'dictionary-b-v1'});
  p.transport.writeReply=async options=>{assert.equal(options.headers['X-CSRF-Token'],'session-a');assert.equal(options.credentials,'same-origin');return reply({},403);};
  p.run(`const skillsTestRequest={action:'skills_inventory',requestId:'11111111-1111-4111-8111-111111111111',profile:'alex-de',expectedRevision:'00000000-0000-0000-0000-000000000000',skillId:'78efb7c7-e1dd-4cfe-ae1f-a886914b2138',payload:{level:'GOOD',years:null,version:null,languageLevel:null,qualificationConfirmed:null,evidence:'Synthetic',from:[],dictionaryVersion:'dictionary-b-v1'}};sealSkillRequest(feedbackOwner,skillsTestRequest);`);
  await p.run('sendSkillRequest(skillsTestRequest)');assert.equal(p.transport.posts.length,1);assert.ok(p.run('readSkillPending()'));
  assert.match(p.node('#skills-state').textContent,/not authorized/);
});


test('ending the real session clears skills evidence but retains its sealed request',async()=>{
  const p=await page();p.context.location.hash='#skills';
  p.node('#skills-results').append('Synthetic private inventory evidence');p.node('#skills-editor').append('Synthetic private draft');
  p.run(`sealSkillRequest(feedbackOwner,{action:'skills_inventory',requestId:'11111111-1111-4111-8111-111111111111',profile:'alex-de',expectedRevision:'00000000-0000-0000-0000-000000000000',skillId:'78efb7c7-e1dd-4cfe-ae1f-a886914b2138',payload:{level:'GOOD',years:null,version:null,languageLevel:null,qualificationConfirmed:null,evidence:'Synthetic',from:[],dictionaryVersion:'dictionary-b-v1'}});browserSession.invalidate();`);
  assert.equal(p.node('#skills-results').textContent,'');assert.equal(p.node('#skills-editor').textContent,'');assert.equal(p.node('#skills-view').hidden,true);
  assert.equal([...p.storage.data.keys()].filter(k=>k.startsWith('job-agent-skills-pending-v1:')).length,1);
});
