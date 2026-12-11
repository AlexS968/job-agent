const {test} = require("node:test");
const assert = require("node:assert/strict");
const {createReadRecovery} = require("../lambda/read-recovery.js");
const reply = (status, code) => new Response(JSON.stringify({code}), {status});

test("confirmed resume then success uses safe status", async () => {
  const statuses = [];
  let attempts = 0;
  const recovery = createReadRecovery({delayMs: 1, status: (...args) => statuses.push(args),
    fetcher: async () => ++attempts === 1 ? reply(503, "DATABASE_RESUMING") : reply(200, "ok")});
  assert.equal((await recovery.read("/vacancies")).status, 200);
  assert.equal(attempts, 2);
  assert.ok(statuses.some(([active, waking]) => active && waking));
});

test("retry budget expires with generic failures", async () => {
  let time = 0;
  const statuses = [];
  const recovery = createReadRecovery({budgetMs: 20, delayMs: 1, now: () => time,
    status: (...args) => statuses.push(args), fetcher: async () => {
      time += 11;
      return reply(503, "READ_UNAVAILABLE");
    }});
  await assert.rejects(recovery.read("/quality"), /Loading timed out/);
  assert.ok(statuses.every(([, waking]) => !waking));
});

test("auth validation and permanent database failures stop", async () => {
  for (const [code, body] of [[401, ""], [403, ""], [400, ""], [413, "VACANCY_CARD_TOO_LARGE"],
                             [413, "VACANCY_METADATA_TOO_LARGE"], [422, ""], [500, "READ_FAILED"],
                             [502, "VACANCY_CARD_TOO_LARGE"], [503, "COHORT_UNAVAILABLE"]]) {
    let attempts = 0;
    const recovery = createReadRecovery({fetcher: async () => { attempts++; return reply(code, body); }});
    assert.equal((await recovery.read("/vacancies")).status, code);
    assert.equal(attempts, 1);
  }
});

test("cancellation aborts active reads and queued requests", async () => {
  let entered;
  const started = new Promise(resolve => { entered = resolve; });
  let attempts = 0;
  const recovery = createReadRecovery({fetcher: (url, options) => {
    attempts++;
    entered();
    return new Promise((resolve, reject) => options.signal.addEventListener("abort",
      () => reject(new DOMException("cancelled", "AbortError")), {once: true}));
  }});
  const first = recovery.read("/vacancies");
  const second = recovery.read("/linkedin");
  const checked = Promise.all([assert.rejects(first, {name: "AbortError"}),
    assert.rejects(second, {name: "AbortError"})]);
  await started;
  recovery.cancel();
  await checked;
  assert.equal(attempts, 1);
});

test("cancelled late responses and parsed bodies cannot replace new results", async () => {
  let finish, entered;
  const started = new Promise(resolve => { entered = resolve; });
  const recovery = createReadRecovery({fetcher: () => new Promise(resolve => { finish = resolve; entered(); })});
  const old = recovery.read("/source-report?days=30");
  const checked = assert.rejects(old, {name: "AbortError"});
  await started;
  recovery.cancel();
  finish(reply(200, "obsolete"));
  await checked;
  const fast = createReadRecovery({fetcher: async () => reply(200, "old")});
  const response = await fast.read("/market-analysis");
  fast.cancel();
  await assert.rejects(response.json(), {name: "AbortError"});
});


test("card/history reads stay independent while newer list reads supersede lists", async () => {
  let started;const entered=new Promise(resolve=>started=resolve);
  const calls=[];let active=0,maximum=0;
  const recovery=createReadRecovery({fetcher:async(url,options)=>{
    calls.push(url);active++;maximum=Math.max(maximum,active);
    try {
      if(calls.length===1)return await new Promise((resolve,reject)=>{
        started();
        options.signal.addEventListener("abort",()=>reject(new DOMException("cancelled","AbortError")),{once:true});
      });
      return reply(200,url);
    } finally {active--;}
  }});
  const old=recovery.read('/vacancies?offset=0');
  const rejected=assert.rejects(old,{name:'AbortError'});await entered;
  const detail=recovery.read('/vacancies?profile=alex-de&vacancyId=1');
  const other=recovery.read('/vacancies?profile=alex-de&vacancyId=2');
  const history=recovery.read('/vacancies?profile=alex-de&vacancyId=1&history=decisions');
  const next=recovery.read('/vacancies?offset=2');
  await rejected;
  for(const response of await Promise.all([detail,other,history,next]))assert.equal(response.status,200);
  assert.equal(maximum,1);assert.equal(calls.length,5);
});

test("cancel still aborts an active card read and queued history/list reads",async()=>{
  let started;const entered=new Promise(resolve=>started=resolve);let calls=0;
  const recovery=createReadRecovery({fetcher:async(url,options)=>{
    calls++;started();return new Promise((resolve,reject)=>options.signal.addEventListener('abort',
      ()=>reject(new DOMException('cancelled','AbortError')),{once:true}));
  }});
  const reads=[recovery.read('/vacancies?profile=alex-de&vacancyId=1'),
    recovery.read('/vacancies?profile=alex-de&vacancyId=1&history=decisions'),recovery.read('/vacancies?offset=2')];
  const checked=reads.map(p=>assert.rejects(p,{name:'AbortError'}));
  await entered;recovery.cancel();await Promise.all(checked);assert.equal(calls,1);
});


test("skills assessment/history survive a list refresh while stale skills lists are superseded",async()=>{
  let started;const entered=new Promise(resolve=>started=resolve);let calls=0,active=0,maximum=0;
  const recovery=createReadRecovery({fetcher:async(url,options)=>{
    calls++;active++;maximum=Math.max(maximum,active);
    try {
      if(calls===1)return await new Promise((resolve,reject)=>{started();options.signal.addEventListener('abort',()=>reject(new DOMException('cancelled','AbortError')),{once:true});});
      return reply(200,url);
    } finally {active--;}
  }});
  const old=recovery.read('/vacancies?view=skills&action=inventory');const rejected=assert.rejects(old,{name:'AbortError'});await entered;
  const editor=recovery.read('/vacancies?view=skills&action=assessment&skillId=synthetic');
  const history=recovery.read('/vacancies?view=skills&action=history&skillId=synthetic');
  const list=recovery.read('/vacancies?view=skills&action=demand&profile=ALL');
  await rejected;for(const response of await Promise.all([editor,history,list]))assert.equal(response.status,200);
  assert.equal(calls,4);assert.equal(maximum,1);
});
