const loadingIndicator = document.querySelector("#read-loading");
const loadingText = document.querySelector("#read-loading-text");
const readRecovery = createReadRecovery({status: (active, waking) => {
  loadingIndicator.hidden = !active;
  loadingText.textContent = waking ? "The database is waking up…" : "Loading data…";
}});
const browserSession = createBrowserSession({ended: clearPrivateViews, restored: restoreAuthority});
const readFetch = (url, options) => browserSession.read(url, options, (u, o) => readRecovery.read(u, o));
let config, sessionEpoch, feedbackOwner, profile = "alex-de", offset = 0;
let cohort = "CURRENT", visitedOffsets = [], nextOffset = null, pageMoveRequested = false;
const previousButton = document.querySelector("#previous");
const state = document.querySelector("#state");
const items = document.querySelector("#items");
const more = document.querySelector("#more");
const retry = document.querySelector("#retry");
const yieldState = document.querySelector("#yield-state");
const yieldItems = document.querySelector("#yield-items");
const yieldMore = document.querySelector("#yield-more");
const yieldRetry = document.querySelector("#yield-retry");
const qualityState = document.querySelector("#quality-state");
const qualityDetails = document.querySelector("#quality-details");
const qualityRetry = document.querySelector("#quality-retry");
let yieldOffset = 0;
const configPromise = fetch("/config", {cache:"no-store"}).then(r => { if (!r.ok) throw Error(); return r.json(); });
async function signIn() {
  sessionStorage.setItem("sign-in-view", selectedView());
  clearPrivateViews();
  location.assign(await browserSession.login());
}
async function restoreSession({preserveView = false} = {}) {
  const previousEpoch = sessionEpoch, previousOwner = feedbackOwner;
  config = await configPromise;
  const metadata = await browserSession.ensure();
  if (!metadata) return;
  const returnView = sessionStorage.getItem("sign-in-view");
  if (preserveView && previousEpoch && sessionEpoch === previousEpoch &&
      feedbackOwner === previousOwner && !returnView) return;
  sessionStorage.removeItem("sign-in-view");
  if (pageViews.includes(returnView)) history.replaceState(null,"",returnView === "vacancies" ? "/" : "#"+returnView);
  return selectView();
}
function restoreAuthority(metadata, {replaced = false} = {}) {
  const owner = JSON.stringify([metadata.issuer, metadata.subject]);
  if (!sessionEpoch || feedbackOwner !== owner) {
    sessionEpoch = crypto.randomUUID();
    authState.textContent = "";
  }
  feedbackOwner = owner;
  document.querySelector("#signin").hidden = true;
  document.querySelector("#site-navigation").hidden = false;
  document.querySelector("#welcome").hidden = true;
  document.querySelector("#vacancy-view").hidden = selectedView()!=="vacancies";
  document.querySelector("#signout").hidden = false;
  for (const id of ["profiles", "vacancy-filters", "quality-section", "yield-section", "source-report-filters"])
    document.querySelector("#"+id).hidden = false;
  if (replaced) {
    const restoredEpoch = sessionEpoch;
    // The read/write that detected the replacement is fenced, not retargeted.
    queueMicrotask(() => { if (sessionEpoch === restoredEpoch) selectView(); });
  }
}
function clearPrivateViews(reason) {
  clearSkillsPrivate();
  document.querySelector("#skills-list-counts").textContent="";
  const hadAuthority=Boolean(sessionEpoch);
  readRecovery.cancel();
  sessionEpoch = undefined; feedbackOwner = undefined;
  vacancyRequest++; vacancyContext++; reportRequest++; marketRequest++;
  offset = 0; visitedOffsets = []; nextOffset = null; yieldOffset = 0;
  for (const id of ["items", "yield-items", "quality-details", "source-report-rows", "source-report-boards", "market-analysis-rows", "market-analysis-boards", "enrichment-status"])
    document.querySelector("#"+id)?.replaceChildren();
  for (const id of ["profiles", "vacancy-filters", "quality-section", "yield-section", "source-report-filters", "signout"])
    document.querySelector("#"+id).hidden = true;
  document.querySelector("#source-report-results").hidden = true;
  document.querySelector("#market-analysis-results").hidden = true;
  document.querySelector("#signin").hidden = false;
  document.querySelector("#site-navigation").hidden = true;
  document.querySelector("#welcome").hidden = false;
  document.querySelector("#vacancy-view").hidden = true;
  document.querySelector("#action-needed").hidden = true;
  previousButton.hidden = true; more.hidden = true;
  for (const id of ["state", "yield-state", "quality-state", "source-report-state", "market-analysis-state"])
    document.querySelector("#"+id).textContent = "Sign in to view stored data.";
  if (reason === "REAUTHENTICATE") authState.textContent = "Sign in again to restore access. Pending decisions are retained.";
  else if (reason === "ENDED" && hadAuthority) authState.textContent = "Session ended. Sign in again; pending decisions are retained.";
  if (reason==="ENDED" && !hadAuthority) authState.textContent="";
  renderPendingDecisions();
}
function line(label, values) {
  const p = document.createElement("p");
  p.textContent = `${label}: ${values.length ? values.join(", ").replaceAll("_", " ").toLowerCase() : "none recorded"}`;
  return p;
}
const decisionReasons = {
  INTERESTED: [],
  NOT_INTERESTED: ["ROLE_MISMATCH", "SENIORITY", "LOCATION_OR_WORK_COUNTRY", "REMOTE_POLICY",
    "SALARY", "TECH_STACK", "COMPANY_OR_BUSINESS_MODEL", "OTHER"],
  NEED_MORE_INFO: ["WORK_COUNTRY_UNCONFIRMED", "SALARY_UNKNOWN", "REMOTE_POLICY_UNKNOWN",
    "ROLE_DETAILS_UNKNOWN", "OTHER"]
};
const decisionLabels = {INTERESTED:"Interested",NOT_INTERESTED:"Not a fit",NEED_MORE_INFO:"Needs clarification"};
const reasonLabels = {WORK_COUNTRY_UNCONFIRMED:"Work country",SALARY_UNKNOWN:"Salary",REMOTE_POLICY_UNKNOWN:"Remote terms",
  ROLE_DETAILS_UNKNOWN:"Role details",OTHER:"Other",ROLE_MISMATCH:"Role mismatch",SENIORITY:"Seniority",
  LOCATION_OR_WORK_COUNTRY:"Location or work country",REMOTE_POLICY:"Remote policy",SALARY:"Salary",
  TECH_STACK:"Tech stack",COMPANY_OR_BUSINESS_MODEL:"Company or business model"};
const decisionLabel = value => decisionLabels[value] || "No saved decision";
const reasonLabel = value => reasonLabels[value] || "Other condition";
const readable = value => value.replaceAll("_", " ").toLowerCase();
const pendingDecisionPrefix = "job-agent-pending-decision-v1:";
const maximumPendingDecisions = 20;
function pendingDecisionKey(owner, selectedProfile, vacancyId) {
  if (!owner) throw Error("Sign in before saving a decision.");
  return pendingDecisionPrefix + encodeURIComponent(owner) + ":" + selectedProfile + ":" + vacancyId;
}
function requestReasons(value) {
  return Object.hasOwn(value, "reasons") ? value.reasons : (value.reason ? [value.reason] : []);
}
function canonicalReasons(decision, values) {
  const allowed = decisionReasons[decision];
  if (!allowed || !Array.isArray(values) || values.some(x => typeof x !== "string" || !allowed.includes(x))
      || new Set(values).size !== values.length || (decision === "NEED_MORE_INFO" && !values.length)
      || (decision === "NOT_INTERESTED" && values.length !== 1)
      || (decision === "INTERESTED" && values.length)) throw Error("Choose valid reasons.");
  return allowed.filter(x => values.includes(x));
}
function savedReasons(value) {
  return value.ownerReasons ?? (value.ownerReason ? [value.ownerReason] : []);
}
const reasonText = values => values.map(reasonLabel).join(" · ");
function validPendingDecision(saved, selectedProfile, vacancyId) {
  return saved && ["context,decision,profile,reason,requestId,vacancyId", "context,decision,profile,reasons,requestId,vacancyId"].includes(Object.keys(saved).sort().join(","))
    && typeof saved.requestId === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(saved.requestId)
    && ["alex-de", "alex-at"].includes(saved.profile) && saved.profile === selectedProfile
    && Number.isSafeInteger(saved.vacancyId) && saved.vacancyId === vacancyId
    && saved.context && Object.keys(saved.context).sort().join(",") === "hash,version"
    && saved.context.version === "review-v1" && typeof saved.context.hash === "string" && /^[0-9a-f]{64}$/.test(saved.context.hash)
    && Object.hasOwn(decisionReasons, saved.decision)
    && (Object.hasOwn(saved, "reasons") ? (() => {
      try { return JSON.stringify(canonicalReasons(saved.decision, saved.reasons)) === JSON.stringify(saved.reasons); }
      catch { return false; }
    })() : (saved.decision === "INTERESTED" ? saved.reason === null : decisionReasons[saved.decision].includes(saved.reason)));
}
function sealPendingDecision(value) {
  const sealed = {...value, context:Object.freeze({...value.context})};
  if (Object.hasOwn(value,"reasons")) sealed.reasons=Object.freeze([...value.reasons]);
  return Object.freeze(sealed);
}
function readPendingDecision(owner, selectedProfile, vacancyId) {
  try {
    const raw = sessionStorage.getItem(pendingDecisionKey(owner, selectedProfile, vacancyId));
    if (raw === null) return null;
    if (raw.length > 1024) throw Error();
    const saved = JSON.parse(raw);
    if (!validPendingDecision(saved, selectedProfile, vacancyId)) throw Error();
    return sealPendingDecision(saved);
  } catch { throw Error("Saved pending decision is unavailable. Resolve browser storage before submitting another request."); }
}
function retainPendingDecision(owner, request) {
  const existing = readPendingDecision(owner, request.profile, request.vacancyId);
  if (existing) return existing;
  if (!validPendingDecision(request, request.profile, request.vacancyId)) throw Error("Decision context is unavailable; reload before saving.");
  let count = 0;
  for (let i = 0; i < sessionStorage.length; i++) {
    if (sessionStorage.key(i)?.startsWith(pendingDecisionPrefix)) count++;
  }
  if (count >= maximumPendingDecisions) throw Error("Pending decision capacity reached. Resolve saved requests before adding another.");
  const payload = JSON.stringify(request);
  if (payload.length > 1024) throw Error("Pending decision is too large; no request was sent.");
  try { sessionStorage.setItem(pendingDecisionKey(owner, request.profile, request.vacancyId), payload); }
  catch { throw Error("Pending decision could not be retained. Allow session storage before saving; no request was sent."); }
  return sealPendingDecision(JSON.parse(payload));
}
function clearResolvedDecision(owner, request) {
  const current = readPendingDecision(owner, request.profile, request.vacancyId);
  if (current && JSON.stringify(current) === JSON.stringify(request)) {
    sessionStorage.removeItem(pendingDecisionKey(owner, request.profile, request.vacancyId));
    return true;
  }
  return false;
}

async function readRecoveryVacancy(owner, selectedProfile, vacancyId, purpose="recovery", expectedCalculationId=null) {
  const requestToken = sessionEpoch;
  if (!owner || owner!==feedbackOwner || !requestToken) return null;
  const query = new URLSearchParams({profile:selectedProfile,source:"ALL",status:"ALL",vacancyId:String(vacancyId),limit:"1"});
  if(expectedCalculationId!==null)query.set("expectedCalculationId",skillsCalculationId(expectedCalculationId));
  const response = await readFetch("/vacancies?" + query, {cache:"no-store"});
  if (!response.ok) throw Error(purpose==="details" ? (response.status===413 ? "Stored details exceed the byte limit. Use the original posting; navigation and saved decisions are unchanged." : "Stored details could not be loaded. Close and reopen to retry.") : "Current context could not be refreshed. The saved request is retained.");
  const page = await response.json();
  if (feedbackOwner!==owner || sessionEpoch!==requestToken) return null;
  if (page.profile!==selectedProfile || page.items.length!==1 || page.items[0].vacancyId!==vacancyId || !page.items[0].reviewContext) {
    throw Error("The selected vacancy context is unavailable. The saved request is retained for review.");
  }
  return page.items[0];
}
let pendingReadGeneration = 0;
function renderPendingDecisions(clearCard = true) {
  const panel = document.querySelector("#pending-decisions"), controls = document.querySelector("#pending-decision-controls");
  const recoveryCard = document.querySelector("#pending-decision-card"), message = document.querySelector("#pending-decisions-state");
  if (clearCard) { ++pendingReadGeneration; recoveryCard.replaceChildren(); }
  controls.replaceChildren(); message.textContent = "";
  const owner = feedbackOwner, selectedProfile = profile;
  if (!owner || !sessionEpoch) { recoveryCard.replaceChildren(); panel.hidden = true; return; }
  try {
    const prefix = pendingDecisionPrefix + encodeURIComponent(owner) + ":" + selectedProfile + ":";
    for (let index = 0; index < sessionStorage.length; index++) {
      if (index >= maximumPendingDecisions + 4) throw Error("Pending request storage needs review; no requests were discarded.");
      const key = sessionStorage.key(index);
      if (!key?.startsWith(prefix)) continue;
      const suffix = key.slice(prefix.length), vacancyId = Number(suffix);
      if (!Number.isSafeInteger(vacancyId) || vacancyId<=0 || String(vacancyId)!==suffix) throw Error("Pending request identity needs review; no request was discarded.");
      const retained = readPendingDecision(owner,selectedProfile,vacancyId);
      if (!retained) throw Error("Pending request needs review; no replacement was created.");
      const button = document.createElement("button"); button.type = "button";
      button.textContent = `Review saved request ${controls.children.length + 1}`;
      button.addEventListener("click", async () => {
        const generation = ++pendingReadGeneration;
        const stillRetained = () => feedbackOwner===owner && profile===selectedProfile &&
          JSON.stringify(readPendingDecision(owner,selectedProfile,vacancyId))===JSON.stringify(retained);
        button.disabled = true;
        try {
          if (!stillRetained()) return;
          message.textContent = "Loading the saved request's current vacancy context…";
          const item = await readRecoveryVacancy(owner,selectedProfile,vacancyId);
          if (!item || generation!==pendingReadGeneration || !stillRetained() || selectedView()!=="vacancies") return;
          recoveryCard.replaceChildren(renderVacancy(item,selectedProfile));
          message.textContent = "Recovery card loaded independently of the active filters. Retry uses the original saved UUID and payload.";
        } catch (error) {
          if (generation===pendingReadGeneration && feedbackOwner===owner) message.textContent = error.message;
        } finally { button.disabled = false; }
      });
      controls.append(button);
    }
    panel.hidden = !controls.children.length && !recoveryCard.children.length;
  } catch (error) { panel.hidden = false; message.textContent = error.message; }
}

function appendFeedbackHistory(section, item, selectedProfile) {
  const owner = feedbackOwner, epoch = sessionEpoch;
  const button = document.createElement("button"); button.type = "button"; button.textContent = "Decision history";
  const history = document.createElement("div"); history.setAttribute("aria-live", "polite");
  let before;
  button.addEventListener("click", async () => {
    if (!epoch || sessionEpoch !== epoch || feedbackOwner !== owner) return;
    button.disabled = true;
    try {
      const query = new URLSearchParams({history:"decisions",profile:selectedProfile,vacancyId:String(item.vacancyId)});
      if (before) query.set("before",String(before));
      const response = await readFetch("/vacancies?"+query,{cache:"no-store"});
      if (!response.ok) throw Error("Decision history could not be loaded.");
      const data = await response.json();
      if (sessionEpoch !== epoch || feedbackOwner !== owner) return;
      if (!before) history.replaceChildren();
      for (const entry of data.items) history.append(paragraph(
        readableSourceDate(entry.recordedAt)+" — "+decisionLabel(entry.decision)+
        (requestReasons(entry).length ? " — "+reasonText(requestReasons(entry)) : "")));
      if (!data.items.length && !before) history.append(paragraph("No decision history recorded."));
      before = data.nextBefore; button.textContent = before ? "More decision history" : "Reload decision history";
    } catch (error) { if (feedbackOwner===owner && sessionEpoch===epoch) history.append(paragraph(error.message)); }
    finally { button.disabled = false; }
  });
  section.append(button,history);
}

function feedbackEditor(item, selectedProfile, replaceCard, onSaved) {
  const section = document.createElement("section");
  const heading = document.createElement("h3"); heading.textContent = "Your decision";
  const latest = document.createElement("p");
  latest.textContent = item.ownerDecision ?
    `${decisionLabel(item.ownerDecision)}${savedReasons(item).length ? " — " + reasonText(savedReasons(item)) : ""}` +
      (item.earlierDecisionContext ? " (recorded for an earlier or legacy context)" : "") :
    "No owner decision recorded.";
  section.append(heading, latest);
  if (!config.feedbackEnabled) { appendFeedbackHistory(section,item,selectedProfile); return section; }
  const owner = feedbackOwner, editorEpoch = sessionEpoch;
  let pendingRequest;
  try { pendingRequest = readPendingDecision(owner, selectedProfile, item.vacancyId); }
  catch (error) { section.append(paragraph(error.message)); return section; }
  if (!item.reviewContext && !pendingRequest) { appendFeedbackHistory(section,item,selectedProfile); return section; }
  const choice = document.createElement("select");
  const reason = document.createElement("select");
  const button = document.createElement("button"); button.type = "button"; button.textContent = "Save decision";
  const status = document.createElement("p"); status.setAttribute("role", "status");
  const choiceLabel = document.createElement("label"); choiceLabel.textContent = "Decision "; choiceLabel.append(choice);
  const reasonLabel = document.createElement("label"); reasonLabel.textContent = "Reason "; reasonLabel.append(reason);
  for (const value of ["", ...Object.keys(decisionReasons)]) {
    const option = document.createElement("option"); option.value = value;
    option.textContent = value ? decisionLabel(value) : "Choose a decision"; choice.append(option);
  }
  const reasonGroup = document.createElement("fieldset");
  let reasonChecks = [];
  const cancel = document.createElement("button"); cancel.type = "button"; cancel.textContent = "Cancel";
  function lockSelection(locked) {
    choice.disabled = locked; reason.disabled = locked; cancel.disabled = locked;
    for (const control of reasonChecks) control.disabled = locked;
  }
  function updateReasons() {
    reason.replaceChildren();
    for (const value of ["", ...(decisionReasons[choice.value] || [])]) {
      const option = document.createElement("option"); option.value = value;
      option.textContent = value ? (reasonLabels[value] || "Other condition") : "Choose a reason"; reason.append(option);
    }
    reasonLabel.hidden = choice.value !== "NOT_INTERESTED";
    cancel.hidden = !choice.value; button.hidden = !choice.value;
    reasonGroup.hidden = choice.value !== "NEED_MORE_INFO";
    reasonChecks = []; reasonGroup.replaceChildren();
    const legend = document.createElement("legend"); legend.textContent = "Clarification reasons — select one or more";
    reasonGroup.append(legend);
    if (choice.value === "NEED_MORE_INFO") for (const value of decisionReasons.NEED_MORE_INFO) {
      const label = document.createElement("label"), input = document.createElement("input");
      input.type = "checkbox"; input.value = value; input.checked = false;
      label.textContent = reasonLabels[value]; label.append(input); reasonGroup.append(label); reasonChecks.push(input);
    }
  }
  choice.addEventListener("change", updateReasons);

  updateReasons();
  function restorePending() {
    choice.value = pendingRequest.decision; updateReasons(); reason.value = pendingRequest.reason || "";
    for (const input of reasonChecks) input.checked = requestReasons(pendingRequest).includes(input.value);
    lockSelection(true); button.textContent = "Retry saved request";
    status.textContent = "An unconfirmed decision is retained in this tab. Resolve it before choosing a replacement.";
  }
  const refresh = document.createElement("button"); refresh.type = "button";
  refresh.textContent = "Refresh current context and saved decision"; refresh.hidden = true;
  const retire = document.createElement("button"); retire.type = "button";
  retire.textContent = "Retire this rejected request and enter a new decision"; retire.hidden = true;
  let rejectedRequest, refreshedItem;
  function stillPending(request) {
    return feedbackOwner === owner && sessionEpoch === editorEpoch && sessionEpoch && JSON.stringify(readPendingDecision(owner, selectedProfile, item.vacancyId)) === JSON.stringify(request);
  }
  refresh.addEventListener("click", async () => {
    refresh.disabled = true; retire.hidden = true; refreshedItem = null;
    const rejected = rejectedRequest;
    try {
      if (!rejected || !stillPending(rejected)) throw Error("Pending request changed. Reopen this card before recovery.");
      refreshedItem = await readRecoveryVacancy(owner,selectedProfile,item.vacancyId);
      if (!refreshedItem || !stillPending(rejected)) return;
      latest.textContent = refreshedItem.ownerDecision ?
        `${decisionLabel(refreshedItem.ownerDecision)}${savedReasons(refreshedItem).length ? " — " + reasonText(savedReasons(refreshedItem)) : ""}` +
          (refreshedItem.earlierDecisionContext ? " (recorded for an earlier or legacy context)" : "") : "No owner decision recorded.";
      retire.hidden = false;
      status.textContent = "Current context and latest saved decision refreshed. Retiring removes only this rejected local retry record. It does not cancel any earlier in-flight request or erase history.";
    } catch (error) {
      if (feedbackOwner === owner) status.textContent = error.message;
    } finally { refresh.disabled = false; }
  });
  retire.addEventListener("click", () => {
    try {
      if (!refreshedItem || !rejectedRequest || !stillPending(rejectedRequest)) {
        status.textContent = "Pending request changed. Refresh again before recovery."; return;
      }
      if (clearResolvedDecision(owner, rejectedRequest)) {
        if (replaceCard) replaceCard(refreshedItem);
        else section.replaceChildren(renderVacancy(refreshedItem, selectedProfile));
        renderPendingDecisions(false);
      }
    } catch (error) { status.textContent = error.message; }
  });
  if (pendingRequest) restorePending();
  button.addEventListener("click", async () => {
    if (!owner || feedbackOwner !== owner || !sessionEpoch || sessionEpoch !== editorEpoch) {
      status.textContent = "Sign in as the original owner before resolving this decision."; return;
    }
    button.disabled = true;
    try {
      // Re-read shared state: another editor may have retained a request since rendering.
      pendingRequest = readPendingDecision(owner, selectedProfile, item.vacancyId);
      if (!pendingRequest) {
        if (!choice.value || (choice.value === "NOT_INTERESTED" && !reason.value) || (choice.value === "NEED_MORE_INFO" && !reasonChecks.some(x => x.checked))) {
          status.textContent = "Choose a decision and its reason."; return;
        }
        pendingRequest = retainPendingDecision(owner, {requestId: crypto.randomUUID(), profile: selectedProfile,
          vacancyId: item.vacancyId, context: {version:item.reviewContext.version,hash:item.reviewContext.hash}, decision: choice.value,
          ...(choice.value === "NEED_MORE_INFO" ? {reasons:canonicalReasons(choice.value,reasonChecks.filter(x => x.checked).map(x => x.value))}
            : {reason:choice.value === "INTERESTED" ? null : reason.value})});
      }
      rejectedRequest = null; refreshedItem = null; refresh.hidden = true; retire.hidden = true;
      restorePending(); status.textContent = "Saving decision…";
      const submitted = pendingRequest;
      const response = await browserSession.write("/feedback", JSON.stringify(submitted));
      if (!response.ok) {
        if (response.status === 409 && stillPending(submitted)) {
          rejectedRequest = submitted; refresh.hidden = false;
        }
        const messages = {400:"Decision input is invalid. Reload before a new decision.",
          401:"Sign in again and reload to reconcile this decision.",403:"Owner access is required. No decision was confirmed.",
          409:"The saved request has stale or conflicting context. Resolve the original request by refreshing current context, then explicitly retire the rejected local record before a replacement; reload will retain it."};
        const failure = Error(messages[response.status] || "Decision was not confirmed.");
        failure.permanent = Boolean(messages[response.status]);
        throw failure;
      }
      const saved = await response.json();
      if (saved.reviewed !== true || saved.decision !== submitted.decision || JSON.stringify(requestReasons(saved)) !== JSON.stringify(requestReasons(submitted))
          || saved.context?.hash !== submitted.context.hash || !saved.feedbackId) {
        throw Error("Decision response was not confirmed.");
      }
      const resolved = clearResolvedDecision(owner, submitted);
      if (feedbackOwner !== owner) return;
      if (!resolved) {
        pendingRequest = readPendingDecision(owner, selectedProfile, item.vacancyId);
        if (pendingRequest) restorePending();
        return; // A late response must not overwrite a replacement editor/decision.
      }
      item.earlierDecisionContext = submitted.context.hash !== item.reviewContext?.hash;
      latest.textContent = `${decisionLabel(saved.decision)}` + (requestReasons(saved).length ? ` — ${reasonText(requestReasons(saved))}` : "")
        + (item.earlierDecisionContext ? " (recorded for an earlier context)" : "");
      status.textContent = "Decision saved. Earlier decisions remain in history.";
      item.reviewed = true; item.ownerDecision = saved.decision; item.ownerReason = saved.reason; item.ownerReasons = requestReasons(saved);
      item.feedbackId = saved.feedbackId;
      onSaved?.();
      pendingRequest = readPendingDecision(owner, selectedProfile, item.vacancyId);
      if (pendingRequest) restorePending();
      else { lockSelection(false); button.textContent = "Save decision"; }
      if (!pendingRequest && selectedProfile===profile && selectedView()==="vacancies" &&
          (vacancySelection().reviewed!=="ALL" || vacancySelection().ownerDecision!=="ALL")) await reloadVacancies();
    } catch (error) {
      if (feedbackOwner !== owner) return;
      status.textContent = error.message;
      if (!error.permanent) status.textContent += " Retry the saved request; reload restores it after sign-in in this tab.";
    } finally { button.disabled = false; renderPendingDecisions(false); }
  });
  cancel.addEventListener("click", () => {
    if (readPendingDecision(owner, selectedProfile, item.vacancyId)) {
      status.textContent = "Resolve the retained request before changing this decision."; return;
    }
    choice.value = ""; updateReasons(); status.textContent = "Selection cancelled. No decision was saved.";
  });
  section.append(choiceLabel, reasonLabel, reasonGroup, button, cancel, status, refresh, retire);
  appendFeedbackHistory(section,item,selectedProfile);
  return section;
}
const vacancyControls = {
  skills: {id:"vacancy-skills", initial:"NORMAL"},
  source: {id:"vacancy-source", initial:"ALL"}, status: {id:"vacancy-status", initial:"ALL"},
  publication: {id:"vacancy-publication", initial:"ALL"}, publishedFrom: {id:"vacancy-published-from", initial:""},
  publishedTo: {id:"vacancy-published-to", initial:""}, reviewed: {id:"vacancy-reviewed", initial:"ALL"},
  availability: {id:"vacancy-availability", initial:"ALL"}, geography: {id:"vacancy-geography", initial:"ALL"},
  arrangement: {id:"vacancy-arrangement", initial:"ALL"}, ownerDecision: {id:"vacancy-owner-decision", initial:"ALL"},
  sort: {id:"vacancy-sort", initial:"DEFAULT"},
};
let vacancyRequest = 0, vacancyContext = 0;
function vacancySelection() {
  return {cohort,...Object.fromEntries(Object.entries(vacancyControls).map(([key,control]) => [key,document.querySelector("#"+control.id).value]))};
}
function renderFilterChips() {
  const target=document.querySelector("#active-filters");target.replaceChildren();let count=0;
  for (const [key,control] of Object.entries(vacancyControls)) {
    const node=document.querySelector("#"+control.id);
    if (node.value===control.initial) continue;
    count++;const chip=document.createElement("button");chip.type="button";
    chip.textContent=`${key}: ${node.selectedOptions?.[0]?.textContent || node.value} ×`;
    chip.setAttribute("aria-label",`Remove ${key} filter`);
    chip.addEventListener("click",()=>{node.value=control.initial;publicationRangeState();return reloadVacancies();});target.append(chip);
  }
  document.querySelector("#more-filters-label").textContent=`More filters (${count})`;
  document.querySelector("#filter-panel-label").textContent=`Filters (${count})`;
}
function publicationRangeState() {
  const unknown = document.querySelector("#vacancy-publication").value === "UNKNOWN";
  for (const id of ["vacancy-published-from","vacancy-published-to"]) {
    const input = document.querySelector("#"+id); input.disabled = unknown;
    if (unknown) input.value = "";
  }
}
function reloadVacancies() {
  vacancyContext++;
  renderFilterChips();
  readRecovery.cancel(); offset = 0; visitedOffsets = []; nextOffset = null; return load();
}
function resetVacancyFilters() {
  sessionStorage.removeItem("job-agent-vacancy-sort");
  cohort = "CURRENT"; updateCohortControls();
  for (const control of Object.values(vacancyControls)) document.querySelector("#"+control.id).value = control.initial;
  publicationRangeState(); return reloadVacancies();
}
async function load() {
  renderPendingDecisions();
  const selectedProfile = profile, requestedOffset = offset, selection = vacancySelection();
  const request = ++vacancyRequest, requestedOwner = feedbackOwner, requestedToken = sessionEpoch;
  const isCurrent = () => request===vacancyRequest && requestedOwner===feedbackOwner && requestedToken===sessionEpoch &&
    selectedProfile===profile && JSON.stringify(selection)===JSON.stringify(vacancySelection()) && selectedView()==="vacancies";
  // Filter/profile changes reset offset to zero. Invalidate old decisions before
  // awaiting their replacement, but retain matching cards for further-page reads.
  if (requestedOffset === 0) items.replaceChildren();
  const country = selectedProfile === "alex-de" ? "Germany" : "Austria";
  document.querySelector("#selected-country").textContent = `${country} evaluation profile — vacancy review`;
  document.querySelectorAll("[data-profile]").forEach(button =>
    button.setAttribute("aria-pressed", String(button.dataset.profile === profile)));
  state.textContent = "Loading vacancies…";
  document.querySelector("#skills-list-counts").textContent="";
  more.hidden = true; previousButton.hidden = true;
  retry.hidden = true;
  try {
    const query = new URLSearchParams({profile:selectedProfile,...selection,offset:String(requestedOffset),limit:"20"});
    const response = await readFetch("/vacancies?" + query, {cache:"no-store"});
    if (response.status === 401 || response.status === 403) throw Error("Access expired or denied. Sign in again.");
    if (response.status === 400) throw Error("Check the selected filters and the From/To publication-date range, then retry.");
    if (response.status === 413) throw Error("Stored data exceeds the response limit. No vacancies were skipped; report this selection for correction.");
    if (response.status === 503) throw Error("This read or current/archive classification is unavailable. Retry later; saved decisions remain accessible.");
    if (!response.ok) throw Error("Vacancies could not be loaded. Please retry later.");
    const page = await response.json();
    if (!isCurrent()) return;
    renderSkillsListCounts(page,selection.skills);
    const enrichment = document.querySelector("#enrichment-status");
    enrichment.replaceChildren(renderEnrichmentStatus(page.enrichment || {}));
    enrichment.hidden = !sessionEpoch;
    if(page.items.some(item=>item.comparison?.formulaVersion==="v2.0") && ["DEFAULT","SKILL_MATCH"].includes(selection.sort)) {
      const blocks=[];let last, group;
      for(const item of page.items) {
        const c=item.comparison||{};
        const excluded=item.decision==="EXCLUDED"||item.countryEligibility==="INCOMPATIBLE"||item.candidateDecision==="NOT_CANDIDATE";
        const section=c.population==="ACTIONABLE"&&!excluded?c.section||"INSUFFICIENT_DATA":"OTHER";
        if(section!==last) {
          group=document.createElement(section==="BLOCKERS"?"details":"section");
          const heading=document.createElement(section==="BLOCKERS"?"summary":"h2");
          heading.textContent=({FITS:"Fits",INSUFFICIENT_DATA:"Insufficient data",SERIOUS_SHORTFALL:"Serious shortfall",BLOCKERS:"Blockers",OTHER:"Other observations"})[section];
          group.append(heading);blocks.push(group);last=section;
        }
        group.append(renderVacancy(item,selectedProfile));
      }
      items.replaceChildren(...blocks);
    }else items.replaceChildren(...page.items.map(item => renderVacancy(item, selectedProfile)));
    if(selection.sort==="DEFAULT"&&page.items.some(item=>item.comparison?.formulaVersion==="v2.0")) {
      document.querySelector("#vacancy-sort").value="SKILL_MATCH";
      vacancyControls.sort.initial="SKILL_MATCH";
    }
    showActionableNotices(page.enrichment || {});
    const scope = document.querySelector("#vacancy-status").selectedOptions[0].textContent;
    const range = page.items.length ? `${requestedOffset+1}–${requestedOffset+page.items.length} of ${page.total}` : `0 of ${page.total}`;
    state.textContent = `${cohortLabels[cohort]} · ${range} · ${country}. ` +
      (page.items.length ? "Results reflect this request; new intake may change later pages." : "No matching observations. Reset filters or choose another collection.");
    if (page.pageLimitReached) state.textContent += " Pagination limit reached; narrow the filters to inspect more matches.";
    nextOffset = page.nextOffset;
    more.hidden = nextOffset === null; previousButton.hidden = !visitedOffsets.length;
    more.disabled = false; previousButton.disabled = false;
    if (pageMoveRequested) {state.focus?.();state.scrollIntoView?.({block:"start"});pageMoveRequested=false;}
  } catch (error) {
    if (error.name === "AbortError") return;
    if (!isCurrent()) return;
    state.textContent = `${country} vacancies could not be loaded. ${error.message}`;
    retry.hidden = false;
  }
}
const cohortLabels = {CURRENT:"Current",HISTORICAL:"Historical archive",DECISIONS:"My decisions"};
function openCollection(selected) {
  cohort=selected;
  for (const control of Object.values(vacancyControls)) document.querySelector("#"+control.id).value=control.id==="vacancy-sort"?(sessionStorage.getItem("job-agent-vacancy-sort")||control.initial):control.initial;
  publicationRangeState();updateCohortControls();return reloadVacancies();
}
function updateCohortControls() {
  for (const option of document.querySelector("#vacancy-status").options || []) {
    if (option.value==="ALL") option.textContent=cohort==="CURRENT" ? "All current observations" : cohort==="HISTORICAL" ? "All historical observations" : "All saved decisions";
  }
  document.querySelectorAll("[data-cohort]").forEach(button => button.setAttribute("aria-pressed",String(button.dataset.cohort===cohort)));
  document.querySelector("#collection-title").textContent=cohortLabels[cohort];
}
function showActionableNotices(status) {
  const messages={BUDGET_EXHAUSTED:"Acquisition allowance is exhausted. Check Source report; this is not proof of account exhaustion.",
    CHECKPOINT_REQUIRED:"Acquisition accounting requires a verified checkpoint. See Source report.",
    CHECKPOINT_EXPIRED:"Acquisition accounting needs renewal. See Source report.",
    UNACCOUNTED_USAGE:"Acquisition usage requires reconciliation. See Source report.",
    ACCOUNTING_MISMATCH:"Acquisition accounting needs operator attention. See Source report."};
  const banner=document.querySelector("#action-needed");
  banner.textContent=[...new Set((status.notices || []).map(n=>messages[n.reason] || "Acquisition requires operator review. See Source report."))].join(" ");
  banner.hidden=!banner.textContent;
}
function paragraph(text) {
  const node = document.createElement("p"); node.textContent = text; return node;
}
function renderEnrichmentStatus(status) {
  const section = document.createElement("div");
  if (typeof status.pending !== "number") return section;
  section.append(paragraph(`LinkedIn descriptions waiting: ${status.pending}.` +
    (status.oldestPendingAt ? ` Oldest pending observation: ${readableSourceDate(status.oldestPendingAt)}.` : "")));
  const messages = {
    CHECKPOINT_REQUIRED: "Description acquisition is paused: the owner must record a confirmed provider budget checkpoint.",
    CHECKPOINT_EXPIRED: "Description acquisition is paused: refresh the checkpoint; it expired or has too little validity left for another collection.",
    UNACCOUNTED_USAGE: "Description acquisition is paused: reconcile other account use before recording a new checkpoint.",
    ACCOUNTING_MISMATCH: "Description acquisition is paused: provider accounting exceeded a reservation; review the discrepancy.",
    BUDGET_EXHAUSTED: "The confirmed description budget is reserved or exhausted. Review provider usage, refresh the checkpoint, or explicitly approve a bounded paid allowance."
  };
  for (const notice of status.notices || []) section.append(paragraph(messages[notice.reason] || "Description budget needs operator review."));
  if (status.checkpoint) section.append(paragraph(`Provider-confirmed free credits: ${status.checkpoint.providerConfirmedLeft}, as of ${readableSourceDate(status.checkpoint.confirmedAt)}. ` +
    `This is not a live balance. Unreconciled local record reservations: ${status.heldRecords ?? 0}. Gmail and other sources continue.`));
  return section;
}

function cleanEvidence(value) {
  return String(value || "").replace(/\bsource\s+\d+\s*,?\s*/gi,"").replace(/\bobservation\s+\d+\s*,?\s*/gi,"")
    .replace(/^location:\s*(Role work location:\s*)?/i,"").trim();
}
function savedDecisionText(item, selectedProfile) {
  const country=selectedProfile==="alex-de" ? "Germany" : "Austria";
  return `${decisionLabel(item.ownerDecision)}${savedReasons(item).length ? ": "+reasonText(savedReasons(item)) : ""} · ${country}` +
    (item.cohort==="HISTORICAL" ? " · Historical observation" : "") +
    (item.earlierDecisionContext ? " · Earlier version of this vacancy or profile" : "");
}
function cardDate(item) {
  const facts=item.dateFacts || {}, date=facts.publication || {};
  if (["DATE_ONLY","TIMESTAMP"].includes(date.kind) && date.value) {
    const updated=(item.source==="HIMALAYAS" && date.field==="pubDate") || ["updatedAt","updated_at","updatedDate","lastModified"].includes(date.field);
    return `${updated ? "Updated" : "Published"}: ${readableSourceDate(date.value)}` + (date.precision==="PROVIDER_APPROXIMATE" ? " (approximate)" : "");
  }
  return facts.firstStoredAt ? `First stored: ${readableSourceDate(facts.firstStoredAt)}` : "Publication date not established";
}
const SALARY_COPY = {"en": {"SALARY_NOT_COMPARABLE": "Pay is stated but cannot be compared with the profile currency or period; no conversion is assumed.", "SALARY_EVIDENCE_UNRESOLVED": "Source pay evidence is incomplete or conflicting; inspect Details.", "SALARY_FACTS_UNAVAILABLE": "Stored pay facts are unavailable; this does not mean the source omitted pay.", "BASE": "base salary"}, "de": {"SALARY_NOT_COMPARABLE": "Die Vergütung ist angegeben, aber Währung oder Zeitraum sind nicht mit dem Profil vergleichbar; keine Umrechnung wird angenommen.", "SALARY_EVIDENCE_UNRESOLVED": "Die Vergütungsbelege sind unvollständig oder widersprüchlich; Details prüfen.", "SALARY_FACTS_UNAVAILABLE": "Gespeicherte Vergütungsfakten sind nicht verfügbar; das bedeutet nicht, dass die Quelle keine Vergütung nennt.", "BASE": "Grundgehalt"}, "ru": {"SALARY_NOT_COMPARABLE": "Оплата указана, но её валюта или период несопоставимы с профилем; пересчёт не предполагается.", "SALARY_EVIDENCE_UNRESOLVED": "Данные об оплате неполны или противоречивы; проверьте Подробнее.", "SALARY_FACTS_UNAVAILABLE": "Сохранённые факты об оплате недоступны; это не означает, что источник не указал оплату.", "BASE": "базовая оплата"}};
function salaryExplanation(code, locale=document.documentElement?.lang || "en") {
  return (SALARY_COPY[locale] || SALARY_COPY.en)[code] || "";
}
function localizeSalaryQuestion(text) {
  const code=Object.keys(SALARY_COPY.en).find(key=>SALARY_COPY.en[key]===text);
  return code ? salaryExplanation(code) : text;
}
function payText(item,locale=document.documentElement?.lang || "en") {
  const facts=item.sourceFacts || {}, salary=facts.salary || {};
  const number=v=>typeof v==="number" ? new Intl.NumberFormat("en-GB",{maximumFractionDigits:2}).format(v) : "";
  const range=[...new Set([salary.minSalary,salary.maxSalary].filter(v=>v!=null))].map(number).join("–");
  const stated=range ? `${salary.qualifier==="AT_LEAST" ? "from " : ""}${range} ${salary.currency || "currency unconfirmed"} / ${salary.period || "period unconfirmed"}`+
    (salary.basis==="BASE" ? " · "+salaryExplanation("BASE",locale) : "") : "";
  const code=facts.salaryStatus==="UNAVAILABLE" ? "SALARY_FACTS_UNAVAILABLE" :
    ["AMBIGUOUS","CONFLICTING"].includes(facts.salaryStatus) ? "SALARY_EVIDENCE_UNRESOLVED" :
    (item.unknowns || []).find(code=>SALARY_COPY.en[code]);
  return [stated,code ? salaryExplanation(code,locale) : ""].filter(Boolean).join(" · ") || "Pay not established";
}

function outboundLink(url, label) {
  if (typeof url !== "string" || url.length > 2048 || /[\x00-\x1f\x7f]/.test(url)) return null;
  try {
    const parsed = new URL(url);
    if (parsed.protocol !== "https:" || !parsed.hostname || parsed.username || parsed.password) return null;
    const link = document.createElement("a");
    link.href = url; link.target = "_blank"; link.rel = "noopener noreferrer"; link.textContent = label;
    return link;
  } catch { return null; }
}

let comparisonEpoch=0;
function invalidateDisplayedComparisons(request=null) {
  // V2 assessment edits occur in Skills; returning to vacancies performs a fresh read.
  if(request&&["skills_v2_assess","skills_v2_classify"].includes(request.action))return;
  for(const panel of document.querySelectorAll(".skills-comparison")) {
    if(request?.action==="skills_v2_override"&&
       (panel.dataset.vacancy!==String(request.payload.vacancyId)||panel.dataset.source!==String(request.payload.sourceId)))continue;
    panel.replaceChildren(paragraph("Comparison pending; reload after the next successful batch."));
  }
  if(request?.action!=="skills_v2_override")comparisonEpoch++;
}
const COMPARISON_STATES = {PENDING:"Pending comparison — awaits a successful batch.",STALE:"Comparison is stale; no current result is shown.",
  NO_EVIDENCE:"No stored requirement evidence.",NO_SOURCE_TEXT:"Source text unavailable.",OVERSIZE:"Source text exceeds the supported bound.",
  FAILED:"Comparison processing failed; no current result is available.",UNAVAILABLE:"Comparison could not be loaded.",CONTEXT_CHANGED:"Source context changed; reload this vacancy."};
const COMPARISON_OUTCOMES = {COVERED:"Covered",GAP:"Gap",NOT_ASSESSED:"Needs assessment",RELATED_ONLY:"Related evidence only"};
function comparisonSummary(value) {
  const data=value || {state:"UNAVAILABLE"};
  if(data.state==="UNAVAILABLE"&&data.reason==="NOT_ACTIONABLE")return ["Other observation — outside actionable skill matching."];
  if(data.state!=="CURRENT")return [COMPARISON_STATES[data.state] || "Comparison unavailable."];
  if(data.formulaVersion==="v2.0") {
    const sections={FITS:"Fits",INSUFFICIENT_DATA:"Insufficient data",SERIOUS_SHORTFALL:"Serious shortfall",BLOCKERS:"Blockers"};
    return [data.population==="OTHER"?"Other observation":sections[data.section]||"Insufficient data",
      ...(data.category?["Required eligibility: "+data.category+(data.worst?" · "+readable(data.worst):"")]:[]),
      "Match with your skills: "+(data.score==null?"No score":Math.round(data.score)+"/100")+(data.preliminary?" · Preliminary":""),
      "Required coverage: "+(data.coverage==null?"No required items":Math.round(data.coverage*100)+"%")
        +(data.potential==null?"":" · Up to "+Math.round(data.potential)),
      ...(data.largestLosses?.length?["Largest base-score losses: "+data.largestLosses.map(x=>x.names.join(" or ")+" ("+x.points.toFixed(2)+" points)").join(", ")]:[]),
      ...(data.additionalRequirementsUnknown?["Some requirement wording could not be resolved."]:[])];
  }
  const rows=["Current skills comparison"];
  for(const [key,label] of [["REQUIRED","Required"],["PREFERRED","Preferred"],["UNKNOWN","Strength unknown"]]) {
    const counts=data.summary?.[key];
    if(counts)rows.push(label+": "+Object.entries(COMPARISON_OUTCOMES).map(([outcome,text])=>`${text} ${counts[outcome] ?? 0}`).join(" · "));
  }
  if(!data.summary || !Object.keys(data.summary).length)rows.push("No scorable requirement counts established.");
  if(data.additionalRequirementsUnknown || data.sourceStatus!=="COMPLETE")rows.push("Partial or incomplete evidence — this is not coverage of every vacancy requirement.");
  else rows.push("Counts describe stored requirement groups, not a suitability score.");
  return rows;
}
function comparisonPanel(value, details=false, item=null, selectedProfile=null, onState=null, onContextChanged=null) {
  const panel=document.createElement("section");panel.className="skills-comparison";
  if(item)panel.dataset.vacancy=String(item.vacancyId);
  if(value?.sourceId!=null)panel.dataset.source=String(value.sourceId);panel.setAttribute("aria-label","Skills comparison");
  for(const line of comparisonSummary(value))panel.append(paragraph(line));
  if(!details || value?.state!=="CURRENT")return panel;
  const owner=feedbackOwner, epoch=sessionEpoch, generation=comparisonEpoch, listRequest=vacancyContext;let loading=false;
  const rows=document.createElement("div"), state=paragraph("");panel.append(rows,state);
  function displayPage(data) {
    if(data.state!=="CURRENT") {panel.replaceChildren(...comparisonSummary(data).map(paragraph));if(onState)onState(data);return;}
    for(const node of [...(data.items||[])].sort((a,b)=>({REQUIRED:0,PREFERRED:1,MENTIONED:2}[a.importance]??3)-({REQUIRED:0,PREFERRED:1,MENTIONED:2}[b.importance]??3))) {
      const entry=document.createElement("div");entry.className="comparison-entry";
      if(data.formulaVersion==="v2.0") {
        if(node.unresolved){entry.append(paragraph("Unresolved requirement wording: "+node.unresolved.text));rows.append(entry);continue;}
        const choices=node.alternatives||[];
        entry.append(paragraph(choices.map(a=>a.name).join(" or ")+" · "+readable(node.importance)+" · "+
          (node.eligibility?readable(node.eligibility):"Optional")+" · "+(node.points==null?"Unassessed":node.points.toFixed(2)+" base points")));
        for(const edit of node.overrides||[])entry.append(paragraph("Owner correction recorded "+skillHistoryDate(edit.recordedAt)));
        if(node.importanceUncertain)entry.append(paragraph("Importance unclear; treated as preferred."));
        if(node.importance!=="REQUIRED")entry.append(paragraph("Missing an optional skill does not exclude this vacancy."));
        for(const a of choices) {
          const own=node.assessed?.[a.id];
          const effect=node.assessmentEffects?.[a.id];
          if(effect)entry.append(paragraph(({BLOCKER_POSSIBLE:"Assess this required fact: a blocker or shortfall is possible.",
            GROUP_BLOCKER_RULED_OUT:"Assess this alternative: known alternatives rule out a group blocker.",
            PREFERRED_ONLY:"This assessment affects only the preferred contribution."})[effect]));
          entry.append(paragraph("Your assessment: "+(own==null?"Not assessed":typeof own==="object"?Object.values(own).filter(x=>x!=null).join(" · "):String(own))
            +" · Target "+a.target+(a.targetSource==="default"?" (default)":"")+" · Eligibility floor "+a.floor));
          if(node.qualificationReasons?.[a.id])entry.append(paragraph(readable(node.qualificationReasons[a.id])));
          for(const quote of a.evidence||[])entry.append(paragraph(quote.text));
          for(const note of a.notes||[])entry.append(paragraph(note));
          const status=paragraph("");status.setAttribute("role","status");
          const validCard=()=>owner===feedbackOwner&&epoch===sessionEpoch&&selectedProfile===profile&&panel.isConnected;
          const submit=async request=>{
            if(!validCard())return;
            try {
              const pending=readSkillPending(owner);
              if(pending)throw Error("An earlier save needs confirmation in Skills. Reopen Skills to retry that request.");
              const current=await skillsRead("card",{vacancyId:item.vacancyId,sourceId:data.sourceId,...calculationArguments(item)},selectedProfile);
              if(!validCard())return;
              if(current.state!=="CURRENT"||current.identity!==data.identity||current.sourceRevision!==data.sourceRevision)
                throw Error("The requirement context changed. Reopen current Details before correcting it.");
              request.expectedRevision=current.writeRevision;
              const sealed=sealSkillRequest(owner,request);
              const confirmed=await sendSkillRequest(sealed);
              if(confirmed===true&&validCard())panel.replaceChildren(paragraph("Saved. Comparison pending."));
            }catch(error){if(validCard())panel.append(paragraph(error.message+" Open Skills to review the retained request."));}
          };
          if(own==null) {
            entry.append(skillButton("Assess "+a.name,async()=>{
              location.hash="skills";
              await loadSkills();return openSkillEditor(a.id,selectedProfile);
            }));
            if(["TECHNOLOGY","COMPETENCY"].includes(a.kind))entry.append(skillButton("I do not have this: "+a.name,async()=>{
              linkedZeroDraft=a.id;
              location.hash="skills";
              await loadSkills();
              linkedZeroDraft=a.id;
              await openSkillEditor(a.id,selectedProfile);
            }));
          }
          const corrections=document.createElement("details"), heading=document.createElement("summary");heading.textContent="Correct this requirement";
          const target=skillSelect([["","Keep target"],...scoreLevels.slice(1).map(([label],i)=>[String(i+1),(i+1)+" — "+label])],"");
          const importance=skillSelect([["","Keep importance"],["REQUIRED","Required"],["PREFERRED","Preferred"],["MENTIONED","Mentioned"]],"");
          corrections.append(heading,skillLabel("Score target (eligibility floor stays "+a.floor+")",target),skillLabel("Importance",importance),
            skillButton("Save correction",()=>{
              if(!target.value&&!importance.value){status.textContent="Choose a changed target or importance.";return;}
              return submit({action:"skills_v2_override",requestId:crypto.randomUUID(),profile:selectedProfile,expectedRevision:(data.writeRevision||data.inventoryRevision),
                payload:{vacancyId:item.vacancyId,sourceId:data.sourceId,identity:data.identity,sourceRevision:data.sourceRevision,alternative:a.id,target:target.value?Number(target.value):null,importance:importance.value||null}});
            }));
          entry.append(corrections,status);
        }
        rows.append(entry);continue;
      }
      const role=node.displayOnly ? (node.reason === "NEGATED_REQUIREMENT" ? "Negated requirement — excluded from requirement counts" : "Source mention / display only — excluded from requirement counts") :
        `${{REQUIRED:"Required",PREFERRED:"Preferred",UNKNOWN:"Strength unknown"}[node.strength] || "Strength unknown"} · ${COMPARISON_OUTCOMES[node.outcome] || "Needs assessment"}`;
      entry.append(paragraph(`${node.index+1}. ${node.operator ? (node.operator==="AND"?"ALL of the following (AND)":"ANY alternative (OR)") : node.name || "Stored requirement"} · ${role}`));
      if(node.parent!==null && node.parent!==undefined)entry.append(paragraph(`Within group ${node.parent+1}; parent groups may be on an earlier detail page.`));
      if(node.sourceExcerpt)entry.append(paragraph(`Source: ${node.sourceExcerpt}${node.excerptTruncated?" … [excerpt shortened]":""}`));
      for(const constraint of node.constraints || [])entry.append(paragraph(`Condition (${constraint.kind}): ${constraint.sourceExcerpt}${constraint.excerptTruncated?" … [excerpt shortened]":""}`));
      const assessed=node.assessed;
      if(assessed)entry.append(paragraph("Your assessment: "+[assessed.languageLevel,["LANGUAGE","EDUCATION","CERTIFICATION"].includes(node.kind)?null:assessed.level,assessed.years!==null?`${assessed.years} years`:null,assessed.version?`version ${assessed.version}`:null,assessed.qualificationConfirmed===true?"qualification confirmed":assessed.qualificationConfirmed===false?"qualification not held":null].filter(Boolean).join(" · ")));
      else if(node.actualLevel)entry.append(paragraph("Assessed level: "+node.actualLevel));
      if(node.reason)entry.append(paragraph(({CURATED_RELATION_ONLY:"Related skill evidence does not establish direct coverage.",CONSTRAINT_UNMAPPED_OR_MISSING:"A condition is unsupported or lacks comparable evidence.",INVENTORY_REMAP_REQUIRED:"Your assessment requires explicit remapping.",PUBLIC_ALIAS_REMAP_REQUIRED:"This term requires dictionary remapping.",CONSTRAINT_FAILED:"An explicit condition is not met.",INCOMPLETE_GROUP:"The group is incomplete; no definite coverage."})[node.reason] || (node.outcome==="NOT_ASSESSED"?"Assessment or comparable evidence is still needed.":"")));
      rows.append(entry);
    }
    state.textContent=data.detailsTruncated?"Stored comparison details were shortened; evidence may be incomplete.":data.detailsUnavailable?"This detail item exceeds the display bound; use the original posting.":"";
    if(Number.isInteger(data.nextOffset) && item && data.sourceId) {
      const button=document.createElement("button");button.type="button";button.textContent="More comparison evidence";
      button.addEventListener("click",async()=>{
        if(loading || feedbackOwner!==owner || sessionEpoch!==epoch || generation!==comparisonEpoch || selectedProfile!==profile)return;loading=true;button.disabled=true;
        try {
          const page=await skillsRead("card",{vacancyId:String(item.vacancyId),sourceId:String(data.sourceId),offset:String(data.nextOffset),...calculationArguments(item)},selectedProfile);
          if(feedbackOwner!==owner || sessionEpoch!==epoch || generation!==comparisonEpoch || selectedProfile!==profile || !panel.isConnected || listRequest!==vacancyContext)return;
          button.remove();
          if(page.state==="CONTEXT_CHANGED"){panel.replaceChildren(paragraph("Source context changed. Reload the current vacancy before reading evidence."));if(onContextChanged)await onContextChanged();return;}
          if(page.reasonContext==="UPDATED" && page.identity!==value.identity){panel.replaceChildren(paragraph("Skills calculation updated. Close and reopen Details for the current calculation; earlier evidence is not current."));if(onState)onState({state:"PENDING"});return;}
          if(page.state!=="CURRENT"){displayPage(page);return;}
          if(page.identity!==value.identity || page.inventoryRevision!==value.inventoryRevision || page.dictionaryVersion!==value.dictionaryVersion) {panel.replaceChildren(paragraph("Comparison identity changed. Close and reopen Details."));if(onState)onState({state:"PENDING"});return;}
          displayPage(page);
        }catch(error){if(feedbackOwner===owner && sessionEpoch===epoch){panel.replaceChildren(paragraph(error.message));if(onState)onState({state:"UNAVAILABLE"});}}
        finally{loading=false;}
      });panel.append(button);
    } else if(data.pageTruncated)state.textContent+=" More detail exists; open the original posting if it cannot be displayed here.";
  }
  displayPage(value);return panel;
}
function skillsCalculationId(value) {
  if(typeof value!=="string" || !/^[1-9][0-9]*$/.test(value))throw Error("Skills calculation identity is unavailable. Reload the current vacancy.");
  return value;
}
function renderSkillsListCounts(page,selection) {
  const counts=page.skillsCounts;
  if(page.skills!==selection || !counts || !Number.isSafeInteger(counts.normal) || counts.normal<0 ||
      !Number.isSafeInteger(counts.excluded) || counts.excluded<0 || page.total!==counts[selection==="EXCLUDED"?"excluded":"normal"]) {
    throw Error("Skills list counts are unavailable or inconsistent. Retry this read.");
  }
  document.querySelector("#skills-list-counts").textContent=`Normal: ${counts.normal} · Excluded by Skills: ${counts.excluded} · Selected list total: ${page.total}`;
}
function skillsExclusionText(value) {
  if(!value)return "";
  if(value.excluded===true)return `Excluded by Skills · ${value.blockerCount} mandatory requirement group(s) not met. Open Details for current evidence.`;
  return ({NOT_ACTIVATED:"Skills matching is not enabled.",NO_EVIDENCE:"No current Skills evidence; not excluded by Skills.",
    REQUIREMENTS_UNAVAILABLE:"Skills evidence is unavailable; not excluded by Skills.",CALCULATION_REQUIRED:"Skills calculation pending; not excluded by Skills.",
    STALE_EVIDENCE:"Skills calculation needs refreshing; not excluded by Skills.",NO_MANDATORY_BLOCKER:"Not excluded by Skills."})[value.reason] || "Skills exclusion evidence is unavailable.";
}
function calculationArguments(item) {
  const expected=item.expectedCalculationId??item.skillsExclusion?.calculationId;
  return expected==null?{}:{expectedCalculationId:skillsCalculationId(expected)};
}
function renderVacancy(item, selectedProfile, card = document.createElement("article")) {
  card.replaceChildren(); card.className="vacancy-card";card.dataset.vacancy=String(item.vacancyId);
  const badge=paragraph(savedDecisionText(item,selectedProfile));badge.className="decision-badge";card.append(badge);
  const heading=document.createElement("h3");
  const postingLink = outboundLink(item.url, item.title);
  if (postingLink) heading.append(postingLink);
  else heading.textContent=item.title;
  card.append(heading);
  const sources={LINKEDIN:"LinkedIn alert",HIMALAYAS:"Himalayas",CAREER_BOARDS:"Verified company career board"};
  const employer=paragraph(`${item.employer || "Employer not established"} (source claim) · ${sources[item.source] || "Stored source"}`);employer.className="employer";card.append(employer);
  const directions={GERMANY:"Germany",AUSTRIA:"Austria",REMOTE_EUROPE:"Remote Europe",REMOTE_WORLDWIDE:"Remote Worldwide",UNKNOWN:"Location not established"};
  const location=cleanEvidence(item.advertisedLocation || item.location) || directions[item.advertisedDirection] || directions.UNKNOWN;
  const arrangement={REMOTE:"Remote",HYBRID:"Hybrid",ONSITE:"On-site"}[item.workingArrangement] || item.sourceFacts?.arrangement || "Arrangement not established";
  const facts=document.createElement("div");facts.className="card-facts";
  for (const value of [location,[arrangement,item.sourceFacts?.contract,item.sourceFacts?.workload].filter(Boolean).join(" · "),payText(item),cardDate(item)]) facts.append(paragraph(value));
  card.append(facts);
  const exclusion=paragraph(skillsExclusionText(item.skillsExclusion));exclusion.className="skills-exclusion";card.append(exclusion);
  const compactComparison=comparisonPanel(item.comparison);card.append(compactComparison);
  const explanation=item.explanation || {questions:[],exclusions:[]};
  const conditions={SALARY_UNKNOWN:"Salary",SALARY_NOT_COMPARABLE:"Pay comparison",WORK_ELIGIBILITY_UNCONFIRMED:"Work country",
    SOURCE_COUNTRY_UNRESOLVED:"Work country",CONFLICTING_COUNTRY_ELIGIBILITY:"Conflicting work-country terms",REMOTE_POLICY_UNKNOWN:"Remote terms",
    ROLE_NOT_ESTABLISHED:"Role details",ROLE_CANDIDATE_UNCERTAIN:"Role details",CONTRACT_UNKNOWN:"Contract"};
  const labels=[...new Set((item.unknowns || []).map(code=>salaryExplanation(code) || conditions[code] || "Other condition"))];
  const assessment=paragraph(item.decision==="EXCLUDED" ? "Outside criteria: "+(explanation.exclusions || []).join(" ") :
    (explanation.decisionLabel || "No current assessment")+(labels.length ? " · To check: "+labels.join(" · ") : ""));
  assessment.className="assessment";card.append(assessment);
  const availability=item.dateFacts?.availability || {};
  const expired=item.expiresAt && Date.parse(item.expiresAt.replace(" ","T").replace(/([+-]\d{2})$/,"$1:00"))<=Date.now();
  card.append(paragraph(expired ? `Listed expiry passed: ${readableSourceDate(item.expiresAt)}; current availability unverified.` : ["OPEN","CLOSED"].includes(availability.status) && availability.checkedAt ?
    `Source-supported ${availability.status.toLowerCase()} · checked ${readableSourceDate(availability.checkedAt)}` : "Availability unverified"));
  if (["UNCERTAIN","REVIEW","EXHAUSTED","RETRYABLE_FAILURE"].includes(item.acquisitionStatus)) {
    const warning=paragraph("Description acquisition needs attention. See Source report.");warning.className="warning";card.append(warning);
  }
  const details=document.createElement("details"), detailsLabel=document.createElement("summary"), content=document.createElement("div");
  detailsLabel.textContent="Details";details.append(detailsLabel,content);
  const cardOwner=feedbackOwner,cardEpoch=sessionEpoch,cardRequest=vacancyContext;
  const cardCurrent=()=>cardOwner===feedbackOwner&&cardEpoch===sessionEpoch&&selectedProfile===profile&&cardRequest===vacancyContext&&card.isConnected!==false&&selectedView()==="vacancies";
  async function refreshCurrentCard() {
    if(!cardCurrent())return;
    content.replaceChildren(paragraph("Source context changed. Reading the current vacancy before showing evidence…"));
    try {
      const current=await readRecoveryVacancy(cardOwner,selectedProfile,item.vacancyId,"details");
      if(!cardCurrent()||!current)return;
      renderVacancy({...current,detailsAvailable:true},selectedProfile,card);
      card.append(paragraph("Source context changed. Current card refreshed; open Details for its current evidence."));
    } catch(error) {
      if(!cardCurrent())return;
      loaded=false;
      content.replaceChildren(paragraph(error.message+" Close and reopen Details to retry."));
    }
  }
  function displayDetails(full) {
    content.replaceChildren();
    exclusion.textContent=skillsExclusionText(full.skillsExclusion);
    if(full.comparison?.reasonContext==="UPDATED" || full.reasonContext==="UPDATED")
      content.append(paragraph("Skills calculation updated. These details describe the current calculation, not the earlier exclusion reason."));
    compactComparison.replaceChildren(...comparisonSummary(full.comparison).map(paragraph));
    content.append(comparisonPanel(full.comparison,true,full,selectedProfile,data=>compactComparison.replaceChildren(...comparisonSummary(data).map(paragraph)),refreshCurrentCard));
    const e=full.explanation || {};
    for (const text of [e.assessment,e.relevance,e.countryEvidence,...(e.exclusions || []),...(e.questions || []).map(localizeSalaryQuestion),e.nextAction].filter(Boolean)) content.append(paragraph(cleanEvidence(text)));
    content.append(paragraph("Facts are source claims and may be unverified. Advertised location and worldwide remote scope do not establish personal work authorization."));
    if (full.descriptionExcerpt) content.append(paragraph(full.descriptionExcerpt),paragraph(full.descriptionSource==="SUMMARY_FALLBACK" ? "Source summary; full description unavailable." : "Stored excerpt; inspect the original posting for the full text."));
    appendSourceFactDetails(content,full.sourceFacts || {});
    content.append(renderVacancyDates(full.dateFacts || {},full.source));
    appendFeedbackHistory(content,full,selectedProfile);
    if (full.summaryTruncated) content.append(paragraph("Some display text was shortened. The original posting remains the source of the full text."));
  }
  const comparisonGeneration=comparisonEpoch;
  let loaded=!item.skillsExclusion && !(item.detailsAvailable || (item.sourceFacts?.version && !item.sourceFacts?.detail)), loading=false;
  if (loaded) displayDetails(item);
  details.addEventListener("toggle",async()=>{
    detailsLabel.textContent=details.open ? "Collapse" : "Details";
    if (!details.open || loaded || loading) return;
    loading=true;content.replaceChildren(paragraph("Loading stored details…"));
    try {
      const expected=calculationArguments(item).expectedCalculationId??null;
      const refreshed=await readRecoveryVacancy(cardOwner,selectedProfile,item.vacancyId,"details",expected);
      if(!cardCurrent()||!refreshed)return;
      if (refreshed.reviewContext?.hash!==item.reviewContext?.hash) {await refreshCurrentCard();return;}
      if(item.skillsExclusion?.sourceId!=null) {
        const reason=await skillsRead("card",{vacancyId:String(item.vacancyId),sourceId:String(item.skillsExclusion.sourceId),...calculationArguments(item)},selectedProfile);
        if(!cardCurrent())return;
        if(reason.state==="CONTEXT_CHANGED" || (reason.sourceId!=null && refreshed.comparison?.sourceId!=null && String(reason.sourceId)!==String(refreshed.comparison.sourceId)) || (reason.sourceRevision && refreshed.comparison?.sourceRevision && reason.sourceRevision!==refreshed.comparison.sourceRevision)) {await refreshCurrentCard();return;}
        refreshed.comparison=reason;
        refreshed.skillsExclusion=reason.skillsExclusion||refreshed.skillsExclusion;
        refreshed.expectedCalculationId=expected;
      }
      if(comparisonGeneration!==comparisonEpoch)refreshed.comparison={state:"PENDING"};
      displayDetails(refreshed);loaded=true;
    } catch (error) {if(cardCurrent())content.replaceChildren(paragraph(error.message));}
    finally {loading=false;}
  });
  card.append(details);
  const editor=document.createElement("details"), label=document.createElement("summary");label.textContent="Decide";editor.append(label,
    feedbackEditor(item,selectedProfile,refreshed=>renderVacancy(refreshed,selectedProfile,card),()=>{badge.textContent=savedDecisionText(item,selectedProfile);}));
  card.append(editor);
  const apply = outboundLink(item.applicationUrl, "Apply on the advertised application site");
  if (apply) card.append(apply);
  if (!postingLink) card.append(paragraph("Posting link is unavailable in the saved evidence."));
  return card;
}

function appendSourceFactDetails(content, facts) {
  if (facts.salaryEvidence) content.append(paragraph("Source pay evidence: "+facts.salaryEvidence));
  for (const [key,label] of [["REQUIRED","Required"],["PREFERRED","Preferred"],["MENTIONED","Mentioned"]]) {
    if (facts.skillGroups?.[key]?.length) content.append(paragraph(label+": "+[...new Set(facts.skillGroups[key])].join(", ")));
  }
  if (facts.remoteEvidence) content.append(paragraph("Source remote terms: "+facts.remoteEvidence));
  if (facts.locationRestrictions?.length) content.append(paragraph("Countries reported by source: "+facts.locationRestrictions.join(", ")));
  for (const condition of [...new Set(facts.conditions || [])]) content.append(paragraph(condition));
  const priority = {REQUIRED:0,PREFERRED:1,MENTIONED:2}, seen = new Set();
  for (const skill of [...(facts.skills || [])].sort((a,b) => (priority[a.requirement] ?? 2)-(priority[b.requirement] ?? 2))) {
    const key = (skill.evidence || "").replace(/\s+/g," ").toLowerCase();
    if (!key || seen.has(key)) continue;
    seen.add(key); content.append(paragraph(`${skill.requirement}: ${skill.evidence}`));
  }
  if (facts.skillCandidates?.length) content.append(paragraph("Additional source names — normalization unverified"));
  for (const candidate of facts.skillCandidates || []) {
    content.append(paragraph(`${candidate.name} (${readable(candidate.requirement)})`));
    const key=(candidate.evidence || "").replace(/\s+/g," ").toLowerCase();
    if (key && !seen.has(key)) { seen.add(key); content.append(paragraph(candidate.evidence)); }
  }
  for (const requirement of facts.unparsedRequirements || []) {
    const key=(requirement.text || "").replace(/\s+/g," ").toLowerCase();
    if (key && !seen.has(key)) { seen.add(key); content.append(paragraph("Requirement text: " + requirement.text)); }
  }
  if (facts.skillCandidatesTruncated || facts.unparsedRequirementsTruncated) {
    content.append(paragraph("Additional source records remain in the stored observation."));
  }
  if (facts.description) content.append(paragraph(facts.description));
}
function readableSourceDate(value) {
  if (typeof value !== "string") return "unknown";
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value.split("-").reverse().join(".");
  const date = new Date(value.replace(" ","T").replace(/([+-]\d{2})$/,"$1:00"));
  if (Number.isNaN(date.getTime())) return "unknown";
  const iso = date.toISOString();
  return iso.slice(0,10).split("-").reverse().join(".") + " · " + iso.slice(11,16) + " (UTC)";
}
function renderVacancyDates(facts, source) {
  const section = document.createElement("section");
  const publication = facts.publication || {};
  const updated = (publication.field === "pubDate" && (source === "HIMALAYAS" || publication.namespace === "himalayas")) ||
    ["updatedAt","updated_at","updatedDate","lastModified"].includes(publication.field);
  const meaning = updated ? "update" : "publication";
  let label = updated ? "Source update time unknown" : "Publication date unknown";
  if (publication.kind === "TIMESTAMP" && publication.value) {
    label = `Source-reported ${meaning} time: ${readableSourceDate(publication.value)}` +
      (publication.precision === "PROVIDER_APPROXIMATE" ? " (provider-derived, approximate)" : " (source claim, not independently verified)");
  } else if (publication.kind === "DATE_ONLY" && publication.value) {
    label = `Source-reported ${meaning} date: ${readableSourceDate(publication.value)} (date only; no exact time)` +
      (publication.precision === "PROVIDER_APPROXIMATE" ? " (provider-derived, approximate)" : "");
  } else if (publication.kind === "RELATIVE" && publication.wording) {
    label = `Source publication wording: “${publication.wording}”` +
      (publication.referenceTime ? `, as observed at ${readableSourceDate(publication.referenceTime)}` : ", reference time unavailable") +
      ". Exact publication date unknown; this is not today's age.";
  }
  if (publication.explanation && publication.kind === "UNKNOWN") label += ". " + publication.explanation;
  section.append(paragraph(label), paragraph(facts.firstStoredAt
    ? `First stored in Job Agent: ${readableSourceDate(facts.firstStoredAt)}` : "First storage time unknown"));
  if (facts.firstAlertReceivedAt) section.append(paragraph(`First alert received: ${readableSourceDate(facts.firstAlertReceivedAt)}` +
    (facts.latestAlertReceivedAt !== facts.firstAlertReceivedAt ? `; latest alert received: ${readableSourceDate(facts.latestAlertReceivedAt)}` : "") +
    ". Alert receipt is not publication."));
  const availability = facts.availability || {};
  section.append(paragraph(["OPEN", "CLOSED"].includes(availability.status) && availability.checkedAt
    ? `Source-supported ${availability.status.toLowerCase()} as of ${readableSourceDate(availability.checkedAt)}; not a live guarantee.`
    : "Current availability unverified. Retrieval errors, expiry and provider flags do not establish closure."));
  const details = document.createElement("details"), summary = document.createElement("summary");
  summary.textContent = "Date and availability evidence"; details.append(summary);
  for (const evidence of facts.publicationEvidence || []) {
    details.append(paragraph(`Source ${evidence.namespace || "unknown"}, field ${evidence.field || "unknown"}: ` +
      `${evidence.wording || evidence.value || "unknown"}; precision ${readable(evidence.precision || "UNKNOWN")}; observed ${readableSourceDate(evidence.observedAt)}.`));
    if (evidence.relativeWording) {
      const comparison = {COMPATIBLE:"Compatible with the approximate reported date",CONTRADICTORY:"Contradicts the reported date",
        UNINTERPRETED:"Wording could not be compared",ABSOLUTE_UNUSABLE:"Reported absolute date is unusable",RELATIVE_ONLY:"Relative wording only"};
      details.append(paragraph(`Additional relative wording: ${evidence.relativeWording}; reference ${readableSourceDate(evidence.referenceTime)}. ${comparison[evidence.comparisonStatus] || "Comparison unavailable"}.`));
    }
    if (evidence.reportedWording) details.append(paragraph(`Original absolute date wording: ${evidence.reportedWording}. Provider claim, not independently verified.`));
  }
  if (availability.namespace) details.append(paragraph(`Availability source ${availability.namespace}; basis ${readable(availability.basis)}.`));
  if (facts.publicationDisagreement) details.append(paragraph("Stored publication claims cannot be reconciled; no publication update is inferred."));
  if (facts.evidenceLimitReached) details.append(paragraph("Publication comparison is limited to 50 distinct usable absolute claims; no resolved date is claimed."));
  section.append(details);
  return section;
}

function codes(values) {
  const entries = Object.entries(values || {});
  return entries.length ? entries.map(([code, count]) => `${code.replaceAll("_", " ").toLowerCase()}: ${count}`).join("; ") : "none recorded";
}
async function loadQuality() {
  const selectedEpoch = sessionEpoch;
  if (!selectedEpoch) return;
  const selectedProfile = profile;
  const country = selectedProfile === "alex-de" ? "Germany" : "Austria";
  qualityState.textContent = `Loading ${country} explanation…`;
  qualityDetails.replaceChildren(); qualityRetry.hidden = true;
  try {
    const result = await readFetch("/quality?" + new URLSearchParams({profile:selectedProfile}),
      {cache:"no-store"});
    if (!result.ok) throw Error("Explanation is temporarily unavailable.");
    const data = await result.json();
    if (selectedProfile !== profile || selectedEpoch !== sessionEpoch) return;
    qualityState.textContent = data.stored === 0 ?
      `No vacancies are stored from active verified sources in this sample for ${country}.` :
      `Of ${data.stored} distinct stored vacancies, ${data.roleRelevant} have a relevant role and ` +
      `${data.shortlisted} have a confirmed ${country} location and reach the useful shortlist.`;
    const funnel = document.createElement("p");
    funnel.textContent = `Where the ${data.stored} stored vacancies stand: ${codes(data.stages)}. ` +
      "These stages are mutually exclusive; a missing evaluation is not an owner rejection.";
    const evidence = document.createElement("p");
    evidence.textContent = `Overlapping evidence (do not add these counts): exclusions — ${codes(data.exclusions)}; ` +
      `unknown conditions — ${codes(data.unknowns)}.`;
    const feedback = document.createElement("p");
    const decisions = data.feedback.map(row =>
      `${readable(row.decision)}${row.reason ? " / " + readable(row.reason) : ""}: ${row.count}`).join("; ");
    feedback.textContent = `${data.feedbackVacancies} of ${data.stored} distinct stored vacancies have an owner ` +
      `decision for ${country}. Latest decision per vacancy: ${decisions || "none"}. ` +
      "Owner judgments are separate from agent evaluations; applications are not tracked." +
      (data.feedbackVacancies < 10 ? " This small feedback sample supports no trend conclusion." : "");
    const limits = document.createElement("p");
    limits.textContent = `All stored observations from currently active verified sources as of ${readableSourceDate(data.asOf)}; ` +
      `current profile ${data.profileVersion || "not registered"}, ${data.policyVersion}, ${data.countryEvidencePolicy}. ` +
      `${data.crossSourceOverlap} vacancies are linked to multiple active sources; Germany and Austria ` +
      "counts can refer to the same vacancy. This sample is not the whole job market.";
    const comparison = document.createElement("p");
    const c = data.comparison;
    comparison.textContent = `Version check: ${c.summary} Latest ${data.profileVersion || "none"}: ` +
      `${c.currentEvaluated} evaluated; prior ${c.previousVersion || "none"}: ` +
      `${c.previousEvaluated} evaluated; ${c.matchedVacancies} matched vacancies, ` +
      `${c.pairedFeedback} with decisions on both versions. Source processing versions in the ` +
      `bounded sample: ${codes(data.sourceVersions)}.`;
    qualityDetails.append(funnel, evidence, feedback, limits, comparison);
    if (data.examples.length) {
      const list = document.createElement("ul");
      for (const example of data.examples) {
        const item = document.createElement("li");
        const link = outboundLink(example.url, example.title);
        item.append(`${readable(example.stage)}: `, link || example.title); list.append(item);
      }
      const heading = document.createElement("h3"); heading.textContent = "Examples from stored evaluations";
      qualityDetails.append(heading, list);
    }
  } catch (error) {
    if (error.name === "AbortError") return;
    if (selectedProfile !== profile || selectedEpoch !== sessionEpoch) return;
    qualityState.textContent = `${country} explanation could not be loaded. ${error.message}`;
    qualityRetry.hidden = false;
  }
}
async function loadYield() {
  const selectedEpoch = sessionEpoch;
  if (!selectedEpoch) return;
  const selectedProfile = profile;
  yieldState.textContent = "Loading source counts…";
  yieldMore.hidden = true;
  yieldRetry.hidden = true;
  try {
    const query = new URLSearchParams({profile:selectedProfile,offset:String(yieldOffset),limit:"20"});
    const result = await readFetch("/yield?" + query, {cache:"no-store"});
    if (!result.ok) throw Error("Source counts are temporarily unavailable. Use Retry source counts.");
    const data = await result.json();
    if (selectedProfile !== profile || selectedEpoch !== sessionEpoch) return;
    if (yieldOffset === 0) yieldItems.replaceChildren();
    for (const entry of data.rows) {
      const card = document.createElement("article");
      const heading = document.createElement("h3");
      heading.textContent = `${entry.source} · ${entry.profile === "alex-de" ? "Germany" : "Austria"} (${entry.profileVersion})`;
      const counts = document.createElement("p");
      counts.textContent = `Observed listings: ${entry.observed}; distinct stored vacancies: ${entry.stored}; current evaluations: ${entry.evaluated}; useful shortlist: ${entry.shortlisted}.`;
      const losses = document.createElement("p");
      losses.textContent = `Excluded: ${entry.excluded}; unmatched roles: ${entry.roleUnmatched}; country evidence unknown: ${entry.countryUnknown}; without a current evaluation: ${Math.max(0, entry.stored-entry.evaluated)}.`;
      card.append(heading, counts, losses, line("Exclusion reasons", [codes(entry.exclusions)]),
        line("Unknown conditions", [codes(entry.unknowns)]));
      yieldItems.append(card);
    }
    yieldState.textContent = data.rows.length ?
      `All stored observations as of ${readableSourceDate(data.rows[0].asOf)}. Policy ${data.policyVersion}; country evidence ${data.countryEvidencePolicy}. Cross-source overlap: ${data.rows[0].crossSourceOverlap} vacancies. Source counts can overlap.` :
      "No active sources or registered country profiles in this view. Zero here does not describe all vacancies on a platform or in a country.";
    if (data.nextOffset !== null) { yieldOffset = data.nextOffset; yieldMore.hidden = false; }
  } catch (error) {
    if (error.name === "AbortError") return;
    if (selectedProfile !== profile || selectedEpoch !== sessionEpoch) return;
    yieldState.textContent = error.message; yieldRetry.hidden = false;
  }
}
const reportDays = document.querySelector("#report-days");
const reportGeography = document.querySelector("#report-geography");
const reportState = document.querySelector("#source-report-state");
const reportRetry = document.querySelector("#source-report-retry");
const authState = document.querySelector("#auth-state");
let reportRequest = 0;

// Skills requests are owner/issuer scoped and separate from vacancy feedback recovery.
let skillsScope = ["alex-de","alex-at","ALL"].includes(new URLSearchParams(location.search).get("skillProfile"))?new URLSearchParams(location.search).get("skillProfile"):"alex-de", skillsMode = "inventory", skillsOffset = 0, skillsNext = null;
let skillEntries = [], skillBody = null, skillEditorRow = null, skillEditorSkill = null, skillEditorStatus = null, skillEditorSave = null, skillEditorSaved = false;
let skillsPrevious = [], skillsListGeneration = 0, skillsEditorGeneration = 0, skillsWriteBusy = false;
let skillsReadsBusy = 0, skillsExportBusy = false, skillsExportGeneration = 0, skillsExportUrl = null;
const skillsState = document.querySelector("#skills-state"), skillsEditor = document.querySelector("#skills-editor");
const skillsPendingPrefix = "job-agent-skills-pending-v1:";
const skillLevels = ["NOT_ASSESSED", "NONE", "BASIC", "GOOD", "EXCELLENT"];
const skillLevelLabels = {NOT_ASSESSED:"Not assessed",NONE:"NONE",BASIC:"BASIC",GOOD:"GOOD",EXCELLENT:"EXCELLENT"};
const scoreLevels = [["None", "I do not know it and have not worked with it. An explicit decision, not \"forgot to assess\"."], ["Familiar", "I understand what it is for; I read or saw it. I have not worked with it on real tasks myself."], ["Basic", "I have solved simple work or project tasks myself. Non-trivial cases need help or documentation."], ["Confident", "I solve typical tasks independently, know common pitfalls and can maintain it in production."], ["Expert", "I design solutions, handle complex and non-standard cases, can teach others and choose the approach."]];
const skillUuid = value => typeof value === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value);
const skillCanonical = value => JSON.stringify(value, function(_key, item) {
  return item && typeof item === "object" && !Array.isArray(item)
    ? Object.fromEntries(Object.keys(item).sort().map(key=>[key,item[key]])) : item;
});
function skillButton(label, action) {
  const button=document.createElement("button");button.type="button";button.textContent=label;button.addEventListener("click",action);return button;
}
function skillLabel(text, control) {
  const label=document.createElement("label");label.append(text,control);return label;
}
function skillSelect(options, value) {
  const select=document.createElement("select");
  for(const [key,text] of options) {const option=document.createElement("option");option.value=key;option.textContent=text;select.append(option);}
  select.value=value;return select;
}
function skillInput(type, value="") { const input=document.createElement("input");input.type=type;input.value=value??"";return input; }
function skillsActive(owner, epoch) { return owner===feedbackOwner && epoch===sessionEpoch && selectedView()==="skills"; }
function clearSkillsPrivate() {
  skillsListGeneration++;skillsEditorGeneration++;skillsWriteBusy=false;skillsReadsBusy=0;
  clearSkillExport();
  document.querySelector("#skills-confirmation").textContent="";
  for(const id of ["skills-results","skills-editor","skills-pending-controls"]) document.querySelector("#"+id)?.replaceChildren();
  skillsEditor.replaceChildren(); skillsEditor.hidden=true;
  document.querySelector("#skills-matching-controls").replaceChildren();
  for(const id of ["skills-view","skills-pending"]) document.querySelector("#"+id).hidden=true;
  skillsOffset=0;skillsPrevious=[];skillsNext=null;skillEntries=[];skillBody=null;skillEditorRow=null;skillEditorSkill=null;skillEditorStatus=null;skillEditorSave=null;
}
function renderSkillsBusy() {
  const busy = skillsReadsBusy > 0 || skillsWriteBusy || skillsExportBusy;
  document.querySelector("#skills-view").setAttribute("aria-busy", String(busy));
  if (skillEditorSave) skillEditorSave.setAttribute("aria-busy", String(skillsWriteBusy));
  const copy = document.querySelector("#skills-copy");
  copy.disabled = skillsWriteBusy || skillsExportBusy;
  copy.setAttribute("aria-busy", String(skillsExportBusy));
}
function closeSkillEditor({generation = skillsEditorGeneration, focus = true} = {}) {
  if (generation !== skillsEditorGeneration) return false;
  const entry = skillEntries.find(item => item.skillId === skillEditorSkill);
  skillsEditorGeneration++;
  skillsEditor.hidden = true;
  skillsEditor.replaceChildren();
  // Retain a stable hidden host instead of stranding the section inside a detached row.
  document.querySelector("#skills-view").append(skillsEditor);
  skillEditorRow = null; skillEditorSkill = null; skillEditorStatus = null; skillEditorSave = null;
  skillEditorSaved = false;
  renderSkillRows();
  if (focus) entry?.editButton?.focus?.();
  return true;
}
function clearSkillExport() {
  skillsExportGeneration++; skillsExportBusy = false;
  if (skillsExportUrl) URL.revokeObjectURL(skillsExportUrl);
  skillsExportUrl = null;
  document.querySelector("#skills-export-download").hidden = true;
  document.querySelector("#skills-export-download").removeAttribute?.("href");
  document.querySelector("#skills-export-state").textContent = "";
  renderSkillsBusy();
}
function validSkillRequest(data) {
  if(!data || !["alex-de","alex-at","ALL"].includes(data.profile) || !skillUuid(data.requestId) || data.requestId[14]!=="4" || !/^[89ab]$/.test(data.requestId[19]) || !skillUuid(data.expectedRevision)) return false;
  const keys=Object.keys(data).sort().join(",");
  if(data.action==="skills_v2_classify")return keys==="action,expectedRevision,payload,profile,requestId,skillId" &&
    skillUuid(data.skillId) && Object.keys(data.payload||{}).sort().join(",")==="classification,dictionaryVersion" &&
    [null,"HARD","SOFT","UNCLASSIFIED"].includes(data.payload.classification);
  if(data.action==="skills_v2_override")return keys==="action,expectedRevision,payload,profile,requestId" &&
    data.profile!=="ALL"&&typeof data.payload?.identity==="string"&&skillUuid(data.payload.alternative);
  if(data.action==="skills_v2_activate")return keys==="action,expectedRevision,payload,profile,requestId"&&data.profile==="ALL"&&skillCanonical(data.payload)==='{"confirm":true}';
  if(keys!=="action,expectedRevision,payload,profile,requestId,skillId" || !skillUuid(data.skillId))return false;
  const p=data.payload;
  if(data.action==="skills_v2_assess")return p?.scale==="v2.0" && ["self","migration_confirmed"].includes(p.source)
    && (p.level===null || Number.isInteger(p.level)&&p.level>=0&&p.level<=4)
    && [null,"HARD","SOFT","UNCLASSIFIED"].includes(p.classification)
    && typeof p.dictionaryVersion==="string" && Array.isArray(p.from) && p.from.every(skillUuid);
  if(data.action!=="skills_inventory" || !p || Object.keys(p).sort().join(",")!=="dictionaryVersion,evidence,from,languageLevel,level,qualificationConfirmed,version,years")return false;
  return true
    && skillLevels.includes(p.level) && (p.years===null || typeof p.years==="number" && Number.isFinite(p.years) && p.years>=0 && p.years<=100)
    && (p.version===null || typeof p.version==="string" && p.version.length>0 && p.version.length<=80)
    && [null,"A1","A2","B1","B2","C1","C2"].includes(p.languageLevel)
    && (p.qualificationConfirmed===null || typeof p.qualificationConfirmed==="boolean")
    && (!(p.languageLevel!==null || p.qualificationConfirmed!==null) || p.level==="NOT_ASSESSED")
    && typeof p.evidence==="string" && new TextEncoder().encode(p.evidence).length<=512
    && typeof p.dictionaryVersion==="string" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/.test(p.dictionaryVersion)
    && Array.isArray(p.from) && p.from.length<=256 && p.from.every(skillUuid) && new Set(p.from).size===p.from.length
    && JSON.stringify(p.from)===JSON.stringify([...p.from].sort());
}
function readSkillPending(owner=feedbackOwner) {
  if(!owner)return null;
  const raw=sessionStorage.getItem(skillsPendingPrefix+encodeURIComponent(owner));
  if(raw===null)return null;
  let value;try {value=JSON.parse(raw);} catch {throw Error("Retained assessment is unreadable. Resolve browser storage before saving another assessment.");}
  if(!validSkillRequest(value))throw Error("Retained assessment is invalid. No write was attempted; resolve this retained record first.");
  return value;
}
function sealSkillRequest(owner, request) {
  if(readSkillPending(owner))throw Error("Resolve the retained assessment request before preparing another save.");
  if(!validSkillRequest(request))throw Error("Choose valid assessment evidence before saving.");
  const payload=skillCanonical(request);
  sessionStorage.setItem(skillsPendingPrefix+encodeURIComponent(owner),payload);
  if(sessionStorage.getItem(skillsPendingPrefix+encodeURIComponent(owner))!==payload)throw Error("Assessment could not be retained; no write was attempted.");
  return JSON.parse(payload);
}
function renderSkillRows() {
  if(!skillBody)return;
  skillBody.replaceChildren(...skillEntries.flatMap(entry=>
    !skillsEditor.hidden&&entry.skillId===skillEditorSkill&&skillEditorRow ? [entry.row,skillEditorRow] : [entry.row]));
}
function renderSkillPending() {
  const box=document.querySelector("#skills-pending"), controls=document.querySelector("#skills-pending-controls");controls.replaceChildren();
  try {
    const request=readSkillPending();box.hidden=!request||skillEntries.some(e=>e.skillId===request.skillId);
    if(request&&!box.hidden) {
      document.querySelector("#skills-pending-state").textContent="One skill save needs confirmation. You can continue browsing.";
      controls.append(request.action==="skills_v2_activate"
        ? skillButton("Retry activation",()=>sendSkillRequest(request))
        :request.action==="skills_v2_override"?skillButton("Retry requirement correction",()=>sendSkillRequest(request))
        : skillButton("Review this save",()=>openSkillEditor(request.skillId,request.profile)));
    }
    for(const entry of skillEntries)entry.assessmentCell.textContent=skillAssessmentText(entry.v2??entry.assessment,entry.kind)+(request?.skillId===entry.skillId?" · Save unconfirmed":"");
    if(skillEditorSave&&!skillEditorSaved)skillEditorSave.disabled=skillsWriteBusy||!config?.feedbackEnabled||skillEditorSave.dataset?.inactive==="true";
  } catch(error) {
    box.hidden=false;document.querySelector("#skills-pending-state").textContent="A local save record needs attention. Browsing is still available; it has not been discarded.";
    controls.append(paragraph(error.message));
  } finally { renderSkillsBusy(); }
}
function skillFrequency(entry) {
  if(entry.frequencyComplete===true)return String(entry.frequencyObserved);
  return Number.isInteger(entry.frequencyObserved)&&entry.frequencyObserved>0?"≥"+entry.frequencyObserved+" (partial)":"Unknown";
}
function buildSkillRow(entry) {
  const row=document.createElement("tr"), name=document.createElement("th");name.scope="row";name.textContent=entry.name;
  const classification=document.createElement("td");classification.textContent=({HARD:"Hard",SOFT:"Soft",UNCLASSIFIED:"Unclassified"})[entry.classification]||"Unclassified";
  const frequency=document.createElement("td");frequency.textContent=skillFrequency(entry);
  const assessment=document.createElement("td");assessment.textContent=skillAssessmentText(entry.v2??entry.assessment,entry.kind);
  const edit=document.createElement("td"),button=skillButton("Edit",()=>openSkillEditor(entry.skillId));button.setAttribute("aria-label","Edit "+entry.name);edit.append(button);
  row.append(name,classification,frequency,assessment,edit);entry.editButton=button;entry.row=row;entry.assessmentCell=assessment;entry.classificationCell=classification;
  return entry;
}
async function skillsRead(action, args={}, scope=skillsScope) {
  const owner=feedbackOwner, epoch=sessionEpoch;
  skillsReadsBusy++; renderSkillsBusy();
  try {
    const query=new URLSearchParams({view:"skills",profile:scope,action,...args});
    const response=await readFetch("/vacancies?"+query,{cache:"no-store"});
    if(!response.ok)throw Error(response.status===403?"Skills access is unavailable for this account or profile.":"Skills could not be loaded. Retry this read; retained requests are unchanged.");
    return await response.json();
  } finally {
    if(owner===feedbackOwner&&epoch===sessionEpoch){skillsReadsBusy=Math.max(0,skillsReadsBusy-1);renderSkillsBusy();}
  }
}
function skillAssessmentText(payload, kind) {
  if(!payload)return "Not assessed";
  if(!Object.hasOwn(payload,"level")&&Object.hasOwn(payload,"classification"))return "Classification changed: "+(payload.classification||"Automatic");
  if(payload.scale==="v2.0") {
    if(kind==="LANGUAGE")return payload.fact===null?"Not assessed":"CEFR: "+payload.fact;
    if(kind==="CERTIFICATION")return payload.fact?.held===true?"Held"+(payload.fact.expiry?" until "+payload.fact.expiry:""):payload.fact?.held===false?"Not held":"Not assessed";
    if(kind==="EDUCATION")return payload.fact?[payload.fact.type,payload.fact.level,payload.fact.field].filter(Boolean).join(" · "):"Not assessed";
    return payload.level===null?"Not assessed":payload.level+" — "+scoreLevels[payload.level][0];
  }
  if(kind==="LANGUAGE")return payload.languageLevel?"CEFR: "+payload.languageLevel:"Language level not assessed";
  if(["EDUCATION","CERTIFICATION"].includes(kind))return payload.qualificationConfirmed===null||payload.qualificationConfirmed===undefined?"Qualification not assessed":payload.qualificationConfirmed?"Qualification confirmed":"Qualification not held";
  if(payload.scale==="THEORY_PRACTICE_V1")return payload.score===null?"Not assessed":`${payload.score} — ${["No knowledge","Theory only","Practical experience","Theory and practical experience"][payload.score]} (original theory/practice scale)`;
  return payload.level&&payload.level!=="NOT_ASSESSED"?"Legacy proficiency — "+(skillLevelLabels[payload.level]||payload.level):"Not assessed";
}
// Assessment export deliberately excludes live vacancy frequency: it has no snapshot revision.
const skillsExportColumns = ["Skill / Task", "Kind", "Classification", "Confirmed level", "Confirmed fact", "Confirmation status", "Legacy value"];
function skillExportCells(item) {
  if (!skillUuid(item.skillId) || typeof item.name !== "string" || !item.name ||
      !["TECHNOLOGY","COMPETENCY","LANGUAGE","CERTIFICATION","EDUCATION"].includes(item.kind)) {
    throw Error("Inventory contains an unsupported assessment row. Nothing was exported.");
  }
  const value = item.v2;
  if (value && (value.scale !== "v2.0" || !(value.level === null || Number.isInteger(value.level) && value.level >= 0 && value.level <= 4))) {
    throw Error("Inventory contains an unsupported assessment scale. Nothing was exported.");
  }
  const specialist = ["LANGUAGE","CERTIFICATION","EDUCATION"].includes(item.kind);
  return [item.name, item.kind, ({HARD:"Hard",SOFT:"Soft",UNCLASSIFIED:"Unclassified"})[item.classification] || "Unclassified",
    value && specialist && value.fact!=null ? "Not applicable — see confirmed fact" :
      value && !specialist && value.level !== null ? `${value.level} — ${scoreLevels[value.level][0]}` : "Not assessed",
    value && specialist ? skillAssessmentText(value,item.kind) : "",
    value ? "Confirmed v2 assessment" : "No v2 assessment confirmed",
    item.assessment ? skillAssessmentText(item.assessment,item.kind) + " · " + skillEvidenceText(item.assessment) : "No legacy assessment"];
}
function skillExportSafe(value) {
  const text = String(value).replace(/\u0000/g, "");
  // Excel can interpret HTML cells as formulas too; protect both representations.
  return /^[\s\u200b-\u200f\ufeff]*[=+@-]/u.test(text) || /^[\t\r\n]/.test(text) ? "'" + text : text;
}
function skillExportDocuments(rows) {
  const cells = [skillsExportColumns, ...rows.map(skillExportCells)].map(row => row.map(skillExportSafe));
  const escape = value => value.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;");
  const tsv = cells.map(row => row.map(cell => /[\t\r\n"]/.test(cell) ? '"' + cell.replace(/"/g,'""') + '"' : cell).join("\t")).join("\r\n") + "\r\n";
  const html = '<!doctype html><html><body><p>Skills assessments. Vacancy frequency is not included.</p><table><thead><tr>' +
    cells[0].map(cell=>"<th>"+escape(cell)+"</th>").join("") + "</tr></thead><tbody>" +
    cells.slice(1).map(row=>"<tr>"+row.map(cell=>"<td>"+escape(cell)+"</td>").join("")+"</tr>").join("") + "</tbody></table></body></html>";
  if (new TextEncoder().encode(tsv + html).length > 8 * 1024 * 1024) throw Error("Assessment export exceeds the 8 MiB local safety limit. Nothing was exported.");
  return {tsv,html};
}
function skillExportRevision(page) {
  if (!skillUuid(page.inventoryRevision) || !skillUuid(page.v2Revision) ||
      typeof page.dictionaryVersion !== "string" || !page.dictionaryVersion || typeof page.v2Active !== "boolean") {
    throw Error("Inventory revision evidence is unavailable. Nothing was exported; reload and retry.");
  }
  return skillCanonical([page.inventoryRevision,page.v2Revision,page.dictionaryVersion,page.v2Active]);
}
async function copySkillsAssessments() {
  if (skillsExportBusy || skillsWriteBusy) return;
  clearSkillExport();
  const generation=skillsExportGeneration, owner=feedbackOwner, epoch=sessionEpoch, scope=skillsScope;
  const current=()=>skillsActive(owner,epoch) && generation===skillsExportGeneration && scope===skillsScope;
  if (!current()) return;
  skillsExportBusy=true; renderSkillsBusy();
  const state=document.querySelector("#skills-export-state");
  state.textContent="Reading all Skills assessments… Vacancy frequency is not included.";
  try {
    const rows=[], ids=new Set(); let offset=0, revision=null;
    for (let pages=0; ; pages++) {
      if (pages >= 51 || offset > 1000) throw Error("The inventory exceeds the API's supported pagination range. No partial export was created; a backend continuation contract is required.");
      const page=await skillsRead("inventory",{offset:String(offset),limit:"20"},scope);
      if (!current()) return;
      if (page.scope!==scope || page.action!=="inventory" || page.offset!==offset || !Array.isArray(page.items) || page.items.length>20) throw Error("Inventory pagination response is inconsistent. Nothing was exported.");
      const nextRevision=skillExportRevision(page);
      if (revision!==null && revision!==nextRevision) throw Error("Assessments changed during export. Nothing was exported; retry to read one revision.");
      revision=nextRevision;
      for (const item of page.items) {
        skillExportCells(item);
        if (ids.has(item.skillId)) throw Error("Inventory pagination repeated a skill. Nothing was exported.");
        ids.add(item.skillId);rows.push(item);
      }
      if (page.nextOffset===null) break;
      if (!Number.isInteger(page.nextOffset) || !page.items.length || page.nextOffset!==offset+page.items.length) throw Error("Inventory pagination did not advance consistently. Nothing was exported.");
      offset=page.nextOffset;
    }
    // Fence terminal-page races, including an empty inventory and a single-page export.
    const check=await skillsRead("inventory",{offset:"0",limit:"1"},scope);
    if (!current()) return;
    if (skillExportRevision(check)!==revision || check.scope!==scope || check.action!=="inventory" || check.offset!==0 || !Array.isArray(check.items) ||
        check.items.length!==(rows.length?1:0) || check.items[0]?.skillId!==rows[0]?.skillId) {
      throw Error("Assessments changed before export completed. Nothing was exported; retry.");
    }
    const {tsv,html}=skillExportDocuments(rows);
    skillsExportUrl=URL.createObjectURL(new Blob([tsv],{type:"text/tab-separated-values;charset=utf-8"}));
    const download=document.querySelector("#skills-export-download");
    download.href=skillsExportUrl;download.download="skills-assessments.tsv";download.hidden=false;
    let copied=false;
    try {
      if (typeof ClipboardItem!=="undefined" && typeof navigator!=="undefined" && navigator.clipboard?.write) {
        await navigator.clipboard.write([new ClipboardItem({"text/html":new Blob([html],{type:"text/html"}),"text/plain":new Blob([tsv],{type:"text/plain"})})]);
        copied=true;
      }
    } catch { /* A complete download remains available when clipboard access is denied. */ }
    if (current()) state.textContent=`${copied?"Copied":"Prepared"} all ${rows.length} Skills assessment rows. Vacancy frequency is not included. ` +
      (copied?"HTML table and TSV copied; TSV download is also available.":"Clipboard was unavailable; download the complete TSV instead.");
  } catch(error) {
    if (current()) {clearSkillExport();state.textContent=error.message;}
  } finally {
    if (current()) {skillsExportBusy=false;renderSkillsBusy();}
  }
}
document.querySelector("#skills-copy").addEventListener("click",copySkillsAssessments);

function skillEvidenceText(payload) {
  if(payload.scale==="v2.0")return payload.source==="migration_confirmed"?"Confirmed in migration":"Owner assessment";
  return [payload.years!==null&&payload.years!==undefined?`Years: ${payload.years}`:"",payload.version?`Exact version: ${payload.version}`:"",payload.evidence||"No owner note."].filter(Boolean).join(" · ");
}
function skillHistoryDate(value) {
  const date=new Date(value);return Number.isNaN(date.getTime())?"Date unavailable":date.toLocaleString("en-GB",{timeZone:"UTC"})+" UTC";
}
let openedLinkedSkill=null, linkedZeroDraft=null;
async function loadSkills() {
  const owner=feedbackOwner, epoch=sessionEpoch, generation=++skillsListGeneration;
  if(!owner||selectedView()!=="skills")return;
  document.querySelector("#skills-scope").value=skillsScope;document.querySelector("#skills-mode").value=skillsMode;
  document.querySelector("#skills-results").replaceChildren();skillsState.textContent="Loading skills…";renderSkillPending();
  document.querySelector("#skills-previous").hidden=true;document.querySelector("#skills-next").hidden=true;
  try {
    const data=await skillsRead(skillsMode,{offset:skillsOffset});
    if(generation!==skillsListGeneration||!skillsActive(owner,epoch))return;
    const matching=document.querySelector("#skills-matching-controls");
    matching.replaceChildren();
    if(data.v2Revision&&!data.v2Active) {
      matching.append(paragraph("Review previous assessments in the table. You can enable new skill matching before every skill is assessed."),
        skillButton("Enable new skill matching",async()=>{
          try {
            const current=await skillsRead("inventory",{offset:0,limit:1},"ALL");
            if(!skillsActive(owner,epoch))return;
            if(current.v2Active)return loadSkills();
            const sealed=sealSkillRequest(owner,{action:"skills_v2_activate",requestId:crypto.randomUUID(),profile:"ALL",
              expectedRevision:current.v2Revision,payload:{confirm:true}});
            await sendSkillRequest(sealed);
          } catch(error) {skillsState.textContent=error.message;}
        }));
    }
    if(data.v2Active){
      const details=document.createElement("details"),summary=document.createElement("summary"),list=document.createElement("div");
      summary.textContent="What to assess";let pageOffset=0;
      const more=skillButton("Show skills to assess",async()=>{
        more.disabled=true;
        try {
          const page=await skillsRead("priorities",{offset:pageOffset});
          if(!skillsActive(owner,epoch)||generation!==skillsListGeneration)return;
          if(!page.items.length)list.append(paragraph("No priorities can be established from current retained requirements."));
          for(const row of page.items)list.append(skillButton(row.name+" · Required in "+row.requiredCount+" · Preferred in "+row.preferredCount,
            ()=>openSkillEditor(row.skillId)));
          pageOffset=page.nextOffset;more.hidden=pageOffset==null;more.textContent="More";
        }catch(error){list.append(paragraph(error.message));}finally{more.disabled=false;}
      });details.append(summary,paragraph("Priorities use retained requirements from actionable observations. Their scores may still be pending."),list,more);matching.append(details);
    }
    const container=document.querySelector("#skills-results");
    const table=document.createElement("table");table.className="skills-table";
    const caption=document.createElement("caption");caption.textContent="Skills and tasks — alphabetical order";
    const head=document.createElement("thead"), header=document.createElement("tr");
    for(const label of ["Skill / Task","H/S","Frequency","My assessment","Edit"]) {const th=document.createElement("th");th.scope="col";th.textContent=label;header.append(th);}
    head.append(header);skillBody=document.createElement("tbody");table.append(caption,head,skillBody);container.append(table);
    skillEntries=data.items.map(buildSkillRow);renderSkillRows();renderSkillPending();
    skillsNext=data.nextOffset;document.querySelector("#skills-previous").hidden=!skillsPrevious.length;document.querySelector("#skills-next").hidden=skillsNext===null;
    skillsState.textContent=data.items.length? (skillsMode==="demand"?`${data.sample} distinct Interested vacancies; ${data.withEvidence} have processed evidence envelopes. Evidence may still be partial.`:`${data.sample??"Unknown"} distinct Interested vacancies. Assessment values are shared across your profiles.`)
      :skillsMode==="demand"?"No repeated requirement demand in this Interested sample. Open Inventory to assess canonical skills.":"No inventory skills are available.";
    const linked=new URLSearchParams(location.search).get("assess");
    if(linked&&skillUuid(linked)&&openedLinkedSkill!==linked){
      const linkedVacancy=new URLSearchParams(location.search).get("skillVacancy");
      const linkedSource=new URLSearchParams(location.search).get("skillSource");
      const linkedRevision=new URLSearchParams(location.search).get("skillContext");
      if(linkedVacancy&&linkedSource&&linkedRevision) {
        const card=await skillsRead("card",{vacancyId:linkedVacancy,sourceId:linkedSource},skillsScope);
        if(card.sourceRevision!==linkedRevision)throw Error("The vacancy context changed. Reopen its current comparison.");
      }
      openedLinkedSkill=linked;linkedZeroDraft=new URLSearchParams(location.search).get("draft")==="zero"?linked:null;await openSkillEditor(linked,skillsScope);}
  } catch(error) {if(generation===skillsListGeneration&&skillsActive(owner,epoch))skillsState.textContent=error.message;}
}
async function openSkillEditor(skillId, scope=skillsScope) {
  const owner=feedbackOwner,epoch=sessionEpoch,generation=++skillsEditorGeneration;
  try {
    const data=await skillsRead("assessment",{skillId},scope);
    if(generation!==skillsEditorGeneration||!skillsActive(owner,epoch))return;
    if(data.skill.skillId!==skillId)throw Error("The requested assessment could not be verified.");
    if(!skillEntries.some(e=>e.skillId===skillId)) {
      skillsMode="inventory";skillsScope=scope;skillsOffset=Math.floor((data.position||0)/20)*20;
      document.querySelector("#skills-mode").value=skillsMode;document.querySelector("#skills-scope").value=scope;
      skillsEditor.hidden=true;await loadSkills();
      if(generation!==skillsEditorGeneration||!skillsActive(owner,epoch))return;
    }
    if(!skillEntries.some(e=>e.skillId===skillId))throw Error("This skill is outside the returned inventory page. Reload Skills and retry.");
    skillEditorSkill=skillId;skillEditorSaved=false;skillsEditor.hidden=false;
    skillEditorRow=document.createElement("tr");skillEditorRow.className="skill-editor-row";
    const cell=document.createElement("td");cell.colSpan=5;cell.append(skillsEditor);skillEditorRow.append(cell);
    renderSkillRows();renderSkillEditor(data,scope,{owner,epoch,generation});
  } catch(error) {if(generation===skillsEditorGeneration&&skillsActive(owner,epoch))skillsState.textContent=error.message;}
}
function renderSkillEditor(data, scope, fence) {
  skillsEditor.replaceChildren();const heading=document.createElement("h2");heading.id="skills-editor-heading";heading.textContent=data.skill.name;skillsEditor.append(heading);heading.tabIndex=-1;heading.focus?.();
  const pending=readSkillPending(fence.owner), kind=data.skill.kind, prior=data.previousAssessments;
  const status=document.createElement("p");status.setAttribute("role","status");
  const fields=document.createElement("fieldset"),legend=document.createElement("legend");legend.textContent="Owner assessment";fields.append(legend);
  const ownPending=pending?.skillId===data.skill.skillId;
  const value=ownPending?pending.payload:data.v2;
  const old=data.assessment;
  const legacySuggestion=!value&&(!old?.scale||old.scale==="PROFICIENCY_V1")?
    ({NONE:[0],BASIC:[1,2],GOOD:[2,3],EXCELLENT:[3,4]})[old?.level]:null;
  if(old)fields.append(paragraph("Previous assessment: "+skillAssessmentText(old,kind)));
  if(legacySuggestion)fields.append(paragraph("Suggested from "+old.level+": "+legacySuggestion.join(" or ")+". Choose a level and save to confirm."));
  const score=skillSelect([["","Not assessed"],...scoreLevels.map(([label],i)=>[String(i),i+" — "+label])],
    value?.scale==="v2.0"&&value.level!=null?String(value.level):"");
  if(!pending&&!value&&linkedZeroDraft===data.skill.skillId){score.value="0";linkedZeroDraft=null;status.textContent="Confirm zero with Save, or Cancel."; }
  const classification=skillSelect([["AUTO","Automatic"],["HARD","Hard"],["SOFT","Soft"],["UNCLASSIFIED","Unclassified"]],data.classification||value?.classification||"AUTO");
  fields.append(skillLabel("H/S classification",classification));
  const language=skillSelect([["","Not assessed"],...["none","A1","A2","B1","B2","C1","C2","native"].map(k=>[k,k])],value?.fact??"");
  const held=skillSelect([["","Not assessed"],["yes","Held"],["no","Not held"]],value?.fact?.held===true?"yes":value?.fact?.held===false?"no":"");
  const expiry=skillInput("date",value?.fact?.expiry);
  const eduType=skillSelect([["","Not assessed"],["ACADEMIC","Academic"],["VOCATIONAL","Vocational"],["OTHER","Other"]],value?.fact?.type??"");
  const academic=skillSelect([["","Unspecified"],...["BACHELOR","MASTER","DOCTORATE"].map(k=>[k,k])],value?.fact?.level??"");
  const subject=skillInput("text",value?.fact?.field);subject.maxLength=160;
  if(["TECHNOLOGY","COMPETENCY"].includes(kind)){
    fields.append(skillLabel("My assessment",score));
    const guide=document.createElement("details"), summary=document.createElement("summary");summary.textContent="Level definitions";guide.append(summary);
    scoreLevels.forEach(([label,definition],i)=>guide.append(paragraph(i+" — "+label+". "+definition)));fields.append(guide);
  }
  if(kind==="LANGUAGE")fields.append(skillLabel("Language level",language));
  if(kind==="CERTIFICATION")fields.append(skillLabel("Certificate",held),skillLabel("Expiry (optional)",expiry));
  if(kind==="EDUCATION")fields.append(skillLabel("Education type",eduType),skillLabel("Academic level",academic),skillLabel("Field of study",subject));
  function fact() {
    if(kind==="LANGUAGE")return language.value||null;
    if(kind==="CERTIFICATION"&&(held.value||expiry.value))return {held:held.value?held.value==="yes":null,expiry:expiry.value||null};
    if(kind==="EDUCATION"&&eduType.value)return {type:eduType.value,level:eduType.value==="ACADEMIC"?academic.value||null:null,field:subject.value.trim()||null};
    return null;
  }
  const originalAssessment=skillCanonical({level:score.value,fact:fact()});
  const originalClassification=classification.value;
  skillsEditor.append(fields);
  const lineage=document.createElement("div");skillsEditor.append(lineage);
  const confirm=skillInput("checkbox");confirm.checked=false;
  const confirmation=skillLabel("I reviewed all prior assessments and explicitly confirm this target assessment; split siblings are unchanged.",confirm);confirmation.className="remap-confirm";
  let morePrior=data.nextOffset, loadingPrior=false;
  function renderPrior() {
    lineage.replaceChildren();
    if(data.remapFrom.length) {
      lineage.append(paragraph("Explicit dictionary remap: old assessments remain in history. Resolve conflicting levels yourself; no level is transferred automatically."));
      for(const old of prior) {
        const block=document.createElement("div");block.append(paragraph(`${old.name}: ${skillAssessmentText(old.assessment,kind)}`),paragraph(skillEvidenceText(old.assessment)));
        const ids=document.createElement("details"),label=document.createElement("summary");label.textContent="Original lineage identity";ids.append(label,paragraph(old.skillId));block.append(ids);lineage.append(block);
      }
      if(morePrior!==null)lineage.append(skillButton("Load more prior assessments",async()=>{
        if(loadingPrior)return;loadingPrior=true;
        try {
          const page=await skillsRead("assessment",{skillId:data.skill.skillId,offset:morePrior},scope);
          if(fence.generation!==skillsEditorGeneration||!skillsActive(fence.owner,fence.epoch))return;
          if(page.inventoryRevision!==(data.writeRevision||data.inventoryRevision)||page.dictionaryVersion!==data.dictionaryVersion)throw Error("Inventory changed while reading lineage. Reopen this assessment.");
          prior.push(...page.previousAssessments);morePrior=page.nextOffset;renderPrior();
        } catch(error) {status.textContent=error.message;}
        finally {loadingPrior=false;}
      }));
      lineage.append(confirmation);
    }
  }
  renderPrior();skillsEditor.append(status);
  const save=skillButton("Save",async()=>{
    try {
      if(fence.generation!==skillsEditorGeneration||!skillsActive(fence.owner,fence.epoch))throw Error("Session or editor changed; read the current assessment.");
      const retained=readSkillPending(fence.owner);
      if(retained) {
        if(retained.skillId===data.skill.skillId)return sendSkillRequest(retained);
        throw Error("Another skill has an unconfirmed save. Review that row before preparing a new save.");
      }
      if(morePrior!==null||data.remapFrom.length&&!confirm.checked)throw Error("Read all prior assessments and explicitly confirm the remap first.");
      const level=["TECHNOLOGY","COMPETENCY"].includes(kind)&&score.value!==""?Number(score.value):null;
      const request={action:"skills_v2_assess",requestId:crypto.randomUUID(),profile:scope,expectedRevision:data.v2Revision,skillId:data.skill.skillId,
        payload:{scale:"v2.0",level,classification:classification.value==="AUTO"?null:classification.value,fact:fact(),
          source:legacySuggestion?.includes(level)?"migration_confirmed":"self",from:[...data.remapFrom].sort(),dictionaryVersion:data.dictionaryVersion}};
      if(classification.value!==originalClassification&&skillCanonical({level:score.value,fact:fact()})===originalAssessment) {
        request.action="skills_v2_classify";
        request.payload={classification:classification.value==="AUTO"?null:classification.value,dictionaryVersion:data.dictionaryVersion};
      }
      const sealed=sealSkillRequest(fence.owner,request);fields.disabled=true;save.disabled=true;confirm.disabled=true;
      renderSkillPending();await sendSkillRequest(sealed);
    } catch(error) {status.textContent=error.message;}
  });
  save.disabled=!config?.feedbackEnabled||!data.skill.active;fields.disabled=ownPending||save.disabled;
  save.setAttribute("data-inactive",String(!data.skill.active));skillEditorSave=save;skillEditorStatus=status;status.setAttribute("aria-live","polite");
  if(ownPending) {
    status.textContent="Save unconfirmed. Save retries the unchanged request; Cancel closes without discarding it.";
    skillsEditor.append(skillButton("Read current assessment",async()=>{
      try {const current=await skillsRead("assessment",{skillId:data.skill.skillId},scope);
        if(fence.generation===skillsEditorGeneration&&skillsActive(fence.owner,fence.epoch))status.textContent="Current server assessment: "+skillAssessmentText(current.v2??current.assessment,kind)+". This does not confirm the retained request; use Save for exact retry.";
      } catch(error) {if(fence.generation===skillsEditorGeneration)status.textContent=error.message;}
    }),skillButton("Discard local request",()=>{
      if(skillsWriteBusy)return;
      const current=readSkillPending(fence.owner);
      if(current?.requestId!==pending.requestId)return;
      sessionStorage.removeItem(skillsPendingPrefix+encodeURIComponent(fence.owner));
      status.textContent="Local request discarded; server history is unchanged. Read current assessment before a new save.";
      return openSkillEditor(data.skill.skillId,scope);
    }));
  }
  else if(!data.skill.active)status.textContent="This retired identity is retained for history. Assess an active target through its explicit remap flow.";
  else if(!config?.feedbackEnabled)status.textContent="Assessment writes are disabled.";
  const cancel=skillButton("Cancel",()=>{closeSkillEditor({generation:fence.generation});renderSkillPending();});
  skillsEditor.append(save,cancel);
  const historySection=document.createElement("details"), summary=document.createElement("summary");summary.textContent="History";
  const history=document.createElement("div");historySection.append(summary,history);skillsEditor.append(historySection);let historyOffset=0;
  const historyButton=skillButton("Load assessment history",async()=>{
    if(historyButton.disabled)return;historyButton.disabled=true;
    try {
      const page=await skillsRead("history",{skillId:data.skill.skillId,offset:historyOffset},scope);
      if(fence.generation!==skillsEditorGeneration||!skillsActive(fence.owner,fence.epoch))return;
      if(!page.items.length)history.append(paragraph("No saved assessments for this identity."));
      for(const old of page.items) {
        history.append(paragraph(`${skillHistoryDate(old.createdAt)} · ${skillAssessmentText(old.payload,kind)}`),paragraph(skillEvidenceText(old.payload)));
        if(old.remapFrom.length) {const detail=document.createElement("details"),label=document.createElement("summary");label.textContent="Saved remap lineage";detail.append(label,...old.remapFrom.map(id=>paragraph(id)));history.append(detail);}
      }
      historyOffset=page.nextOffset;historyButton.hidden=historyOffset===null||historyOffset>1000;historyButton.textContent="More assessment history";
      if(historyOffset>1000)history.append(paragraph("Earlier history remains stored; this view reached the existing supported pagination range."));
    } catch(error) {status.textContent=error.message;}
    finally {historyButton.disabled=false;}
  });historySection.append(historyButton);
}
function retainedFromCard(request) {return request.action==="skills_v2_override"||selectedView()!=="skills";}
async function sendSkillRequest(request) {
  if(skillsWriteBusy)throw Error("An assessment save is in progress.");
  const owner=feedbackOwner,epoch=sessionEpoch,editorGeneration=skillsEditorGeneration,exportGeneration=skillsExportGeneration;
  const currentEditor=()=>editorGeneration===skillsEditorGeneration&&skillEditorSkill===request.skillId;
  try {
    const retained=readSkillPending(owner);
    if(!retained||skillCanonical(retained)!==skillCanonical(request))throw Error("The exact assessment request is not retained; no write was attempted.");
    skillsWriteBusy=true;if(currentEditor()&&skillEditorStatus)skillEditorStatus.textContent="Saving…";renderSkillPending();
    invalidateDisplayedComparisons(retained);
    const response=await browserSession.write("/feedback",skillCanonical(retained));
    const saved=await response.json();
    if(owner!==feedbackOwner||epoch!==sessionEpoch)return;
    const rejected={
      400:"Assessment request was rejected as invalid for this skill. It remains retained; read current inventory, then explicitly discard it before preparing a corrected request.",
      403:"Save is not authorized for this account/profile. The request remains retained.",
      409:"Inventory changed or the request conflicts. Keep this request, read current inventory, then explicitly discard it before a new assessment."
    };
    if(!response.ok)throw Error(saved.code==="SKILLS_REQUIRED_EVIDENCE"?saved.error:rejected[response.status]||"Save is unconfirmed. Retry only the exact retained request.");
    const exact=retained.action==="skills_inventory"
      ? saved.requestId===retained.requestId&&saved.skillId===retained.skillId&&skillCanonical(saved.payload)===skillCanonical(retained.payload)
      : skillCanonical(saved.request)===skillCanonical(retained);
    if(saved.saved!==true||!skillUuid(saved.revision)||!exact)throw Error("Save response did not confirm the complete request. Exact retry remains available.");
    if(skillCanonical(readSkillPending(owner))!==skillCanonical(retained))throw Error("The retained request changed during confirmation. Reopen Skills to inspect it.");
    if(exportGeneration===skillsExportGeneration)clearSkillExport();
    sessionStorage.removeItem(skillsPendingPrefix+encodeURIComponent(owner));
    if(retained.action==="skills_v2_override"){skillsState.textContent="Requirement correction saved. Comparison pending.";return true;}
    if(retained.action==="skills_v2_activate"){await loadSkills();return;}
    if(selectedView()!=="skills")return true;
    const row=skillEntries.find(item=>item.skillId===retained.skillId);
    if(row) {
      if(retained.action==="skills_inventory")row.assessment=retained.payload;
      if(retained.action==="skills_v2_assess")row.v2=retained.payload;
      if(retained.action!=="skills_inventory") {
        row.classification=retained.payload.classification;
        row.classificationCell.textContent=({HARD:"Hard",SOFT:"Soft",UNCLASSIFIED:"Unclassified"})[row.classification]||"Automatic — reload pending";
      }
      row.assessmentCell.textContent=skillAssessmentText(row.v2??row.assessment,row.kind);
    }
    const confirmation=document.querySelector("#skills-confirmation");
    confirmation.textContent=(saved.replayed?"Already saved: ":"Saved: ")+(row?.name||"assessment")+".";
    confirmation.dataset.requestId=retained.requestId;
    if(currentEditor())closeSkillEditor({generation:editorGeneration});
    document.querySelector("#skills-freshness").textContent=saved.replayed?"This request was already saved. Reloaded inventory shows the current assessment; no extra history row was created.":"Assessment saved. Comparisons are pending/stale until the next successful evening batch; no acquisition or refresh was triggered by this edit.";
    try {
      const current=await skillsRead("assessment",{skillId:retained.skillId},retained.profile);
      if(!skillsActive(owner,epoch))return;
      const row=skillEntries.find(item=>item.skillId===retained.skillId);
      if(row) {row.assessment=current.assessment;row.v2=current.v2;row.assessmentCell.textContent=skillAssessmentText(current.v2??current.assessment,row.kind);row.classification=(current.v2?.classification||current.skill.classification||row.classification);row.classificationCell.textContent=({HARD:"Hard",SOFT:"Soft",UNCLASSIFIED:"Unclassified"})[(current.v2?.classification||current.skill.classification||row.classification)]||"Unclassified";}
    } catch {if(skillsActive(owner,epoch)&&confirmation.dataset.requestId===retained.requestId)confirmation.textContent+=" Row details could not be refreshed; reload when available.";}
  } catch(error) {if(retainedFromCard(request))throw error; if(skillsActive(owner,epoch)) {if(currentEditor()&&skillEditorStatus)skillEditorStatus.textContent=error.message;else skillsState.textContent=error.message;}}
  finally {if(owner===feedbackOwner&&epoch===sessionEpoch){skillsWriteBusy=false;renderSkillPending();}}
}
for(const id of ["skills-scope","skills-mode"])document.querySelector("#"+id).addEventListener("change",()=>{
  if(!skillsEditor.hidden&&!readSkillPending()) {document.querySelector("#skills-scope").value=skillsScope;document.querySelector("#skills-mode").value=skillsMode;skillsState.textContent="Save or Cancel the open draft before changing the skills sample.";return;}
  closeSkillEditor({focus:false});clearSkillExport();
  skillsScope=document.querySelector("#skills-scope").value;skillsMode=document.querySelector("#skills-mode").value;skillsOffset=0;skillsPrevious=[];return loadSkills();
});
document.querySelector("#skills-reload").addEventListener("click",loadSkills);
document.querySelector("#skills-next").addEventListener("click",()=>{if(skillsNext===null)return;skillsPrevious.push(skillsOffset);skillsOffset=skillsNext;return loadSkills();});
document.querySelector("#skills-previous").addEventListener("click",()=>{if(!skillsPrevious.length)return;skillsOffset=skillsPrevious.pop();return loadSkills();});

const pageViews = ["vacancies", "source-report", "market-analysis", "skills"];
const marketState = document.querySelector("#market-analysis-state");
const marketRetry = document.querySelector("#market-analysis-retry");
let marketRequest = 0;

function selectedView() {
  const view = location.hash.slice(1);
  return pageViews.includes(view) ? view : "vacancies";
}

function selectView() {
  readRecovery.cancel();
  const view = selectedView();
  document.querySelector("#vacancy-view").hidden = view !== "vacancies";
  document.querySelector("#source-report-view").hidden = view !== "source-report";
  document.querySelector("#market-analysis-view").hidden = view !== "market-analysis";
  document.querySelector("#skills-view").hidden = view !== "skills" || !sessionEpoch;
  document.querySelector("#profiles").hidden = view === "skills" || !sessionEpoch;
  if (view !== "skills") { skillsListGeneration++; closeSkillEditor({focus:false}); clearSkillExport(); }
  for (const entry of pageViews) {
    document.querySelector("#show-" + entry).setAttribute("aria-current", view === entry ? "page" : "false");
  }
  const title = {"vacancies": "vacancies", "source-report": "Source Report", "market-analysis": "Market Analysis", "skills": "Skills"};
  document.title = "Job Agent " + title[view];
  if (!sessionEpoch) {document.querySelector("#vacancy-view").hidden=true;return;}
  if (view === "source-report") return Promise.all([loadSourceReport(),loadQuality(),loadYield()]);
  if (view === "market-analysis") return loadMarketAnalysis();
  if (view === "skills") return loadSkills();
  {
    load();
  }
}

function reportRow(entry, label) {
  const row = document.createElement("tr");
  const heading = document.createElement("th");
  heading.scope = "row";
  heading.append(label);
  row.append(heading);
  for (const key of ["vacancies", "candidates", "shortlistDe", "shortlistAt", "channelOnly"]) {
    const cell = document.createElement("td");
    cell.textContent = entry[key] ?? 0;
    if (key === "candidates") {
      const evidence=document.createElement("details"), label=document.createElement("summary");label.textContent="Evidence";evidence.append(label);
      evidence.append(paragraph(`Current-policy evidence: ${entry.candidateV3 ?? 0}; historical compatible v2 evidence: ${entry.candidateLegacyV2 ?? 0}.`));
      evidence.append(paragraph(`Review: ${entry.candidateReview ?? 0}; explicit current-policy non-candidates: ${entry.notCandidate ?? 0}; unknown or incompatible evidence: ${entry.candidateUnknown ?? 0}.`));cell.append(evidence);
    }
    row.append(cell);
  }
  return row;
}

function renderSourceReport(data) {
  const rows = document.querySelector("#source-report-rows");
  const boards = document.querySelector("#source-report-boards");
  rows.replaceChildren();
  boards.replaceChildren();
  boards.hidden = true;
  for (const entry of data.channels) {
    let label = entry.label;
    if (entry.channel === "CAREER_BOARDS" && data.employers.length) {
      label = document.createElement("button");
      label.type = "button";
      label.textContent = entry.label;
      label.setAttribute("aria-controls", boards.id);
      label.setAttribute("aria-expanded", "false");
      label.addEventListener("click", () => {
        boards.hidden = !boards.hidden;
        label.setAttribute("aria-expanded", String(!boards.hidden));
      });
    }
    rows.append(reportRow(entry, label));
  }
  for (const employer of data.employers) {
    boards.append(reportRow(employer, employer.label));
  }
}

async function loadSourceReport() {
  if (!sessionEpoch) return;
  const request = ++reportRequest;
  const results = document.querySelector("#source-report-results");
  const notes = document.querySelector("#source-report-notes");
  reportState.textContent = "Loading source report…";
  results.hidden = true;
  notes.hidden = true;
  reportRetry.hidden = true;
  try {
    const query = new URLSearchParams({days: reportDays.value, geography: reportGeography.value});
    const result = await readFetch("/source-report?" + query,
      {cache: "no-store"});
    if (request !== reportRequest || selectedView() !== "source-report") return;
    if (result.status === 401 || result.status === 403) {
      reportState.textContent = "Access expired or denied. Sign in again.";
      return;
    }
    if (result.status === 422) {
      reportState.textContent = "This period exceeds the report capacity." +
        (reportDays.value === "30" ? " Try the 7-day period." : "");
      return;
    }
    if (!result.ok) throw Error();
    const data = await result.json();
    if (request !== reportRequest || selectedView() !== "source-report") return;
    reportState.textContent = data.total ? `${data.total} unique vacancies. Confirmed cross-channel overlap: ${data.overlap}.` :
      "No stored vacancies match this period and advertised geography.";
    reportState.textContent += ` Current shortlist as of ${readableSourceDate(data.asOf)}. ` +
      "Candidate evidence is versioned and may describe historical observations, not today's recommendation. " +
      "Historical v2 non-candidate decisions are unknown under the changed policy until compatible evidence exists.";
    renderSourceReport(data);
    document.querySelector("#enrichment-status").replaceChildren(renderEnrichmentStatus(data.enrichment || {}));
    document.querySelector("#enrichment-status").hidden=false;
    showActionableNotices(data.enrichment || {});
    if (data.employersTruncated) {
      reportState.textContent += " The employer breakdown shows the first 50 employers.";
    }
    notes.hidden = false;
    results.hidden = false;
  } catch (error) {
    if (error.name === "AbortError") return;
    if (request !== reportRequest || selectedView() !== "source-report") return;
    reportState.textContent = "The source report is temporarily unavailable.";
    reportRetry.hidden = false;
  }
}

function monthLabel(month) {
  return new Intl.DateTimeFormat("en", {month: "long", year: "numeric", timeZone: "UTC"})
    .format(new Date(month + "-01T00:00:00Z"));
}

function comparisonRow(label, values) {
  const row = document.createElement("tr");
  const heading = document.createElement("th");
  heading.scope = "row";
  heading.textContent = label;
  row.append(heading);
  for (const value of values) {
    const cell = document.createElement("td");
    cell.textContent = value;
    row.append(cell);
  }
  return row;
}

function renderMarketAnalysis(months) {
  document.querySelector("#market-older").textContent = monthLabel(months[0].month);
  document.querySelector("#market-newer").textContent = monthLabel(months[1].month);
  const rows = document.querySelector("#market-analysis-rows");
  rows.replaceChildren(comparisonRow("Distinct vacancies observed", months.map(month => month.total)),
    comparisonRow("Confirmed cross-channel overlap", months.map(month => month.overlap)));
  for (const [index, source] of months[0].sources.entries()) {
    rows.append(comparisonRow(source.label, months.map(month => {
      const entry = month.sources[index];
      const observed = entry.vacancies === 0 ? "No stored observations" : String(entry.vacancies);
      return observed;
    })));
  }
  for (const [index, geography] of months[0].geographies.entries()) {
    rows.append(comparisonRow("Advertised: " + geography.label,
      months.map(month => month.geographies[index].vacancies)));
  }
  const boards = document.querySelector("#market-analysis-boards");
  boards.replaceChildren();
  for (const month of months) {
    const heading = document.createElement("h2");
    heading.textContent = monthLabel(month.month);
    boards.append(heading);
    if (!month.boards.length) {
      const empty = document.createElement("p");
      empty.textContent = "No stored observations from verified boards. Coverage unknown.";
      boards.append(empty);
      continue;
    }
    const list = document.createElement("ul");
    for (const board of month.boards) {
      const item = document.createElement("li");
      item.textContent = `${board.employer} (${board.board}): ${board.vacancies}`;
      list.append(item);
    }
    boards.append(list);
    if (month.boardsTruncated) {
      const limit = document.createElement("p");
      limit.textContent = "Showing up to 50 boards by observed vacancy count.";
      boards.append(limit);
    }
  }
}

async function loadMarketAnalysis() {
  if (!sessionEpoch) return;
  const request = ++marketRequest;
  const results = document.querySelector("#market-analysis-results");
  results.hidden = true;
  marketRetry.hidden = true;
  marketState.textContent = "Loading market analysis…";
  try {
    const result = await readFetch("/market-analysis", {
      cache: "no-store"
    });
    if (request !== marketRequest || selectedView() !== "market-analysis") return;
    if (result.status === 401 || result.status === 403) {
      marketState.textContent = "Access expired or denied. Sign in again.";
      return;
    }
    if (result.status === 422) {
      marketState.textContent = "The two completed months exceed the analysis capacity.";
      return;
    }
    if (!result.ok) throw Error();
    const data = await result.json();
    if (request !== marketRequest || selectedView() !== "market-analysis") return;
    renderMarketAnalysis(data.months);
    marketState.textContent = data.months.some(month => month.total > 0)
      ? "Stored observations for two completed months." : "There are no stored observations for these months.";
    document.querySelector("#market-analysis-limits").textContent =
      "Coverage is unknown. These counts describe the stored sample. Trend conclusions are withheld because comparable source collection could not be established.";
    results.hidden = false;
  } catch (error) {
    if (error.name === "AbortError") return;
    if (request !== marketRequest || selectedView() !== "market-analysis") return;
    marketState.textContent = "Market analysis is temporarily unavailable.";
    marketRetry.hidden = false;
  }
}

marketRetry.addEventListener("click", loadMarketAnalysis);
window.addEventListener("hashchange", selectView);
reportDays.addEventListener("change", () => { readRecovery.cancel(); loadSourceReport(); });
reportGeography.addEventListener("change", () => { readRecovery.cancel(); loadSourceReport(); });
reportRetry.addEventListener("click", loadSourceReport);
selectView();
document.querySelector("#signin").addEventListener("click", () => signIn().catch(() => authState.textContent = "Sign-in unavailable."));
document.querySelector("#signout").addEventListener("click", async () => {
  clearPrivateViews();
  try {
    await browserSession.logout();
    authState.textContent = "Signed out. Pending decisions are retained for this owner.";
    sessionChannel?.postMessage("ended");
  } catch { authState.textContent = "Sign-out is not confirmed. Retry sign-out before leaving a shared browser.";
    document.querySelector("#signout").hidden = false; }
});
const sessionChannel = typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel("job-agent-session");
sessionChannel?.addEventListener("message", event => { if (event.data === "ended") browserSession.invalidate(); });
window.addEventListener("focus", () => { if (sessionEpoch) return restoreSession({preserveView:true}).catch(() => authState.textContent = "Session temporarily unavailable."); });
document.querySelectorAll("[data-profile]").forEach(button => button.addEventListener("click", () => {
  readRecovery.cancel();
  vacancyContext++;
  profile = button.dataset.profile; offset = 0; visitedOffsets = []; nextOffset = null; yieldOffset = 0;
  selectView();
}));
more.addEventListener("click", () => {
  if (nextOffset===null) return;
  visitedOffsets.push(offset); offset=nextOffset; pageMoveRequested=true; return load();
});
previousButton.addEventListener("click", () => {
  if (!visitedOffsets.length) return;
  offset=visitedOffsets.pop(); pageMoveRequested=true; return load();
});
document.querySelectorAll("[data-cohort]").forEach(button=>button.addEventListener("click",()=>{
  return openCollection(button.dataset.cohort);
}));
retry.addEventListener("click", load);
yieldMore.addEventListener("click", loadYield);
yieldRetry.addEventListener("click", loadYield);
qualityRetry.addEventListener("click", loadQuality);
for (const control of Object.values(vacancyControls)) {
  document.querySelector("#"+control.id).addEventListener("change", () => {
    if(control.id==="vacancy-sort")sessionStorage.setItem("job-agent-vacancy-sort",document.querySelector("#vacancy-sort").value);
    publicationRangeState(); return reloadVacancies();
  });
}
document.querySelector("#reset-vacancy-filters").addEventListener("click", resetVacancyFilters);

const savedSort=sessionStorage.getItem("job-agent-vacancy-sort");
if(["NEWEST","OLDEST","SKILL_MATCH"].includes(savedSort))document.querySelector("#vacancy-sort").value=savedSort;
const filterPanel=document.querySelector("#filter-panel");
const narrowFilters=window.matchMedia?.("(max-width:640px)");
filterPanel.open=!narrowFilters?.matches;
narrowFilters?.addEventListener("change",()=>{filterPanel.open=!narrowFilters.matches;});


restoreSession().catch(error => authState.textContent = error.message);
