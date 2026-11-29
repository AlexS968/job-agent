const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

class Element {
  constructor(tag = "div") { this.tag = tag; this.children = []; this._text = ""; this.value = "ALL"; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  set textContent(value) { this._text = value; this.children = []; }
  get textContent() { return this._text + this.children.map(c => c.textContent ?? c).join(" "); }
  setAttribute() {}
  addEventListener() {}
}
function app() {
  const elements = new Map();
  const document = {querySelector: key => {
    if (!elements.has(key)) elements.set(key, new Element());
    return elements.get(key);
  }, querySelectorAll: () => [], createElement: tag => new Element(tag)};
  const context = vm.createContext({document, URL, URLSearchParams,
    location: {href: "https://example.test/", hash: ""}, window: {addEventListener() {}},
    fetch: async () => ({ok: true, json: async () => ({feedbackEnabled: false})}),
    createReadRecovery: () => ({cancel() {}, read() { throw Error("Unexpected read"); }})});
  vm.runInContext(fs.readFileSync(path.join(__dirname, "../lambda/app.js"), "utf8"), context);
  vm.runInContext("config = {feedbackEnabled: true};", context);
  return context;
}
const vacancy = {vacancyId: 1, title: "Synthetic Java Engineer", employer: "Synthetic employer",
  source: "HIMALAYAS", url: "https://himalayas.app/jobs/fixture", applicationUrl: "https://example.test/apply",
  advertisedDirection: "REMOTE_EUROPE", recommended: false, ownerDecision: "NEED_MORE_INFO",
  ownerReason: "SALARY_UNKNOWN", feedbackEvaluationId: 2, evaluationId: null,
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
  assert.match(text, /Your decision.*need more info.*earlier evaluation/);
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
  assert.match(card.textContent,/Posting date is unknown/);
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


test("LinkedIn role-location evidence is visible without enabling feedback", () => {
  const context=app();
  context.item={...vacancy,source:"LINKEDIN",recommended:true,evaluationId:7,
    explanation:{...vacancy.explanation,countryEvidence:"source 42, location: Role work location: Berlin, Germany"}};
  const card=vm.runInContext('renderVacancy(item,"alex-de")',context);
  assert.match(card.textContent,/Role work-location evidence: source 42/);
  assert.match(card.textContent,/Berlin, Germany/);
  assert.doesNotMatch(card.textContent,/Save decision/);
});
