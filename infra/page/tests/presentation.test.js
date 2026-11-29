const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

class Element {
  constructor(tag = "div") { this.tag = tag; this.children = []; this._text = ""; this.value = "ALL"; this.listeners = {}; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  set textContent(value) { this._text = value; this.children = []; }
  get textContent() { return this._text + this.children.map(c => c.textContent ?? c).join(" "); }
  setAttribute() {}
  addEventListener(name, callback) { this.listeners[name] = callback; }
}
class SessionStore {
  constructor() { this.data = new Map(); }
  get length() { return this.data.size; }
  key(index) { return [...this.data.keys()][index] ?? null; }
  getItem(key) { return this.data.get(key) ?? null; }
  setItem(key, value) { this.data.set(key, value); }
  removeItem(key) { this.data.delete(key); }
}
function app(storage = new SessionStore(), owner = "synthetic-owner") {
  const elements = new Map();
  const document = {querySelector: key => {
    if (!elements.has(key)) elements.set(key, new Element());
    return elements.get(key);
  }, querySelectorAll: () => [], createElement: tag => new Element(tag)};
  const context = vm.createContext({document, URL, URLSearchParams, sessionStorage: storage,
    atob: value => Buffer.from(value,"base64").toString("binary"),
    location: {href: "https://example.test/", hash: ""}, window: {addEventListener() {}},
    fetch: async () => ({ok: true, json: async () => ({feedbackEnabled: false})}),
    createReadRecovery: () => ({cancel() {}, read() { throw Error("Unexpected read"); }})});
  vm.runInContext(fs.readFileSync(path.join(__dirname, "../lambda/app.js"), "utf8"), context);
  context.sessionOwner = JSON.stringify(["https://synthetic-issuer.test", owner]);
  vm.runInContext("config = {feedbackEnabled: true}; feedbackOwner = sessionOwner; token = 'synthetic-access-token';", context);
  return context;
}
const vacancy = {vacancyId: 1, title: "Synthetic Java Engineer", employer: "Synthetic employer",
  source: "HIMALAYAS", url: "https://himalayas.app/jobs/fixture", applicationUrl: "https://example.test/apply",
  advertisedDirection: "REMOTE_EUROPE", recommended: false, ownerDecision: "NEED_MORE_INFO",
  ownerReason: "SALARY_UNKNOWN", feedbackEvaluationId: 2, evaluationId: null, earlierDecisionContext: true,
  explanation: {decisionLabel: "No current assessment", assessment: "An earlier assessment is stale.",
    relevance: "Stored Java/backend evidence supports role relevance.",
    questions: ["Salary is not stated — ask the employer."], exclusions: [],
    nextAction: "Inspect the posting and check permission to work from Austria."}};

test("card preserves attribution, actionable uncertainty and distinct owner judgment", () => {
  const context = app();
  context.item = vacancy;
  const card = vm.runInContext('renderVacancy(item, "alex-at")', context);
  const text = card.textContent;
  assert.match(text, /Himalayas/);
  assert.match(text, /Remote Europe/);
  assert.match(text, /Application assessment: No current assessment/);
  assert.match(text, /ask the employer/);
  assert.match(text, /Your decision.*need more info.*earlier or legacy context/);
  assert.doesNotMatch(text, /ROLE_NOT_ESTABLISHED|SALARY_UNKNOWN|Reasons: none|Role: unknown/);
  assert.equal(card.children[0].children[0].href, vacancy.url);
  assert.equal(card.children.find(c => c.tag === "a").href, vacancy.applicationUrl);
  assert.doesNotMatch(text, /Save decision/); // No write against a missing/stale assessment.
});

test("a missing refreshed posting link stays explicit and cannot invent a recommendation", () => {
  const context = app();
  context.item = {...vacancy, url: null, applicationUrl: null, advertisedDirection: "UNKNOWN"};
  const card = vm.runInContext('renderVacancy(item, "alex-de")', context);
  assert.equal(card.children[0].textContent, vacancy.title);
  assert.match(card.textContent, /Posting link is unavailable/);
  assert.match(card.textContent, /not personal work authorization/);
  assert.equal(card.children.filter(c => c.tag === "a").length, 0);
});


test("budget notice is owner-readable, distinct from live balance, and rendering never requests payment", () => {
  const context=app();
  context.status={pending:12,oldestPendingAt:"2026-11-20T10:00:00Z",heldRecords:30,
    checkpoint:{providerConfirmedLeft:4993,confirmedAt:"2026-11-28T10:00:00Z"},
    notices:[{reason:"BUDGET_EXHAUSTED"}]};
  const section=vm.runInContext("renderEnrichmentStatus(status)",context);
  assert.match(section.textContent,/waiting: 12/);
  assert.match(section.textContent,/2026-11-20/);
  assert.match(section.textContent,/explicitly approve a bounded paid allowance/);
  assert.match(section.textContent,/not a live balance/);
  assert.doesNotMatch(section.textContent,/BUDGET_EXHAUSTED|payment method|Bearer/);
  const again=vm.runInContext("renderEnrichmentStatus(status)",context);
  assert.equal(section.textContent,again.textContent);
  assert.equal(section.children.length,again.children.length);
});

test("summary fallback is labeled rather than advertised as the full posting", () => {
  const context=app();
  context.item={...vacancy,source:"LINKEDIN",descriptionExcerpt:"Java backend summary",descriptionSource:"SUMMARY_FALLBACK",
    acquisitionStatus:"ACQUIRED",acquiredAt:"2026-11-28T12:00:00Z",datePrecision:"UNKNOWN"};
  const card=vm.runInContext('renderVacancy(item,"alex-de")',context);
  assert.match(card.textContent,/full description unavailable/);
  assert.match(card.textContent,/Publication date unknown/);
  assert.doesNotMatch(card.textContent,/<script>/);
});

test("source report shows historical evidence and unknown assessment separately from explicit rejection", () => {
  const context=app();
  context.entry={vacancies:7,candidates:2,shortlistDe:0,shortlistAt:0,channelOnly:7,
    candidateV3:1,candidateLegacyV2:1,candidateReview:1,notCandidate:2,candidateUnknown:2};
  const row=vm.runInContext('reportRow(entry,"LinkedIn")',context);
  assert.match(row.textContent,/historical compatible v2 evidence: 1/);
  assert.match(row.textContent,/explicit current-policy non-candidates: 2/);
  assert.match(row.textContent,/unknown or incompatible evidence: 2/);
});


test("LinkedIn role-location evidence remains visible before a review context is loaded", () => {
  const context=app();
  context.item={...vacancy,source:"LINKEDIN",recommended:true,evaluationId:7,
    explanation:{...vacancy.explanation,countryEvidence:"source 42, location: Role work location: Berlin, Germany"}};
  const card=vm.runInContext('renderVacancy(item,"alex-de")',context);
  assert.match(card.textContent,/Role work-location evidence: source 42/);
  assert.match(card.textContent,/Berlin, Germany/);
  assert.doesNotMatch(card.textContent,/Save decision/);
});


test("all sources and assessment states can save an independent owner decision", async () => {
  for (const source of ["LINKEDIN","HIMALAYAS","CAREER_BOARDS"]) {
    for (const state of ["CURRENT","STALE","NOT_EVALUATED","INPUT_REFRESH_REQUIRED"]) {
      const context=app(); const requests=[];
      context.crypto={randomUUID:()=>"00000000-0000-4000-8000-000000000001"};
      context.item={...vacancy,source,evaluationState:state,reviewed:false,ownerDecision:null,recommended:false,
        reviewContext:{version:"review-v1",hash:"a".repeat(64)}};
      context.fetch=async (_url,options)=>{requests.push(JSON.parse(options.body));return {ok:true,json:async()=>({feedbackId:5,decision:"INTERESTED",reason:null,reviewed:true,context:requests[0].context})};};
      const section=vm.runInContext('feedbackEditor(item,"alex-at")',context);
      const choice=section.children.find(c=>c.tag==="label").children[0];
      choice.value="INTERESTED"; choice.listeners.change();
      await section.children.find(c=>c.tag==="button").listeners.click();
      assert.match(section.textContent,/Decision saved/);
      assert.equal(context.item.reviewed,true);
      assert.equal(context.item.recommended,false);
      assert.equal(requests[0].profile,"alex-at");
      assert.equal(requests[0].evaluationId,undefined);
      assert.equal(requests[0].context.hash,context.item.reviewContext.hash);
    }
  }
});

test("uncertain save retains exact request and does not mark a card reviewed", async () => {
  const context=app(); const sent=[];let attempts=0;
  context.crypto={randomUUID:()=>"00000000-0000-4000-8000-000000000002"};
  context.item={...vacancy,ownerDecision:null,reviewed:false,reviewContext:{version:"review-v1",hash:"b".repeat(64)}};
  context.fetch=async (_url,options)=>{sent.push(options.body);if(attempts++===0)throw Error("Response lost");
    return {ok:true,json:async()=>({feedbackId:6,decision:"NEED_MORE_INFO",reason:"SALARY_UNKNOWN",reviewed:true,context:JSON.parse(sent[0]).context})};};
  const section=vm.runInContext('feedbackEditor(item,"alex-de")',context);
  const selects=section.children.filter(c=>c.tag==="label").map(c=>c.children[0]);
  selects[0].value="NEED_MORE_INFO";selects[0].listeners.change();selects[1].value="SALARY_UNKNOWN";
  const button=section.children.find(c=>c.tag==="button");
  await button.listeners.click();assert.equal(context.item.reviewed,false);
  assert.equal(selects[0].disabled,true);assert.equal(selects[1].disabled,true);
  await button.listeners.click();assert.equal(sent[0],sent[1]);assert.equal(context.item.reviewed,true);
  assert.equal(selects[0].disabled,false);
});

test("a changed-context rejection remains unreviewed and requests reload", async () => {
  const context=app();context.crypto={randomUUID:()=>"00000000-0000-4000-8000-000000000003"};
  context.item={...vacancy,ownerDecision:null,reviewed:false,reviewContext:{version:"review-v1",hash:"c".repeat(64)}};
  context.fetch=async()=>({ok:false,status:409});
  const section=vm.runInContext('feedbackEditor(item,"alex-de")',context);
  const choice=section.children.find(c=>c.tag==="label").children[0];choice.value="INTERESTED";choice.listeners.change();
  await section.children.find(c=>c.tag==="button").listeners.click();
  assert.equal(context.item.reviewed,false);assert.match(section.textContent,/Resolve the original request/);
});


function decisionItem(overrides = {}) {
  return {...vacancy,ownerDecision:null,reviewed:false,
    reviewContext:{version:"review-v1",hash:"d".repeat(64)},...overrides};
}
function editor(context, item, profile = "alex-de") {
  context.item = item;
  return vm.runInContext(`feedbackEditor(item, "${profile}")`,context);
}
function choose(section, decision="INTERESTED", reason="") {
  const selects=section.children.filter(c=>c.tag==="label").map(c=>c.children[0]);
  selects[0].value=decision; selects[0].listeners.change(); selects[1].value=reason;
}
const click = section => section.children.find(c=>c.tag==="button").listeners.click();
const uuid = value => "00000000-0000-4000-8000-" + value.toString(16).padStart(12,"0");
function success(payload) {
  return {ok:true,json:async()=>({feedbackId:23,decision:payload.decision,reason:payload.reason,
    context:payload.context,reviewed:true})};
}

test("uncertain request survives editor, list and full page recreation with exact replay", async () => {
  const storage=new SessionStore();const sent=[];let generated=0;
  const first=app(storage); first.crypto={randomUUID:()=>uuid(++generated)};
  first.fetch=async(_url,options)=>{sent.push(options.body);throw Error("Response lost");};
  const initial=decisionItem();const section=editor(first,initial);
  choose(section,"NEED_MORE_INFO","SALARY_UNKNOWN");await click(section);
  assert.equal(initial.reviewed,false);assert.equal(storage.length,1);
  const rebuilt=editor(first,decisionItem());
  assert.match(rebuilt.textContent,/Retry saved request/);await click(rebuilt);
  assert.equal(generated,1);assert.equal(sent[0],sent[1]);
  const reloaded=app(storage);reloaded.crypto={randomUUID:()=>{throw Error("Must reuse saved UUID");}};
  reloaded.fetch=async(_url,options)=>{sent.push(options.body);return success(JSON.parse(options.body));};
  const changedCard=decisionItem({reviewContext:{version:"review-v1",hash:"e".repeat(64)}});
  const restored=editor(reloaded,changedCard);await click(restored);
  assert.equal(sent[0],sent[2]);assert.equal(changedCard.reviewed,true);
  assert.equal(changedCard.earlierDecisionContext,true);assert.equal(storage.length,0);
  assert.match(restored.textContent,/recorded for an earlier context/);
});

test("pending requests are isolated by owner, profile and vacancy and resolve individually", async () => {
  const storage=new SessionStore();const sent=[];let generated=0;
  async function fail(context, profile, id, decision) {
    context.crypto={randomUUID:()=>uuid(++generated)};
    context.fetch=async(_url,options)=>{sent.push(options.body);throw Error("Response lost");};
    const section=editor(context,decisionItem({vacancyId:id}),profile);choose(section,decision);
    await click(section);return section;
  }
  const ownerA=app(storage,"owner-a");
  await fail(ownerA,"alex-de",1,"INTERESTED");
  const at=await fail(ownerA,"alex-at",1,"INTERESTED");
  assert.equal(JSON.parse(sent[0]).profile,"alex-de");assert.equal(JSON.parse(sent[1]).profile,"alex-at");
  const ownerB=app(storage,"owner-b");
  const b=editor(ownerB,decisionItem());assert.doesNotMatch(b.textContent,/Retry saved request/);
  await fail(ownerB,"alex-de",1,"INTERESTED");
  await fail(ownerA,"alex-de",2,"INTERESTED");assert.equal(storage.length,4);
  const before=[...storage.data.values()];
  ownerA.fetch=async(_url,options)=>success(JSON.parse(options.body));
  await click(editor(ownerA,decisionItem()));
  assert.equal(storage.length,3);assert.equal(storage.data.has([...storage.data.keys()].find(k=>k.includes("owner-b"))),true);
  for (const payload of before.slice(1)) assert.ok([...storage.data.values()].includes(payload));
  assert.match(at.textContent,/saved request|Saving|Response lost/);
  assert.doesNotMatch([...storage.data].flat().join(" "),/synthetic-access-token|Bearer|Authorization/);
});

test("owner switch prevents an obsolete editor from replaying another owner's saved request", async () => {
  const storage=new SessionStore();const context=app(storage,"owner-a");let sent=0;
  context.crypto={randomUUID:()=>uuid(40)};
  context.fetch=async()=>{sent++;throw Error("Response lost");};
  const card=decisionItem({reviewed:true});const section=editor(context,card);choose(section);await click(section);
  assert.equal(card.reviewed,true); // A failed new save does not erase a prior confirmed decision.
  vm.runInContext('feedbackOwner=JSON.stringify(["https://synthetic-issuer.test","owner-b"]);',context);
  await click(section);assert.equal(sent,1);assert.equal(storage.length,1);
  assert.match(section.textContent,/original owner/);
});

test("bounded storage never evicts unresolved decisions or sends before retaining", async () => {
  const storage=new SessionStore();const context=app(storage);
  for(let id=1;id<=20;id++) {
    context.payload={requestId:uuid(id),profile:"alex-de",vacancyId:id,context:{version:"review-v1",hash:"f".repeat(64)},decision:"INTERESTED",reason:null};
    vm.runInContext('retainPendingDecision(feedbackOwner,payload)',context);
  }
  const before=[...storage.data];let sent=0;context.crypto={randomUUID:()=>uuid(21)};
  context.fetch=async()=>{sent++;throw Error("Must not send");};
  const card=decisionItem({vacancyId:21});const section=editor(context,card);choose(section);await click(section);
  assert.equal(sent,0);assert.equal(card.reviewed,false);assert.deepEqual([...storage.data],before);
  assert.match(section.textContent,/capacity reached/);
  const unavailable=new SessionStore();unavailable.setItem=()=>{throw Error("Storage unavailable");};
  const blocked=app(unavailable);blocked.crypto={randomUUID:()=>uuid(22)};blocked.fetch=context.fetch;
  const second=editor(blocked,decisionItem());choose(second);await click(second);assert.equal(sent,0);
  assert.match(second.textContent,/no request was sent/);
});

test("pending owner namespace comes from issuer and subject without retaining the token", () => {
  const context=app();
  context.jwt="header."+Buffer.from(JSON.stringify({iss:"https://synthetic-issuer.test",sub:"owner-a"})).toString("base64url")+".signature";
  const owner=vm.runInContext('pendingOwnerFromToken(jwt)',context);
  assert.deepEqual(JSON.parse(owner),["https://synthetic-issuer.test","owner-a"]);
  assert.equal(context.sessionStorage.length,0);
  assert.throws(()=>vm.runInContext('pendingOwnerFromToken("not-a-token")',context),/Sign-in identity/);
});


test("a late success cannot clear a different pending UUID created by another editor", async () => {
  const storage=new SessionStore();const context=app(storage);let complete;
  context.crypto={randomUUID:()=>uuid(50)};
  context.fetch=async()=>new Promise(resolve=>{complete=resolve;});
  const section=editor(context,decisionItem());choose(section);const saving=click(section);
  const original=JSON.parse([...storage.data.values()][0]);
  // Another editor confirmed this request, then retained a genuinely new decision.
  context.original=original;
  vm.runInContext('clearResolvedDecision(feedbackOwner,original)',context);
  context.replacement={...original,requestId:uuid(51),decision:"NOT_INTERESTED",reason:"ROLE_MISMATCH"};
  vm.runInContext('retainPendingDecision(feedbackOwner,replacement)',context);
  complete(success(original));await saving;
  assert.equal(storage.length,1);assert.equal(JSON.parse([...storage.data.values()][0]).requestId,uuid(51));
  assert.match(section.textContent,/Retry saved request/);
});

test("409 refreshes context and latest decision before explicit exact-request retirement", async () => {
  const storage = new SessionStore(); const context = app(storage); let generated = 0;
  context.crypto = {randomUUID: () => uuid(++generated)};
  const sent = [];
  context.fetch = async (_url, options) => {
    sent.push(JSON.parse(options.body));
    return sent.length === 1 ? {ok:false,status:409} : success(sent.at(-1));
  };
  const original = decisionItem({source:"LINKEDIN",title:"Old title",advertisedLocation:"Old location",
    descriptionExcerpt:"Old description",url:"https://example.test/old",applicationUrl:"https://example.test/old-apply"});
  context.item = original;
  const card = vm.runInContext('renderVacancy(item,"alex-de")',context);
  const section = card.children.at(-1);
  choose(section); await click(section);
  assert.equal(storage.length, 1); assert.equal(section.children[2].children[0].disabled, true);
  const buttons = section.children.filter(child => child.tag === "button");
  const refresh = buttons[1], retire = buttons[2];
  assert.equal(refresh.hidden, false); assert.equal(retire.hidden, true);
  const current = decisionItem({reviewContext:{version:"review-v1",hash:"e".repeat(64)},
    reviewed:true,ownerDecision:"NEED_MORE_INFO",ownerReason:"SALARY_UNKNOWN",feedbackId:9,
    source:"LINKEDIN",title:"Refreshed title",advertisedLocation:"Vienna, Austria",
    descriptionExcerpt:"Refreshed description",url:"https://example.test/new",applicationUrl:"https://example.test/new-apply"});
  context.currentPage = {profile:"alex-de",items:[current],nextOffset:null}; const reads = [];
  context.readRequest = async (url, options) => {
    reads.push(url); assert.match(options.headers.Authorization, /^Bearer /);
    return {ok:true,json:async()=>context.currentPage};
  };
  vm.runInContext("readRecovery.read = readRequest",context);
  await refresh.listeners.click();
  assert.equal(storage.length,1); assert.equal(sent.length,1);
  assert.match(reads[0], /source=ALL&status=ALL/);
  assert.match(section.textContent,/need more info.*salary unknown/);
  assert.match(section.textContent,/does not cancel any earlier in-flight request/);
  assert.equal(retire.hidden,false);
  retire.listeners.click(); assert.equal(storage.length,0);
  const replacement = card.children.at(-1);
  assert.match(card.textContent,/Refreshed title/);
  assert.match(card.textContent,/Vienna, Austria/);
  assert.match(card.textContent,/Refreshed description/);
  assert.doesNotMatch(card.textContent,/Old title|Old location|Old description/);
  assert.equal(card.children[0].children[0].href,"https://example.test/new");
  assert.equal(card.children.find(child=>child.tag==="a").href,"https://example.test/new-apply");
  assert.equal(reads.length,1);
  assert.equal(new URL(reads[0],"https://example.test").searchParams.get("vacancyId"),"1");
  assert.match(replacement.textContent,/need more info.*salary unknown/);
  choose(replacement); await click(replacement);
  assert.equal(sent.length,2); assert.notEqual(sent[0].requestId,sent[1].requestId);
  assert.equal(sent[0].context.hash,"d".repeat(64));
  assert.equal(sent[1].context.hash,"e".repeat(64));
  assert.equal(storage.length,0); assert.equal(current.reviewed,true);
  assert.match(replacement.textContent,/Decision saved/);
});

test("uncertain responses cannot unlock retirement and refresh cannot retire a replacement UUID", async () => {
  const context = app(); let generated = 0;
  context.crypto = {randomUUID:()=>uuid(++generated)};
  context.fetch = async()=>({ok:false,status:503});
  const section = editor(context,decisionItem());choose(section);await click(section);
  const buttons = section.children.filter(child=>child.tag==="button");
  assert.equal(buttons[1].hidden,true); assert.equal(buttons[2].hidden,true);
  context.fetch=async()=>({ok:false,status:409});await click(section);
  context.readRequest=async()=>({ok:true,json:async()=>({profile:"alex-de",items:[decisionItem()],nextOffset:null})});
  vm.runInContext("readRecovery.read = readRequest",context);
  await buttons[1].listeners.click();assert.equal(buttons[2].hidden,false);
  vm.runInContext(`const previous = readPendingDecision(feedbackOwner,"alex-de",1);
    clearResolvedDecision(feedbackOwner,previous);
    retainPendingDecision(feedbackOwner,{...previous,requestId:"${uuid(99)}"});`,context);
  buttons[2].listeners.click();
  assert.match(section.textContent,/Pending request changed/);
  assert.equal(vm.runInContext('readPendingDecision(feedbackOwner,"alex-de",1).requestId',context),uuid(99));
});


test("exact recovery rejects another profile or vacancy without discarding its request", async () => {
  const context = app(); context.crypto={randomUUID:()=>uuid(1)};
  context.fetch=async()=>({ok:false,status:409});
  const section=editor(context,decisionItem()); choose(section);await click(section);
  const refresh=section.children.filter(child=>child.tag==="button")[1];
  for (const page of [{profile:"alex-at",items:[decisionItem()]},
                      {profile:"alex-de",items:[decisionItem({vacancyId:2})]}]) {
    context.readRequest=async()=>({ok:true,json:async()=>page});
    vm.runInContext("readRecovery.read = readRequest",context);
    await refresh.listeners.click();
    assert.match(section.textContent,/context is unavailable/);
    assert.equal(section.children.filter(child=>child.tag==="button")[2].hidden,true);
    assert.equal(vm.runInContext('readPendingDecision(feedbackOwner,"alex-de",1).requestId',context),uuid(1));
  }
});


test("two recoveries rerender the displayed card before saving the second refreshed context", async () => {
  const storage = new SessionStore(), context = app(storage), sent = [], reads = [];
  let generated = 0;
  context.crypto = {randomUUID: () => uuid(++generated)};
  context.fetch = async (_url, options) => {
    const request = JSON.parse(options.body); sent.push(request);
    return sent.length <= 2 ? {ok:false,status:409} : success(request);
  };
  context.item = decisionItem({title:"Original title"});
  const card = vm.runInContext('renderVacancy(item,"alex-de")',context);
  const displayed = context.document.querySelector("#items"); displayed.append(card);
  context.readRequest = async url => {
    reads.push(url);
    return {ok:true,json:async()=>context.currentPage};
  };
  vm.runInContext("readRecovery.read = readRequest",context);
  for (const [title, hash] of [["First refreshed title","e"],["Second refreshed title","f"]]) {
    const section = displayed.children[0].children.at(-1);
    choose(section); await click(section);
    assert.equal(storage.length,1);
    const buttons = section.children.filter(child=>child.tag==="button");
    context.currentPage = {profile:"alex-de",items:[decisionItem({title,
      reviewContext:{version:"review-v1",hash:hash.repeat(64)}})],nextOffset:null};
    await buttons[1].listeners.click();
    assert.equal(storage.length,1); // Refresh alone never retires the request.
    buttons[2].listeners.click();
    assert.equal(storage.length,0);
    assert.equal(displayed.children[0],card);
    assert.equal(card.children[0].children[0].textContent,title);
    assert.notEqual(card.children.at(-1),section);
  }
  const finalEditor = displayed.children[0].children.at(-1);
  choose(finalEditor,"NEED_MORE_INFO","SALARY_UNKNOWN"); await click(finalEditor);
  assert.deepEqual(sent.map(request=>request.context.hash),["d","e","f"].map(value=>value.repeat(64)));
  assert.equal(new Set(sent.map(request=>request.requestId)).size,3);
  assert.equal(reads.length,2); assert.equal(storage.length,0);
  assert.match(card.textContent,/Second refreshed title/);
  assert.match(card.textContent,/Decision saved/);
  assert.doesNotMatch(card.textContent,/First refreshed title|Original title/);
});

test("shared dates distinguish timestamp certainty, date-only, fixed relative age and unknowns", () => {
  const context = app();
  function render(publication, other = {}) {
    context.facts = {firstStoredAt:"2026-11-29T10:00:00Z",publication,...other};
    return vm.runInContext("renderVacancyDates(facts)",context).textContent;
  }
  const timestamp = render({kind:"TIMESTAMP",value:"2026-11-28T12:00:00Z",precision:"PROVIDER_APPROXIMATE"});
  assert.match(timestamp,/provider-derived, approximate/);
  assert.match(timestamp,/First stored.*2026-11-29/);
  const date = render({kind:"DATE_ONLY",value:"2026-11-28",precision:"SOURCE_REPORTED"});
  assert.match(date,/2026-11-28 \(date only; no exact time\)/); assert.doesNotMatch(date,/2026-11-28T00/);
  const relative = render({kind:"RELATIVE",wording:"2 days ago",referenceTime:"2026-11-28T12:00:00Z"},
    {firstAlertReceivedAt:"2026-11-29T08:00:00Z",latestAlertReceivedAt:"2026-11-29T09:00:00Z"});
  assert.match(relative,/2 days ago.*as observed at 2026-11-28T12:00:00Z/);
  assert.match(relative,/not today's age/); assert.match(relative,/Alert receipt is not publication/);
  assert.match(render({kind:"UNKNOWN"}),/Publication date unknown/);
  assert.match(render({kind:"UNKNOWN"}),/availability unverified/);
});

test("all source cards share evidence labels without changing owner reviewed state", () => {
  const context=app();
  for (const source of ["LINKEDIN","HIMALAYAS","CAREER_BOARDS"]) {
    context.item=decisionItem({source,reviewed:true,ownerDecision:"INTERESTED",dateFacts:{
      publication:{kind:"UNKNOWN",precision:"CONFLICTING"},publicationDisagreement:true,
      publicationEvidence:[{namespace:"synthetic",sourceItemId:7,field:"pubDate",wording:"2026-11-28",precision:"SOURCE_REPORTED",observedAt:"2026-11-29T12:00:00Z"}],
      availability:{status:"OPEN",checkedAt:"2026-11-29T12:00:00Z",namespace:"synthetic",sourceItemId:7,basis:"SOURCE_PUBLISHED_LIST"}}});
    const card=vm.runInContext('renderVacancy(item,"alex-de")',context);
    assert.match(card.textContent,/Publication date unknown/);
    assert.match(card.textContent,/claims cannot be reconciled/);
    assert.match(card.textContent,/Source-supported open as of 2026-11-29T12:00:00Z/);
    assert.match(card.textContent,/Source synthetic, observation 7, field pubDate/);
    assert.equal(context.item.reviewed,true);
  }
});


test("paired provider publication fields explain compatibility, contradiction and uninterpreted wording", () => {
  const context=app();
  for (const [comparisonStatus,label] of [["COMPATIBLE","Compatible with the approximate reported date"],
      ["CONTRADICTORY","Contradicts the reported date"],["UNINTERPRETED","Wording could not be compared"],
      ["ABSOLUTE_UNUSABLE","Reported absolute date is unusable"]]) {
    context.facts={publication:{kind:"TIMESTAMP",precision:"PROVIDER_APPROXIMATE",value:"2026-11-27T12:00:00Z"},
      publicationEvidence:[{namespace:"linkedin:brightdata",sourceItemId:1,field:"postedDate",precision:"PROVIDER_APPROXIMATE",
        wording:"2026-11-27T12:00:00Z",reportedWording:"2026-11-27T12:00:00Z",relativeWording:"2 days ago",
        referenceTime:"2026-11-29T12:00:00Z",comparisonStatus}]};
    const section=vm.runInContext("renderVacancyDates(facts)",context);
    assert.ok(section.textContent.includes(label));
    assert.match(section.textContent,/provider-derived, approximate/);
    assert.match(section.textContent,/2 days ago.*2026-11-29T12:00:00Z/);
    assert.match(section.textContent,/Original absolute date wording: 2026-11-27T12:00:00Z/);
  }
});
