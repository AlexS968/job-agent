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
  const hadAuthority=Boolean(sessionEpoch);
  readRecovery.cancel();
  sessionEpoch = undefined; feedbackOwner = undefined;
  vacancyRequest++; reportRequest++; marketRequest++;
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

async function readRecoveryVacancy(owner, selectedProfile, vacancyId, purpose="recovery") {
  const requestToken = sessionEpoch;
  if (!owner || owner!==feedbackOwner || !requestToken) return null;
  const query = new URLSearchParams({profile:selectedProfile,source:"ALL",status:"ALL",vacancyId:String(vacancyId),limit:"1"});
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
  source: {id:"vacancy-source", initial:"ALL"}, status: {id:"vacancy-status", initial:"ALL"},
  publication: {id:"vacancy-publication", initial:"ALL"}, publishedFrom: {id:"vacancy-published-from", initial:""},
  publishedTo: {id:"vacancy-published-to", initial:""}, reviewed: {id:"vacancy-reviewed", initial:"ALL"},
  availability: {id:"vacancy-availability", initial:"ALL"}, geography: {id:"vacancy-geography", initial:"ALL"},
  arrangement: {id:"vacancy-arrangement", initial:"ALL"}, ownerDecision: {id:"vacancy-owner-decision", initial:"ALL"},
  sort: {id:"vacancy-sort", initial:"NEWEST"},
};
let vacancyRequest = 0;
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
  renderFilterChips();
  readRecovery.cancel(); offset = 0; visitedOffsets = []; nextOffset = null; return load();
}
function resetVacancyFilters() {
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
    const enrichment = document.querySelector("#enrichment-status");
    enrichment.replaceChildren(renderEnrichmentStatus(page.enrichment || {}));
    enrichment.hidden = !sessionEpoch;
    items.replaceChildren(...page.items.map(item => renderVacancy(item, selectedProfile)));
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
  for (const control of Object.values(vacancyControls)) document.querySelector("#"+control.id).value=control.initial;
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

function renderVacancy(item, selectedProfile, card = document.createElement("article")) {
  card.replaceChildren(); card.className="vacancy-card";
  const badge=paragraph(savedDecisionText(item,selectedProfile));badge.className="decision-badge";card.append(badge);
  const heading=document.createElement("h3");
  if (item.url) {const link=document.createElement("a");link.href=item.url;link.rel="noopener noreferrer";link.textContent=item.title;heading.append(link);}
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
  function displayDetails(full) {
    content.replaceChildren();
    const e=full.explanation || {};
    for (const text of [e.assessment,e.relevance,e.countryEvidence,...(e.exclusions || []),...(e.questions || []).map(localizeSalaryQuestion),e.nextAction].filter(Boolean)) content.append(paragraph(cleanEvidence(text)));
    content.append(paragraph("Facts are source claims and may be unverified. Advertised location and worldwide remote scope do not establish personal work authorization."));
    if (full.descriptionExcerpt) content.append(paragraph(full.descriptionExcerpt),paragraph(full.descriptionSource==="SUMMARY_FALLBACK" ? "Source summary; full description unavailable." : "Stored excerpt; inspect the original posting for the full text."));
    appendSourceFactDetails(content,full.sourceFacts || {});
    content.append(renderVacancyDates(full.dateFacts || {},full.source));
    appendFeedbackHistory(content,full,selectedProfile);
    if (full.summaryTruncated) content.append(paragraph("Some display text was shortened. The original posting remains the source of the full text."));
  }
  let loaded=!(item.detailsAvailable || (item.sourceFacts?.version && !item.sourceFacts?.detail)), loading=false;
  if (loaded) displayDetails(item);
  details.addEventListener("toggle",async()=>{
    detailsLabel.textContent=details.open ? "Collapse" : "Details";
    if (!details.open || loaded || loading) return;
    loading=true;content.replaceChildren(paragraph("Loading stored details…"));
    try {
      const refreshed=await readRecoveryVacancy(feedbackOwner,selectedProfile,item.vacancyId,"details");
      if (!refreshed) {content.replaceChildren();return;}
      if (refreshed.reviewContext?.hash!==item.reviewContext?.hash) {content.replaceChildren(paragraph("Source context changed. Reload this vacancy before using its details."));return;}
      displayDetails(refreshed);loaded=true;
    } catch (error) {content.replaceChildren(paragraph(error.message));}
    finally {loading=false;}
  });
  card.append(details);
  const editor=document.createElement("details"), label=document.createElement("summary");label.textContent="Decide";editor.append(label,
    feedbackEditor(item,selectedProfile,refreshed=>renderVacancy(refreshed,selectedProfile,card),()=>{badge.textContent=savedDecisionText(item,selectedProfile);}));
  card.append(editor);
  if (typeof item.applicationUrl === "string" && item.applicationUrl.length <= 2048 &&
      !/[\x00-\x1f]/.test(item.applicationUrl)) {
    try {
      const url = new URL(item.applicationUrl);
      if (url.protocol === "https:" && url.hostname && !url.username && !url.password) {
        const apply = document.createElement("a"); apply.href = item.applicationUrl;
        apply.rel = "noopener noreferrer";
        apply.textContent = "Apply on the advertised application site";
        card.append(apply);
      }
    } catch { /* Invalid application links remain absent. */ }
  }
  if (!item.url) card.append(paragraph("Posting link is unavailable in the saved evidence."));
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
        const link = document.createElement("a"); link.href = example.url;
        link.rel = "noopener noreferrer"; link.textContent = example.title;
        item.append(`${readable(example.stage)}: `, link); list.append(item);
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

const pageViews = ["vacancies", "source-report", "market-analysis"];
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
  for (const entry of pageViews) {
    document.querySelector("#show-" + entry).setAttribute("aria-current", view === entry ? "page" : "false");
  }
  const title = {"vacancies": "vacancies", "source-report": "Source Report", "market-analysis": "Market Analysis"};
  document.title = "Job Agent " + title[view];
  if (!sessionEpoch) {document.querySelector("#vacancy-view").hidden=true;return;}
  if (view === "source-report") return Promise.all([loadSourceReport(),loadQuality(),loadYield()]);
  if (view === "market-analysis") return loadMarketAnalysis();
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
    publicationRangeState(); return reloadVacancies();
  });
}
document.querySelector("#reset-vacancy-filters").addEventListener("click", resetVacancyFilters);

const filterPanel=document.querySelector("#filter-panel");
const narrowFilters=window.matchMedia?.("(max-width:640px)");
filterPanel.open=!narrowFilters?.matches;
narrowFilters?.addEventListener("change",()=>{filterPanel.open=!narrowFilters.matches;});

restoreSession().catch(error => authState.textContent = error.message);
