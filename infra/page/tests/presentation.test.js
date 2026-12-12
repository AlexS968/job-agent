const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

class Element {
  constructor(tag = "div") { this.tag = tag; this.children = []; this._text = ""; this.value = "ALL"; this.listeners = {}; this.dataset={}; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  set textContent(value) { this._text = value; this.children = []; }
  get textContent() { return this._text + this.children.map(c => c.textContent ?? c).join(" "); }
  setAttribute() {}
  get selectedOptions() { return [{textContent:this.value}]; }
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
  const context = vm.createContext({document, URL, URLSearchParams, TextEncoder, crypto:require("node:crypto").webcrypto, sessionStorage: storage,
    atob: value => Buffer.from(value,"base64").toString("binary"),
    location: {href: "https://example.test/", hash: ""}, window: {addEventListener() {}},
    fetch: async () => ({ok: true, json: async () => ({feedbackEnabled: true})}),
    createBrowserSession: () => ({ensure:async()=>null,
      read:(url, options, read)=>read(url, {...options,credentials:"same-origin"}),
      write:(url, payload)=>context.fetch(url,{method:"POST",body:payload}), owner:()=>context.sessionOwner}),
    createReadRecovery: () => ({cancel() {}, read() { throw Error("Unexpected read"); }})});
  vm.runInContext(fs.readFileSync(path.join(__dirname, "../lambda/app.js"), "utf8"), context);
  context.sessionOwner = JSON.stringify(["https://synthetic-issuer.test", owner]);
  vm.runInContext("config = {feedbackEnabled: true}; feedbackOwner = sessionOwner; sessionEpoch = 'synthetic-session-epoch';", context);
  vm.runInContext('for (const control of Object.values(vacancyControls)) document.querySelector("#"+control.id).value=control.initial;',context);
  return context;
}
const cardForm = card => card.children.find(n=>n.tag==="details" && n.children[0]?.textContent==="Decide").children[1];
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
  assert.match(text, /No current assessment/);
  assert.match(text, /ask the employer/);
  assert.match(text, /Needs clarification: Salary.*Earlier version/);
  assert.doesNotMatch(text, /ROLE_NOT_ESTABLISHED|SALARY_UNKNOWN|Reasons: none|Role: unknown/);
  assert.equal(card.children.find(n=>n.tag==="h3").children[0].href, vacancy.url);
  const apply=card.children.find(c => c.tag === "a");
  assert.equal(apply.href, vacancy.applicationUrl);
  assert.equal(apply.rel, "noopener noreferrer");
  assert.equal(apply.target, "_blank");
  assert.equal(card.children.find(n=>n.tag==="h3").children[0].target, "_blank");
  assert.equal(apply.textContent, "Apply on the advertised application site");
  assert.doesNotMatch(text, /Save decision/); // No write against a missing/stale assessment.
});

test("a missing refreshed posting link stays explicit and cannot invent a recommendation", () => {
  const context = app();
  context.item = {...vacancy, url: null, applicationUrl: null, advertisedDirection: "UNKNOWN"};
  const card = vm.runInContext('renderVacancy(item, "alex-de")', context);
  assert.equal(card.children.find(n=>n.tag==="h3").textContent, vacancy.title);
  assert.match(card.textContent, /Posting link is unavailable/);
  assert.match(card.textContent, /do not establish personal work authorization/);
  assert.equal(card.children.filter(c => c.tag === "a").length, 0);
});


test("budget notice is owner-readable, distinct from live balance, and rendering never requests payment", () => {
  const context=app();
  context.status={pending:12,oldestPendingAt:"2026-11-20T10:00:00Z",heldRecords:30,
    checkpoint:{providerConfirmedLeft:4993,confirmedAt:"2026-11-28T10:00:00Z"},
    notices:[{reason:"BUDGET_EXHAUSTED"}]};
  const section=vm.runInContext("renderEnrichmentStatus(status)",context);
  assert.match(section.textContent,/waiting: 12/);
  assert.match(section.textContent,/20\.11\.2026/);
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
  assert.match(card.textContent,/Berlin, Germany/);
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
  section.children.find(c=>c.tag==="fieldset").children.find(c=>c.tag==="label" && c.children[0].value==="SALARY_UNKNOWN").children[0].checked=true;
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
  if (decision==="NEED_MORE_INFO") for (const label of section.children.find(c=>c.tag==="fieldset").children.filter(c=>c.tag==="label")) label.children[0].checked=label.children[0].value===reason;
}
const click = section => section.children.find(c=>c.tag==="button").listeners.click();
const uuid = value => "00000000-0000-4000-8000-" + value.toString(16).padStart(12,"0");
function success(payload) {
  return {ok:true,json:async()=>({feedbackId:23,decision:payload.decision,reason:payload.reason,...(payload.reasons ? {reasons:payload.reasons} : {}),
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
  const section = card.children.find(n=>n.tag==="details" && n.children[0]?.textContent==="Decide").children[1];
  choose(section); await click(section);
  assert.equal(storage.length, 1); assert.equal(section.children[2].children[0].disabled, true);
  const buttons = section.children.filter(child => child.tag === "button");
  const refresh = buttons.find(b=>b.textContent.startsWith("Refresh current")), retire = buttons.find(b=>b.textContent.startsWith("Retire this"));
  assert.equal(refresh.hidden, false); assert.equal(retire.hidden, true);
  const current = decisionItem({reviewContext:{version:"review-v1",hash:"e".repeat(64)},
    reviewed:true,ownerDecision:"NEED_MORE_INFO",ownerReason:"SALARY_UNKNOWN",feedbackId:9,
    source:"LINKEDIN",title:"Refreshed title",advertisedLocation:"Vienna, Austria",
    descriptionExcerpt:"Refreshed description",url:"https://example.test/new",applicationUrl:"https://example.test/new-apply"});
  context.currentPage = {profile:"alex-de",items:[current],nextOffset:null}; const reads = [];
  context.readRequest = async (url, options) => {
    reads.push(url); assert.equal(options.credentials, "same-origin"); assert.equal(options.headers?.Authorization, undefined);
    return {ok:true,json:async()=>context.currentPage};
  };
  vm.runInContext("readRecovery.read = readRequest",context);
  await refresh.listeners.click();
  assert.equal(storage.length,1); assert.equal(sent.length,1);
  assert.match(reads[0], /source=ALL&status=ALL/);
  assert.match(section.textContent,/Needs clarification.*Salary/);
  assert.match(section.textContent,/does not cancel any earlier in-flight request/);
  assert.equal(retire.hidden,false);
  retire.listeners.click(); assert.equal(storage.length,0);
  const replacement = card.children.find(n=>n.tag==="details" && n.children[0]?.textContent==="Decide").children[1];
  assert.match(card.textContent,/Refreshed title/);
  assert.match(card.textContent,/Vienna, Austria/);
  assert.match(card.textContent,/Refreshed description/);
  assert.doesNotMatch(card.textContent,/Old title|Old location|Old description/);
  assert.equal(card.children.find(n=>n.tag==="h3").children[0].href,"https://example.test/new");
  assert.equal(card.children.find(child=>child.tag==="a").href,"https://example.test/new-apply");
  for (const link of [card.children.find(n=>n.tag==="h3").children[0],card.children.find(n=>n.tag==="a")]) {
    assert.equal(link.target,"_blank"); assert.equal(link.rel,"noopener noreferrer");
  }
  assert.doesNotMatch(card.textContent,/old-apply/);
  assert.equal(reads.length,1);
  assert.equal(new URL(reads[0],"https://example.test").searchParams.get("vacancyId"),"1");
  assert.match(replacement.textContent,/Needs clarification.*Salary/);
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
  const buttons = section.children.filter(child=>child.tag==="button" && child.textContent!=="Cancel");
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
  const refresh=section.children.filter(child=>child.tag==="button" && child.textContent!=="Cancel")[1];
  for (const page of [{profile:"alex-at",items:[decisionItem()]},
                      {profile:"alex-de",items:[decisionItem({vacancyId:2})]}]) {
    context.readRequest=async()=>({ok:true,json:async()=>page});
    vm.runInContext("readRecovery.read = readRequest",context);
    await refresh.listeners.click();
    assert.match(section.textContent,/context is unavailable/);
    assert.equal(section.children.filter(child=>child.tag==="button" && child.textContent!=="Cancel")[2].hidden,true);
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
    const section = cardForm(displayed.children[0]);
    choose(section); await click(section);
    assert.equal(storage.length,1);
    const buttons = section.children.filter(child=>child.tag==="button" && child.textContent!=="Cancel");
    context.currentPage = {profile:"alex-de",items:[decisionItem({title,
      reviewContext:{version:"review-v1",hash:hash.repeat(64)}})],nextOffset:null};
    await buttons[1].listeners.click();
    assert.equal(storage.length,1); // Refresh alone never retires the request.
    buttons[2].listeners.click();
    assert.equal(storage.length,0);
    assert.equal(displayed.children[0],card);
    assert.equal(card.children.find(n=>n.tag==="h3").children[0].textContent,title);
    assert.notEqual(cardForm(card),section);
  }
  const finalEditor = cardForm(displayed.children[0]);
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
  assert.match(timestamp,/First stored.*29.11.2026/);
  const date = render({kind:"DATE_ONLY",value:"2026-11-28",precision:"SOURCE_REPORTED"});
  assert.match(date,/28.11.2026 \(date only; no exact time\)/); assert.doesNotMatch(date,/2026-11-28T00/);
  const relative = render({kind:"RELATIVE",wording:"2 days ago",referenceTime:"2026-11-28T12:00:00Z"},
    {firstAlertReceivedAt:"2026-11-29T08:00:00Z",latestAlertReceivedAt:"2026-11-29T09:00:00Z"});
  assert.match(relative,/2 days ago.*as observed at 28\.11\.2026/);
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
    assert.match(card.textContent,/Source-supported open as of 29\.11\.2026/);
    assert.match(card.textContent,/Source synthetic, field pubDate/);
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
    assert.match(section.textContent,/2 days ago.*29\.11\.2026/);
    assert.match(section.textContent,/Original absolute date wording: 2026-11-27T12:00:00Z/);
  }
});


function pageResponse(items=[],total=items.length,nextOffset=null) {
  return {ok:true,json:async()=>({items,total,nextOffset,enrichment:{}})};
}
function useReads(context,read) {
  context.readRequest=read;vm.runInContext("readRecovery.read = readRequest",context);
}

test("browse controls send independent profile/filter values and reset pagination", async () => {
  const context=app(),urls=[];
  useReads(context,async url=>{urls.push(url);return pageResponse([decisionItem()],50,20);});
  const values={source:"HIMALAYAS",status:"ALL",publication:"KNOWN",publishedFrom:"2026-11-01",publishedTo:"2026-11-30",
    reviewed:"UNREVIEWED",availability:"UNVERIFIED",geography:"GERMANY",arrangement:"REMOTE",ownerDecision:"NONE",sort:"OLDEST"};
  context.selection=values;
  vm.runInContext('profile="alex-at"; for(const [key,value] of Object.entries(selection)) document.querySelector("#"+vacancyControls[key].id).value=value; offset=40;',context);
  await vm.runInContext("load()",context);
  let params=new URL(urls[0],"https://example.test").searchParams;
  for(const [key,value] of Object.entries(values)) assert.equal(params.get(key),value);
  assert.equal(params.get("profile"),"alex-at");assert.equal(params.get("offset"),"40");
  assert.match(context.document.querySelector("#state").textContent,/41–41 of 50/);
  context.document.querySelector("#vacancy-sort").value="NEWEST";
  await context.document.querySelector("#vacancy-sort").listeners.change();
  params=new URL(urls.at(-1),"https://example.test").searchParams;
  assert.equal(params.get("offset"),"0");assert.equal(params.get("geography"),"GERMANY");
  await context.document.querySelector("#more").listeners.click();
  assert.equal(new URL(urls.at(-1),"https://example.test").searchParams.get("offset"),"20");
});

test("unknown dates clear the range and reset filters preserves an unresolved exact request", async () => {
  const storage=new SessionStore(),context=app(storage),urls=[];
  const pending={requestId:uuid(1),profile:"alex-de",vacancyId:1,context:{version:"review-v1",hash:"d".repeat(64)},decision:"INTERESTED",reason:null};
  context.pending=pending;vm.runInContext("retainPendingDecision(feedbackOwner,pending)",context);
  useReads(context,async url=>{urls.push(url);return pageResponse([decisionItem({reviewContext:{version:"review-v1",hash:"e".repeat(64)}})]);});
  context.document.querySelector("#vacancy-published-from").value="2026-11-01";
  context.document.querySelector("#vacancy-published-to").value="2026-11-30";
  context.document.querySelector("#vacancy-publication").value="UNKNOWN";
  await context.document.querySelector("#vacancy-publication").listeners.change();
  for(const id of ["vacancy-published-from","vacancy-published-to"]) {
    assert.equal(context.document.querySelector("#"+id).disabled,true);
    assert.equal(context.document.querySelector("#"+id).value,"");
  }
  assert.equal(storage.length,1);
  await context.document.querySelector("#reset-vacancy-filters").listeners.click();
  assert.equal(storage.length,1);
  const params=new URL(urls.at(-1),"https://example.test").searchParams;
  assert.equal(params.get("publication"),"ALL");assert.equal(params.get("status"),"ALL");
  assert.equal(params.get("sort"),"DEFAULT");assert.equal(params.get("offset"),"0");
  assert.equal(context.document.querySelector("#vacancy-published-from").disabled,false);
  let submitted;
  context.crypto={randomUUID:()=>{throw Error("Must replay the pending request");}};
  context.fetch=async(_url,options)=>{submitted=JSON.parse(options.body);return success(submitted);};
  await click(cardForm(context.document.querySelector("#items").children[0]));
  assert.deepEqual(submitted,pending);assert.equal(storage.length,0);
});

test("filter ABA and late read responses cannot replace the current result", async () => {
  const context=app();let resolveFirst;let reads=0;
  useReads(context,async()=>{if(++reads===1)return new Promise(resolve=>{resolveFirst=resolve;});
    return pageResponse([decisionItem({title:reads===2?"Austria selection":"Current Germany selection"})]);});
  const geography=context.document.querySelector("#vacancy-geography"); geography.value="GERMANY";
  const first=vm.runInContext("load()",context);
  geography.value="AUSTRIA";await geography.listeners.change();
  geography.value="GERMANY";await geography.listeners.change();
  resolveFirst(pageResponse([decisionItem({title:"Obsolete Germany response"})]));await first;
  assert.match(context.document.querySelector("#items").textContent,/Current Germany selection/);
  assert.doesNotMatch(context.document.querySelector("#items").textContent,/Obsolete|Austria selection/);
});

test("empty and denied/invalid reads have distinct states and no automatic browser retry", async () => {
  const context=app();let calls=0;
  useReads(context,async()=>{calls++;return pageResponse();});await vm.runInContext("load()",context);
  assert.match(context.document.querySelector("#state").textContent,/No matching observations.*Reset filters/);
  assert.equal(context.document.querySelector("#more").hidden,true);
  for(const [status,text] of [[403,/Sign in again/],[400,/Check the selected filters/],
    [413,/response limit.*No vacancies were skipped/],[503,/[Rr]etry later/]]) {
    useReads(context,async()=>{calls++;return {ok:false,status};});const before=calls;
    await vm.runInContext("load()",context);assert.equal(calls,before+1);
    assert.match(context.document.querySelector("#state").textContent,text);
    assert.equal(context.document.querySelector("#retry").hidden,false);
  }
});

test("a filtered-out pending vacancy recovers by exact identity without sending filter state", async () => {
  const storage=new SessionStore(),context=app(storage),urls=[],sent=[];
  const pending={requestId:uuid(1),profile:"alex-de",vacancyId:5000,context:{version:"review-v1",hash:"d".repeat(64)},decision:"INTERESTED",reason:null};
  context.pending=pending;vm.runInContext("retainPendingDecision(feedbackOwner,pending)",context);
  context.document.querySelector("#vacancy-geography").value="AUSTRIA";
  context.document.querySelector("#vacancy-owner-decision").value="NONE";
  useReads(context,async url=>{urls.push(url);if(new URL(url,"https://example.test").searchParams.has("vacancyId"))
    return {ok:true,json:async()=>({profile:"alex-de",items:[decisionItem({vacancyId:5000,title:"Pending Germany role",reviewContext:{version:"review-v1",hash:"e".repeat(64)}})]})};
    return pageResponse();});
  await vm.runInContext("load()",context);
  assert.equal(context.document.querySelector("#items").children.length,0);
  await context.document.querySelector("#pending-decision-controls").children[0].listeners.click();
  const params=new URL(urls.at(-1),"https://example.test").searchParams;
  assert.equal(params.get("vacancyId"),"5000");assert.equal(params.get("profile"),"alex-de");
  for(const key of ["geography","publication","ownerDecision","offset"])assert.equal(params.has(key),false);
  const card=context.document.querySelector("#pending-decision-card").children[0];
  assert.match(card.textContent,/Pending Germany role/);
  assert.equal(storage.length,1);assert.equal(sent.length,0);
  context.fetch=async(_url,options)=>{sent.push(JSON.parse(options.body));return sent.length===1?{ok:false,status:409}:success(sent.at(-1));};
  const section=cardForm(card);await click(section);
  assert.deepEqual(sent[0],pending);
  const buttons=section.children.filter(child=>child.tag==="button" && child.textContent!=="Cancel");await buttons[1].listeners.click();buttons[2].listeners.click();
  assert.equal(storage.length,0);assert.match(card.textContent,/Pending Germany role/);
  context.crypto={randomUUID:()=>uuid(2)};
  const fresh=cardForm(card);choose(fresh);await click(fresh);
  assert.equal(sent[1].context.hash,"e".repeat(64));assert.equal(sent[1].requestId,uuid(2));
  assert.equal(context.document.querySelector("#items").children.length,0);
});

test("saved-request recovery controls remain owner/profile scoped and clear on sign-out", async () => {
  const storage=new SessionStore(),context=app(storage);
  context.pending={requestId:uuid(1),profile:"alex-de",vacancyId:5000,context:{version:"review-v1",hash:"d".repeat(64)},decision:"INTERESTED",reason:null};
  vm.runInContext("retainPendingDecision(feedbackOwner,pending); renderPendingDecisions()",context);
  assert.equal(context.document.querySelector("#pending-decision-controls").children.length,1);
  vm.runInContext('profile="alex-at";renderPendingDecisions()',context);
  assert.equal(context.document.querySelector("#pending-decision-controls").children.length,0);
  const other=app(storage,"other-owner");vm.runInContext("renderPendingDecisions()",other);
  assert.equal(other.document.querySelector("#pending-decision-controls").children.length,0);
  vm.runInContext('feedbackOwner=undefined;sessionEpoch=undefined;renderPendingDecisions()',context);
  assert.equal(context.document.querySelector("#pending-decisions").hidden,true);
  assert.equal(storage.length,1);
});

test("a confirmed decision reloads an active unreviewed filter without replaying the POST", async () => {
  const context=app(),requests=[];let posted=0;
  const item=decisionItem();context.crypto={randomUUID:()=>uuid(1)};
  context.document.querySelector("#vacancy-reviewed").value="UNREVIEWED";
  useReads(context,async url=>{requests.push(url);return pageResponse(posted?[]:[item]);});
  context.fetch=async(_url,options)=>{posted++;return success(JSON.parse(options.body));};
  await vm.runInContext("load()",context);
  const section=cardForm(context.document.querySelector("#items").children[0]);
  choose(section);await click(section);
  assert.equal(posted,1);assert.equal(requests.length,2);
  assert.equal(context.document.querySelector("#items").children.length,0);
  assert.match(context.document.querySelector("#state").textContent,/No matching observations/);
});


test("filter/profile replacement failure clears old actions but failed further-page reads retain matching cards", async () => {
  for (const change of ["filter","profile"]) {
    const storage=new SessionStore(),context=app(storage),urls=[];
    const pending={requestId:uuid(1),profile:"alex-de",vacancyId:42,
      context:{version:"review-v1",hash:"d".repeat(64)},decision:"INTERESTED",reason:null};
    context.pending=pending;vm.runInContext("retainPendingDecision(feedbackOwner,pending)",context);
    let phase="initial",failReplacement;
    useReads(context,async url=>{
      urls.push(url);
      const query=new URL(url,"https://example.test").searchParams;
      if(query.has("vacancyId")) return {ok:true,json:async()=>({profile:query.get("profile"),
        items:[decisionItem({vacancyId:42,title:"Independent pending recovery"})]})};
      if(phase==="initial") return pageResponse([decisionItem({title:"Previous selection"})],50,20);
      if(phase==="replacement") return new Promise(resolve=>{failReplacement=resolve;});
      if(phase==="retry") return pageResponse([decisionItem({vacancyId:2,title:"New matching selection"})],50,20);
      return {ok:false,status:503};
    });
    await vm.runInContext("load()",context);
    const items=context.document.querySelector("#items");
    assert.equal(items.children.length,1);
    assert.match(items.textContent,/Previous selection.*Save decision/);
    const oldCard=items.children[0];phase="replacement";
    let replacement;
    if(change==="filter") {
      context.document.querySelector("#vacancy-geography").value="AUSTRIA";
      replacement=context.document.querySelector("#vacancy-geography").listeners.change();
    } else {
      replacement=vm.runInContext('profile="alex-at";reloadVacancies()',context);
    }
    // The old actionable card must be removed synchronously, before read failure.
    assert.equal(items.children.length,0);assert.equal(items.children.includes(oldCard),false);
    assert.equal(storage.length,1);
    failReplacement({ok:false,status:503});await replacement;
    assert.equal(items.children.length,0);
    assert.doesNotMatch(items.textContent,/Previous selection|Save decision/);
    assert.equal(context.document.querySelector("#retry").hidden,false);
    assert.equal(vm.runInContext('readPendingDecision(feedbackOwner,"alex-de",42).requestId',context),uuid(1));
    if(change==="filter") {
      await context.document.querySelector("#pending-decision-controls").children[0].listeners.click();
      assert.match(context.document.querySelector("#pending-decision-card").textContent,/Independent pending recovery/);
      const exact=new URL(urls.at(-1),"https://example.test").searchParams;
      assert.equal(exact.get("vacancyId"),"42");assert.equal(exact.has("geography"),false);
      assert.equal(items.children.length,0);assert.equal(storage.length,1);
    }
    phase="retry";await context.document.querySelector("#retry").listeners.click();
    assert.equal(items.children.length,1);assert.match(items.textContent,/New matching selection/);
    const retryQuery=new URL(urls.at(-1),"https://example.test").searchParams;
    assert.equal(retryQuery.get("offset"),"0");
    assert.equal(retryQuery.get(change==="filter"?"geography":"profile"),change==="filter"?"AUSTRIA":"alex-at");
    const matchingCard=items.children[0];phase="further";
    await context.document.querySelector("#more").listeners.click();
    assert.equal(new URL(urls.at(-1),"https://example.test").searchParams.get("offset"),"20");
    assert.equal(items.children.length,1);assert.equal(items.children[0],matchingCard);
    assert.match(items.textContent,/New matching selection.*Save decision/);
    assert.equal(context.document.querySelector("#retry").hidden,false);
    assert.equal(storage.length,1);
  }
});


test("shared Himalayas facts retain pay period, source restrictions and skill evidence", () => {
  const context=app();
  context.item={...vacancy,sourceFacts:{version:"himalayas-facts-v1",detail:true,employer:"micro1",contract:"Contractor",
    workload:"15 hrs a week",remoteEvidence:"Remote (Globally)",locationRestrictions:[],
    salary:{minSalary:80,maxSalary:120,currency:"USD",period:"hourly"},summary:"Train AI models.",
    description:"Create reproducible environments.",conditions:["Experts are paid per task."],
    skills:[{name:"JAVA",key:"java",requirement:"REQUIRED",evidence:"Python, JAVA or Rust"}]}};
  const card=vm.runInContext('renderVacancy(item,"alex-de")',context);
  assert.match(card.textContent,/80–120 USD \/ hourly/);
  assert.match(card.textContent,/Remote \(Globally\)/);
  assert.match(card.textContent,/Create reproducible environments/);
  assert.match(card.textContent,/Python, JAVA or Rust/);
  assert.match(card.textContent,/paid per task/);
});

test("real Himalayas pubDate is an update time on every saved example", () => {
  const examples=JSON.parse(fs.readFileSync(path.join(__dirname,"../../telegram/card_examples.json"),"utf8"));
  for (const example of examples) {
    const context=app();context.facts=example.dateFacts;
    assert.equal(context.facts.publication.field,"pubDate");
    const section=vm.runInContext('renderVacancyDates(facts,"HIMALAYAS")',context);
    assert.match(section.textContent,/Source-reported update time: 03.12.2026/);
    assert.doesNotMatch(section.textContent,/Source-reported publication time/);
    assert.doesNotMatch(section.children.slice(0,2).map(c=>c.textContent).join(" "),/2026-12-03T/);
  }
});

test("compact card loads source evidence only on Details through exact lookup", async () => {
  const context=app();context.requests=[];
  context.item={...vacancy,reviewContext:{version:"review-v1",hash:"a".repeat(64)},
    sourceFacts:{version:"himalayas-facts-v1",summary:"Short source summary",skillGroups:{REQUIRED:["Java"],MENTIONED:["Git"]}}};
  context.page={profile:"alex-de",items:[{...context.item,sourceFacts:{...context.item.sourceFacts,detail:true,
    description:"Long stored source text",conditions:["Visits Frankfurt every few weeks."],
    skills:[{name:"Java",requirement:"REQUIRED",evidence:"Java or Kotlin required."}]}}]};
  vm.runInContext('readRecovery.read=async url => {requests.push(url);return {ok:true,json:async()=>page};}',context);
  const card=vm.runInContext('renderVacancy(item,"alex-de")',context);
  assert.equal(context.requests.length,0);
  assert.doesNotMatch(card.textContent,/Long stored source text|Java or Kotlin required/);
  const details=card.children.find(c=>c.tag==="details");
  details.open=true;await details.listeners.toggle();
  assert.equal(context.requests.length,1);
  assert.match(context.requests[0],/vacancyId=1/);
  assert.match(card.textContent,/Java or Kotlin required|Long stored source text/);
  assert.match(card.textContent,/Visits Frankfurt/);
  await details.listeners.toggle();assert.equal(context.requests.length,1);
  for (const link of [card.children.find(n=>n.tag==="h3").children[0],card.children.find(n=>n.tag==="a")]) {
    assert.equal(link.target,"_blank"); assert.equal(link.rel,"noopener noreferrer");
  }
});


test("unknown source labels remain separate from dictionary skills and prose requirements", () => {
  const context=app();context.item={...vacancy,sourceFacts:{version:"himalayas-facts-v1",detail:true,
    skillGroups:{REQUIRED:["Java"]},skills:[{name:"Java",requirement:"REQUIRED",evidence:"Java and Temporal"}],
    skillCandidates:[{name:"Temporal",key:"temporal",requirement:"REQUIRED",status:"UNRECOGNIZED",evidence:"Required skills: Java, Temporal"}],
    unparsedRequirements:[{text:"Design reliable workflows across teams",requirement:"REQUIRED",truncated:false}]}};
  const card=vm.runInContext('renderVacancy(item,"alex-de")',context);
  assert.match(card.textContent,/Required: Java/);
  assert.match(card.textContent,/Additional source names — normalization unverified/);
  assert.match(card.textContent,/Temporal/);
  assert.match(card.textContent,/Requirement text: Design reliable workflows/);
  assert.doesNotMatch(card.textContent,/UNRECOGNIZED/);
});

test('multiple clarification reasons retain a complete immutable retry across reload and explicit cancel',async()=>{
  const storage=new SessionStore(), sent=[];const first=app(storage);let ids=0;
  first.crypto={randomUUID:()=>uuid(++ids)};
  first.fetch=async(_url,options)=>{sent.push(options.body);throw Error('Response lost');};
  const form=editor(first,decisionItem()); choose(form,'NEED_MORE_INFO');
  const fieldset=form.children.find(n=>n.tag==='fieldset');
  assert.match(fieldset.children[0].textContent,/select one or more/);
  assert.equal(fieldset.children.filter(n=>n.tag==='label').length,5);
  await click(form);assert.equal(sent.length,0);assert.equal(storage.length,0);
  const checks=fieldset.children.filter(n=>n.tag==='label').map(n=>n.children[0]);
  for(const input of checks) input.checked=['OTHER','SALARY_UNKNOWN'].includes(input.value);
  await click(form);assert.equal(sent.length,1);
  assert.deepEqual(JSON.parse(sent[0]).reasons,['SALARY_UNKNOWN','OTHER']);
  assert.equal(JSON.parse(sent[0]).reason,undefined);
  const second=app(storage);second.fetch=async(_url,options)=>{sent.push(options.body);return success(JSON.parse(options.body));};
  const restored=editor(second,decisionItem());
  const selected=restored.children.find(n=>n.tag==='fieldset').children.filter(n=>n.tag==='label'&&n.children[0].checked);
  assert.equal(selected.length,2);await click(restored);
  assert.equal(sent[0],sent[1]);assert.equal(storage.length,0);assert.equal(ids,1);
  assert.match(restored.textContent,/Salary · Other/);
  const draft=editor(second,decisionItem());choose(draft,'NEED_MORE_INFO','OTHER');
  draft.children.find(n=>n.tag==='button'&&n.textContent==='Cancel').listeners.click();
  assert.equal(sent.length,2);assert.equal(storage.length,0);assert.match(draft.textContent,/No decision was saved/);
});

test('reason-set validation rejects duplicates and mixed pending forms; history displays the full set',async()=>{
  const context=app();context.request={requestId:uuid(45),profile:'alex-de',vacancyId:1,context:{version:'review-v1',hash:'a'.repeat(64)},decision:'NEED_MORE_INFO',reasons:['SALARY_UNKNOWN','OTHER']};
  assert.equal(vm.runInContext('validPendingDecision(request,"alex-de",1)',context),true);
  context.request.reason='SALARY_UNKNOWN';assert.equal(vm.runInContext('validPendingDecision(request,"alex-de",1)',context),false);
  delete context.request.reason;context.request.reasons=['OTHER','OTHER'];assert.equal(vm.runInContext('validPendingDecision(request,"alex-de",1)',context),false);
  const form=editor(context,decisionItem({ownerDecision:'NEED_MORE_INFO',ownerReason:'SALARY_UNKNOWN',ownerReasons:['SALARY_UNKNOWN','OTHER']}));
  assert.match(form.textContent,/Salary · Other/);
  context.readRequest=async url=>{assert.match(url,/history=decisions/);return {ok:true,json:async()=>({items:[{decision:'NEED_MORE_INFO',reasons:['SALARY_UNKNOWN','OTHER'],recordedAt:'2026-12-05T12:00:00Z'}],nextBefore:null})};};
  vm.runInContext('readRecovery.read=readRequest',context);
  await form.children.find(n=>n.tag==='button'&&n.textContent==='Decision history').listeners.click();
  assert.match(form.children.at(-1).textContent,/Salary · Other/);
});


test("current/archive/decisions remain separate from assessment and reset defaults", async()=>{
  const context=app(),urls=[];useReads(context,async url=>{urls.push(url);return pageResponse([decisionItem()],1,null);});
  vm.runInContext('cohort="HISTORICAL"; offset=70; visitedOffsets=[0,20];',context);
  await vm.runInContext('reloadVacancies()',context);
  let q=new URL(urls.at(-1),"https://example.test").searchParams;
  assert.equal(q.get('cohort'),'HISTORICAL');assert.equal(q.get('status'),'ALL');assert.equal(q.get('offset'),'0');
  context.document.querySelector('#vacancy-status').value='SHORTLIST';
  context.document.querySelector('#vacancy-owner-decision').value='NONE';
  await vm.runInContext('openCollection("DECISIONS")',context);
  assert.equal(context.document.querySelector('#vacancy-status').value,'ALL');
  assert.equal(context.document.querySelector('#vacancy-owner-decision').value,'ALL');
  assert.equal(new URL(urls.at(-1),'https://example.test').searchParams.get('cohort'),'DECISIONS');
  await vm.runInContext('resetVacancyFilters()',context);
  q=new URL(urls.at(-1),'https://example.test').searchParams;
  assert.equal(q.get('cohort'),'CURRENT');assert.equal(q.get('source'),'ALL');assert.equal(q.get('status'),'ALL');
});

test("previous/next uses returned offsets and replaces a variable-length page",async()=>{
  const context=app(),urls=[];
  useReads(context,async url=>{urls.push(url);const n=Number(new URL(url,'https://example.test').searchParams.get('offset'));
    return pageResponse(n===0?[decisionItem({vacancyId:1}),decisionItem({vacancyId:2})]:[decisionItem({vacancyId:3})],3,n===0?2:null);});
  await vm.runInContext('load()',context);
  assert.match(context.document.querySelector('#state').textContent,/1–2 of 3/);
  await context.document.querySelector('#more').listeners.click();
  assert.equal(context.document.querySelector('#items').children.length,1);
  assert.equal(new URL(urls.at(-1),'https://example.test').searchParams.get('offset'),'2');
  assert.match(context.document.querySelector('#state').textContent,/3–3 of 3/);
  await context.document.querySelector('#previous').listeners.click();
  assert.equal(context.document.querySelector('#items').children.length,2);
  assert.equal(new URL(urls.at(-1),'https://example.test').searchParams.get('offset'),'0');
});

test("collapsed summaries expose all saved reasons and no internal source number",()=>{
  const context=app();context.item=decisionItem({ownerDecision:'NEED_MORE_INFO',ownerReasons:['SALARY_UNKNOWN','OTHER'],advertisedLocation:'source 987, location: Berlin, Germany'});
  const card=vm.runInContext('renderVacancy(item,"alex-de")',context);
  assert.match(card.children[0].textContent,/Needs clarification: Salary · Other/);
  assert.doesNotMatch(card.textContent,/source 987/);
  const summary=card.children.filter(n=>n.tag!=='details').map(n=>n.textContent).join(' ');
  assert.match(summary,/Pay not established/);assert.match(summary,/Arrangement not established/);
  assert.doesNotMatch(summary,/permission to work|Job Agent needs to reassess/);
});


test("collapsed cards expose only safe advertised application links", () => {
  const context=app();
  for (const applicationUrl of [null,undefined,"", "javascript:alert(1)", "data:text/html,test",
      "http://example.test/apply", "//example.test/apply", "https://user:pass@example.test/apply",
      "https://example.test/\napply", "https://", "https://example.test/"+"a".repeat(2048)]) {
    context.item={...vacancy,applicationUrl};
    const card=vm.runInContext('renderVacancy(item,"alex-de")',context);
    assert.equal(card.children.filter(n=>n.tag==="a").length,0, String(applicationUrl));
  }
});


test("LinkedIn pay facts retain USD and separate unresolved evidence from comparison", () => {
  const context=app();
  const item={sourceFacts:{salaryStatus:"STATED",salary:{minSalary:210000,maxSalary:300000,currency:"USD",period:"year"}},unknowns:["SALARY_NOT_COMPARABLE"]};
  context.item=item;
  const text=vm.runInContext("payText(item)",context);
  assert.match(text,/210,000–300,000 USD \/ year/);
  assert.match(text,/cannot be compared/);
  item.sourceFacts.salaryStatus="AMBIGUOUS";
  assert.match(vm.runInContext("payText(item)",context),/incomplete or conflicting/);
});


test("salary explanations are specific in EN DE RU and never hide established base pay", () => {
  const context=app();
  context.item={sourceFacts:{salaryStatus:"AMBIGUOUS",salary:{minSalary:80000,maxSalary:80000,currency:"USD",period:"year",basis:"BASE"}},unknowns:["SALARY_EVIDENCE_UNRESOLVED"]};
  for (const locale of ["en","de","ru"]) {
    context.locale=locale;
    const text=vm.runInContext("payText(item,locale)",context);
    assert.match(text,/80,000 USD/);
    assert.ok(text.includes(vm.runInContext('salaryExplanation("SALARY_EVIDENCE_UNRESOLVED",locale)',context)));
    for (const code of ["SALARY_NOT_COMPARABLE","SALARY_EVIDENCE_UNRESOLVED","SALARY_FACTS_UNAVAILABLE"]) {
      context.code=code;assert.ok(vm.runInContext("salaryExplanation(code,locale)",context).length>20);
    }
  }
  context.item={sourceFacts:{salaryStatus:"UNAVAILABLE"},unknowns:["SALARY_FACTS_UNAVAILABLE"]};
  assert.match(vm.runInContext("payText(item)",context),/does not mean the source omitted pay/);
});


test("unsafe posting URLs remain plain titles and report links share the safe outbound contract", () => {
  const context=app();
  for (const url of [null,"","javascript:alert(1)","http://example.test/a","//example.test/a",
    "https://user:pass@example.test/a","https://example.test/\npath","https://example.test/"+"a".repeat(2048)]) {
    context.item={...vacancy,url};
    const card=vm.runInContext('renderVacancy(item,"alex-de")',context);
    assert.equal(card.children.find(n=>n.tag==="h3").children.length,0);
    assert.match(card.textContent,/Posting link is unavailable/);
  }
  context.url="https://example.test/report-posting";
  const link=vm.runInContext('outboundLink(url,"Report example")',context);
  assert.equal(link.target,"_blank");assert.equal(link.rel,"noopener noreferrer");
});

test("quality report renders safe outbound examples and leaves unsafe examples as text", async () => {
  const context=app();
  const data={stored:2,roleRelevant:2,shortlisted:1,stages:[],exclusions:[],unknowns:[],feedback:[],
    feedbackVacancies:0,crossSourceOverlap:0,sourceVersions:[],comparison:{},
    examples:[{url:"https://example.test/posting",title:"Safe example",stage:"CANDIDATE"},
      {url:"javascript:alert(1)",title:"Unsafe example",stage:"CANDIDATE"}]};
  context.readRequest=async()=>({ok:true,json:async()=>data});
  vm.runInContext('readRecovery.read=readRequest',context);
  await vm.runInContext('loadQuality()',context);
  const section=context.document.querySelector("#quality-details");
  const nodes=[]; const walk=n=>{if(n?.children){nodes.push(n);n.children.forEach(walk);}};walk(section);
  const links=nodes.filter(n=>n.tag==="a");
  assert.equal(links.length,1);assert.equal(links[0].target,"_blank");assert.equal(links[0].rel,"noopener noreferrer");
  assert.match(section.textContent,/Unsafe example/);
});


// Real app.js skills flows; DOM and HTTP transport are synthetic, not a browser acceptance.
const skillIdentity="78efb7c7-e1dd-4cfe-ae1f-a886914b2138", inventoryZero="00000000-0000-0000-0000-000000000000";
const skillPayload=()=>({level:"NOT_ASSESSED",years:null,version:null,languageLevel:null,qualificationConfirmed:null,evidence:"",from:[],dictionaryVersion:"dictionary-b-v1"});
const skillData=(extra={})=>({skill:{skillId:skillIdentity,name:"Java",kind:"TECHNOLOGY",active:true},assessment:null,v2:null,v2Revision:inventoryZero,
  remapFrom:[],previousAssessments:[],nextOffset:null,inventoryRevision:inventoryZero,dictionaryVersion:"dictionary-b-v1",...extra});
const walkSkills=node=>[node,...(node?.children||[]).flatMap(n=>typeof n==="object"?walkSkills(n):[])];
const skillControl=(context,label)=>walkSkills(context.document.querySelector("#skills-editor")).find(n=>n.tag==="label"&&n.textContent.startsWith(label)).children.find(n=>typeof n==="object");
const skillAction=(context,text)=>walkSkills(context.document.querySelector("#skills-editor")).find(n=>n.tag==="button"&&n.textContent===text);
const skillReply=(body,status=200)=>({ok:status>=200&&status<300,status,json:async()=>body});
function skillsApp(storage, data=skillData()) {
  const context=app(storage);context.location.hash="#skills";
  context.skillRead=async url=>skillReply(new URL(url,"https://example.test").searchParams.get("action")==="assessment"?data:{items:[{...data.skill,assessment:data.assessment,v2:data.v2,demand:0,frequencyComplete:false}],nextOffset:null,inventoryRevision:inventoryZero,dictionaryVersion:"dictionary-b-v1"});
  vm.runInContext('readRecovery.read=skillRead',context);return context;
}
const openSkills=context=>vm.runInContext('openSkillEditor("'+skillIdentity+'")',context);

test("skills inventory renders alphabetical rows and distinguishes partial frequency and classification",async()=>{
  const context=skillsApp();context.skillRead=async()=>skillReply({items:[
    {skillId:skillIdentity,name:"Java",kind:"TECHNOLOGY",classification:"HARD",frequencyObserved:4,frequencyComplete:true,demand:4,active:true,assessment:skillPayload()},
    {skillId:skillIdentity,name:"Teamwork",kind:"COMPETENCY",classification:"SOFT",frequencyObserved:0,frequencyComplete:false,demand:0,assessment:null}],nextOffset:null});
  vm.runInContext('readRecovery.read=skillRead',context);await vm.runInContext('loadSkills()',context);
  const text=context.document.querySelector("#skills-results").textContent;
  assert.ok(text.indexOf("Java")<text.indexOf("Teamwork"));assert.match(text,/Hard.*4/);assert.match(text,/Soft.*Unknown/);
  assert.equal(walkSkills(context.document.querySelector("#skills-results")).filter(n=>n.tag==="button").length,2);
});

test("skills Save seals full request before HTTP; uncertain save reloads and retries exactly",async()=>{
  const storage=new SessionStore(),context=skillsApp(storage);await openSkills(context);
  skillControl(context,"My assessment").value="3";
  const posts=[];context.fetch=async(_url,options)=>{const request=JSON.parse(options.body);posts.push(request);assert.match([...storage.data.keys()].join(),/skills-pending/);return skillReply({},503);};
  await skillAction(context,"Save").listeners.click();assert.equal(posts.length,1);
  const retained=JSON.parse(JSON.stringify(vm.runInContext('readSkillPending()',context)));assert.equal(retained.payload.level,3);
  const restored=skillsApp(storage);restored.request=retained;
  restored.fetch=async(_url,options)=>{assert.deepEqual(JSON.parse(options.body),retained);return skillReply({saved:true,replayed:true,request:retained,revision:"11111111-1111-4111-8111-111111111111"});};
  await vm.runInContext('sendSkillRequest(request)',restored);assert.equal(vm.runInContext('readSkillPending()',restored),null);
  assert.match(restored.document.querySelector("#skills-freshness").textContent,/already saved/);
});

test("skills cancel/storage failure and unresolved UUID conflict never fabricate success",async()=>{
  const context=skillsApp();await openSkills(context);let posts=0;context.fetch=async()=>{posts++;return skillReply({},409);};
  await skillAction(context,"Cancel").listeners.click();assert.equal(posts,0);assert.equal(vm.runInContext('readSkillPending()',context),null);
  await openSkills(context);context.sessionStorage.setItem=()=>{throw Error("Synthetic storage blocked");};
  await skillAction(context,"Save").listeners.click();assert.equal(posts,0);
  assert.match(context.document.querySelector("#skills-editor").textContent,/storage blocked/);
  const conflict=skillsApp();await openSkills(conflict);conflict.fetch=async()=>skillReply({},409);
  await skillAction(conflict,"Save").listeners.click();assert.ok(vm.runInContext('readSkillPending()',conflict));
  assert.match(conflict.document.querySelector("#skills-editor").textContent,/conflicts/);
  for(const [status,label] of [[400,/rejected as invalid/],[403,/not authorized/]]) {
    const denied=skillsApp();await openSkills(denied);denied.fetch=async()=>skillReply({},status);
    await skillAction(denied,"Save").listeners.click();assert.ok(vm.runInContext('readSkillPending()',denied));
    assert.match(denied.document.querySelector("#skills-editor").textContent,label);
  }
});

test("language/qualification controls require explicit evidence and do not infer generic levels",async()=>{
  for(const [kind,label,value,field] of [["LANGUAGE","Language level","C1","language"],["CERTIFICATION","Certificate","yes","held"]]) {
    const context=skillsApp(undefined,skillData({skill:{skillId:skillIdentity,name:kind,kind,active:true}}));await openSkills(context);
    assert.equal(walkSkills(context.document.querySelector("#skills-editor")).filter(n=>n.tag==="label"&&n.textContent.startsWith("Proficiency")).length,0);
    skillControl(context,label).value=value;let captured;
    context.fetch=async(_url,options)=>{captured=JSON.parse(options.body);return skillReply({},503);};
    await skillAction(context,"Save").listeners.click();assert.equal(captured.payload.level,null);assert.equal(kind==="LANGUAGE"?captured.payload.fact:captured.payload.fact[field],kind==="LANGUAGE"?"C1":true);
  }
});

test("explicit remap preserves conflicting old evidence, never clones levels, and requires confirmation",async()=>{
  const old=["aaaaaaaa-aaaa-4aaa-8aaa-000000000001","aaaaaaaa-aaaa-4aaa-8aaa-000000000002"];
  const data=skillData({remapFrom:old,previousAssessments:old.map((id,i)=>({skillId:id,name:"Old "+i,assessment:{...skillPayload(),level:i?"EXCELLENT":"BASIC",evidence:"Prior evidence "+i}}))});
  const context=skillsApp(undefined,data);await openSkills(context);let posts=[];context.fetch=async(_url,options)=>{posts.push(JSON.parse(options.body));return skillReply({},503);};
  assert.equal(skillControl(context,"My assessment").value,"");assert.match(context.document.querySelector("#skills-editor").textContent,/Prior evidence 0.*Prior evidence 1/);
  await skillAction(context,"Save").listeners.click();assert.equal(posts.length,0);
  skillControl(context,"I reviewed").checked=true;skillControl(context,"My assessment").value="3";
  await skillAction(context,"Save").listeners.click();assert.equal(posts.length,1);assert.deepEqual(posts[0].payload.from,old);assert.equal(posts[0].skillId,skillIdentity);assert.equal(posts[0].payload.level,3);
});

test("late skills completion after owner/session change cannot clear a newer owner's pending record",async()=>{
  const context=skillsApp();await openSkills(context);let finish;context.fetch=()=>new Promise(resolve=>{finish=resolve;});
  const write=skillAction(context,"Save").listeners.click();await Promise.resolve();
  const pending=JSON.parse(JSON.stringify(vm.runInContext('readSkillPending()',context)));
  vm.runInContext('feedbackOwner="new-owner";sessionEpoch="new-epoch";',context);
  context.sessionStorage.setItem("job-agent-skills-pending-v1:"+encodeURIComponent("new-owner"),JSON.stringify(pending));
  finish(skillReply({saved:true,requestId:pending.requestId,skillId:pending.skillId,payload:pending.payload,revision:"11111111-1111-4111-8111-111111111111"}));await write;
  assert.equal(context.sessionStorage.length,2);assert.ok(vm.runInContext('readSkillPending()',context));
});

test("legacy pending assessments retain their original payload and exact retry receipt",async()=>{
  const storage=new SessionStore(), context=skillsApp(storage);
  const old={action:"skills_inventory",requestId:"11111111-1111-4111-8111-111111111111",profile:"alex-de",
    expectedRevision:inventoryZero,skillId:skillIdentity,payload:{...skillPayload(),level:"GOOD",years:4}};
  context.legacy=old;vm.runInContext("sealSkillRequest(feedbackOwner,legacy)",context);
  context.fetch=async(_url,options)=>{
    assert.deepEqual(JSON.parse(options.body),old);
    return skillReply({saved:true,replayed:true,requestId:old.requestId,skillId:old.skillId,payload:old.payload,revision:old.requestId});
  };
  await vm.runInContext("sendSkillRequest(legacy)",context);
  assert.equal(vm.runInContext("readSkillPending()",context),null);
});

const comparisonFixture=JSON.parse(fs.readFileSync(path.join(__dirname,"fixtures/comparison.json"),"utf8"));
test("persisted comparison preserves outcomes, strengths, AND/OR, mentions and clipped proof",()=>{
  const context=app();const value=JSON.parse(JSON.stringify(comparisonFixture));context.comparison=value;
  const panel=vm.runInContext('comparisonPanel(comparison,true)',context);
  for(const label of ["Required", "Preferred", "Strength unknown", "Covered 1", "Gap 1", "Needs assessment 1", "Related evidence only 1", "ALL", "ANY", "Source mention", "version 17", "shortened", "Partial"]) assert.ok(panel.textContent.includes(label),label);
  const walk=node=>[node,...(node.children||[]).flatMap(walk)];const leaves=walk(panel);assert.ok(!leaves.some(node=>node.tag==="script"));assert.ok(panel.textContent.includes("<script>"));
});
test("comparison status is never converted to zero gaps and inventory writes invalidate visible results",()=>{
  const context=app();
  for(const state of ["PENDING","STALE","NO_EVIDENCE","FAILED","NO_SOURCE_TEXT","OVERSIZE","UNAVAILABLE","CONTEXT_CHANGED"]) {
    context.comparison={state};const lines=vm.runInContext('comparisonSummary(comparison)',context);assert.equal(lines.length,1);assert.ok(!lines[0].includes("Gap 0"));
  }
  context.comparison=comparisonFixture;const card=vm.runInContext('comparisonPanel(comparison)',context);
  context.document.querySelectorAll=()=>[card];vm.runInContext('invalidateDisplayedComparisons()',context);
  assert.match(card.textContent,/pending/);assert.doesNotMatch(card.textContent,/Current/);
});

function comparisonPagingApp(next) {
  const context=app();const value=JSON.parse(JSON.stringify(comparisonFixture));value.identity="a".repeat(64);value.nextOffset=7;
  context.comparison=value;context.nextComparison=next;
  vm.runInContext('readRecovery.read=async()=>({ok:true,json:async()=>nextComparison});invalidations=[];',context);
  const panel=vm.runInContext('comparisonPanel(comparison,true,{vacancyId:10},"alex-de",data=>invalidations.push(data))',context);panel.isConnected=true;
  const button=panel.children.find(node=>node.tag==="button");button.remove=()=>{panel.children=panel.children.filter(node=>node!==button);};
  return {context,panel,button};
}
test("comparison paging preserves groups and clears old counts when identity or freshness changes",async()=>{
  const original=JSON.parse(JSON.stringify(comparisonFixture));original.identity="a".repeat(64);original.nextOffset=null;original.items=[{index:7,parent:3,name:"Next evidence",strength:"UNKNOWN",outcome:"NOT_ASSESSED",sourceExcerpt:"New proof"}];
  const normal=comparisonPagingApp(original);await normal.button.listeners.click();assert.match(normal.panel.textContent,/Next evidence/);assert.match(normal.panel.textContent,/Within group 4/);
  const changed=comparisonPagingApp({...original,identity:"b".repeat(64)});await changed.button.listeners.click();assert.match(changed.panel.textContent,/identity changed/);assert.doesNotMatch(changed.panel.textContent,/Current skills/);assert.equal(changed.context.invalidations[0].state,"PENDING");
  const stale=comparisonPagingApp({state:"STALE"});await stale.button.listeners.click();assert.match(stale.panel.textContent,/stale/);assert.doesNotMatch(stale.panel.textContent,/Covered 1/);
});
test("comparison paging late completion after profile or owner switch cannot repaint",async()=>{
  for(const change of ['profile="alex-at";','feedbackOwner="other";sessionEpoch="new";']) {
    const {context,panel,button}=comparisonPagingApp({});let finish;context.finishRead=resolve=>{finish=resolve;};
    vm.runInContext('readRecovery.read=()=>new Promise(resolve=>finishRead(resolve));',context);
    const read=button.listeners.click();await Promise.resolve();vm.runInContext(change,context);
    finish({ok:true,json:async()=>({state:"STALE"})});await read;
    assert.equal(context.invalidations.length,0);assert.doesNotMatch(panel.textContent,/Comparison is stale/);
  }
});
test("409-style vacancy rerender retains comparison states without replacing saved decisions",()=>{
  const context=app();context.example={vacancyId:10,title:"Synthetic",url:"https://example.test/1",ownerDecision:"NEED_MORE_INFO",ownerReasons:["SALARY_UNKNOWN","REMOTE_POLICY_UNKNOWN"],sourceFacts:{},comparison:comparisonFixture};
  const card=vm.runInContext('renderVacancy(example,"alex-de")',context);assert.match(card.textContent,/Covered 1/);
  context.example.comparison={state:"STALE"};context.card=card;vm.runInContext('renderVacancy(example,"alex-de",card)',context);
  assert.match(card.textContent,/stale/);assert.doesNotMatch(card.textContent,/Covered 1/);assert.match(card.textContent,/clarification/i);
});

test("negated comparison evidence is separate from assessable partitions",()=>{
  const context=app();const value=JSON.parse(JSON.stringify(comparisonFixture));
  value.items=[{index:0,parent:null,name:"Docker",strength:"UNKNOWN",outcome:"NOT_ASSESSED",displayOnly:true,reason:"NEGATED_REQUIREMENT",sourceExcerpt:"Docker not required"}];
  context.comparison=value;const panel=vm.runInContext('comparisonPanel(comparison,true)',context);
  assert.match(panel.textContent,/Negated requirement — excluded from requirement counts/);
  assert.match(panel.textContent,/Docker not required/);
});

test("v2 writes preserve unrelated panels while override invalidation stays source scoped",()=>{
  const context=app();context.value={state:"CURRENT",formulaVersion:"v2.0",section:"FITS",score:100,sourceId:11};
  const first=vm.runInContext('comparisonPanel(value,false,{vacancyId:1})',context);
  context.value={...context.value,sourceId:22};
  const second=vm.runInContext('comparisonPanel(value,false,{vacancyId:2})',context);
  context.document.querySelectorAll=()=>[first,second];
  vm.runInContext('invalidateDisplayedComparisons({action:"skills_v2_assess"})',context);
  assert.match(first.textContent,/100/);assert.match(second.textContent,/100/);
  vm.runInContext('invalidateDisplayedComparisons({action:"skills_v2_override",payload:{vacancyId:1,sourceId:11}})',context);
  assert.match(first.textContent,/pending/);assert.match(second.textContent,/100/);
});
