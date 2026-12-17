'use strict';

const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const path = require('node:path');
const {setTimeout: delay} = require('node:timers/promises');

function selectInterestedDecision(documentRoot, ChangeEvent) {
  for (const heading of documentRoot.querySelectorAll('h3')) {
    if (heading.textContent.trim() !== 'Your decision') continue;
    const editor = heading.closest('section');
    if (!editor) continue;
    const field = [...editor.querySelectorAll('select')].find(node =>
      node.offsetWidth && !node.disabled && [...node.options].some(option => option.value === 'INTERESTED'));
    if (!field) continue;
    field.value = 'INTERESTED';
    field.dispatchEvent(new ChangeEvent('change', {bubbles: true}));
    return true;
  }
  return false;
}

if (require.main !== module) {
  module.exports = {selectInterestedDecision};
  return;
}

const [chrome, home, origin, cookie, normal, excluded, skill, mode] = process.argv.slice(2);
const probe = new URL(origin);
const checks = Object.fromEntries(['owner-read-boundary', 'vacancies-normal-excluded', 'skills-inventory',
  'protected-write-idempotent-retry'].map(name => [name, 'not_run']));
let current;
let version;
function begin(name) {
  current = name;
  checks[name] = 'fail';
}
function pass() {
  checks[current] = 'pass';
}
assert.equal(probe.hostname, '127.0.0.1');

const browser = spawn(chrome, [
  '--headless=new', '--remote-debugging-pipe', '--disable-gpu', '--no-first-run',
  '--disable-background-networking', '--disable-component-update', '--disable-sync',
  '--force-webrtc-ip-handling-policy=disable_non_proxied_udp',
  '--disable-default-apps', '--disable-extensions',
  '--proxy-server=http://127.0.0.1:9', '--proxy-bypass-list=<-loopback>;' + probe.host,
  '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
  '--user-data-dir=' + path.join(home, 'chrome'), 'about:blank'
], {stdio: ['ignore', 'ignore', 'inherit', 'pipe', 'pipe']});

let id = 0;
const pending = new Map();
let buffer = '';
const stop = setTimeout(() => {
  console.error('PROBE_BROWSER_TIMEOUT');
  browser.kill('SIGKILL');
  process.exitCode = 1;
}, 45000);

browser.stdio[4].setEncoding('utf8');
browser.stdio[4].on('data', chunk => {
  buffer += chunk;
  for (let boundary; (boundary = buffer.indexOf('\0')) !== -1;) {
    const value = JSON.parse(buffer.slice(0, boundary));
    buffer = buffer.slice(boundary + 1);
    const operation = pending.get(value.id);
    if (!operation) continue;
    pending.delete(value.id);
    if (value.error) operation.reject(new Error('PROBE_BROWSER_COMMAND_FAILED'));
    else operation.resolve(value.result);
  }
});
function closed() {
  for (const {reject} of pending.values()) reject(new Error('PROBE_BROWSER_CLOSED'));
  pending.clear();
}
browser.once('error', closed);
browser.once('exit', closed);
browser.stdio[3].on('error', closed);

function command(method, params = {}, sessionId) {
  return new Promise((resolve, reject) => {
    const key = ++id;
    pending.set(key, {resolve, reject});
    browser.stdio[3].write(JSON.stringify({id: key, method, params, sessionId}) + '\0');
  });
}

async function browserChecks() {
  const identity = await command('Browser.getVersion');
  version = identity.product.split('/').pop();
  begin('owner-read-boundary');
  const anonymous = await fetch(origin + '/vacancies', {signal: AbortSignal.timeout(3000)});
  assert.equal(anonymous.status, 403, 'anonymous read');
  const denied = await fetch(origin + '/feedback', {
    method: 'POST', headers: {Cookie: '__Host-job-agent-session=' + cookie, Origin: origin},
    body: '{}', signal: AbortSignal.timeout(3000)
  });
  assert.equal(denied.status, 403, 'missing CSRF');
  pass();

  const {targetId} = await command('Target.createTarget', {url: 'about:blank'});
  const {sessionId} = await command('Target.attachToTarget', {targetId, flatten: true});
  const page = (method, params) => command(method, params, sessionId);
  const loaded = await page('Network.setCookie', {
    url: origin, name: '__Host-job-agent-session', value: cookie, secure: true, httpOnly: true, path: '/'
  });
  assert.equal(loaded.success, true);
  await page('Page.navigate', {url: origin + '/'});

  async function evaluate(expression) {
    const result = await page('Runtime.evaluate', {expression, awaitPromise: true, returnByValue: true});
    if (result.exceptionDetails) throw new Error('PROBE_UI_EVALUATION_FAILED');
    return result.result.value;
  }
  async function waitFor(expression, diagnostic) {
    for (let attempt = 0; attempt < 60; attempt++) {
      if (await evaluate(expression)) return;
      await delay(100);
    }
    throw new Error(diagnostic);
  }
  const visible = text => 'document.body?.innerText.includes(' + JSON.stringify(text) + ')';
  const selector = 'Array.from(document.querySelectorAll("select")).find(node => Array.from(node.options).some(option => option.value === "EXCLUDED" && option.textContent === "Excluded by Skills"))';
  function click(text) {
    const control = 'Array.from(document.querySelectorAll("button,a,summary")).find(node => node.offsetWidth && node.textContent.trim() === ' + JSON.stringify(text) + ')';
    return waitFor('(() => {const node = ' + control + '; if (!node || node.disabled) return false; node.click(); return true;})()', 'PROBE_CONTROL_MISSING: ' + text);
  }

  function select(selector, value) {
    return waitFor(`(() => {
      const field = [...document.querySelectorAll(${JSON.stringify(selector)})].find(node =>
        node.offsetWidth && [...node.options].some(option => option.value === ${JSON.stringify(value)}));
      if (!field) return false;
      field.value = ${JSON.stringify(value)};
      field.dispatchEvent(new Event('change', {bubbles:true}));
      return true;
    })()`, 'PROBE_SELECT_MISSING');
  }
  async function decision() {
    if (mode !== 'embedded' || !(await evaluate(visible('Save decision')))) await click('Decide');
    await waitFor(`(${selectInterestedDecision.toString()})(document, Event)`, 'PROBE_DECISION_EDITOR_MISSING');
    await click('Save decision');
    await click('Retry saved request');
    await waitFor(visible('Decision saved.'), 'PROBE_DECISION_RECEIPT');
  }

  if (mode === 'embedded') {
    begin('embedded-authenticated');
    await waitFor(visible(normal), 'PROBE_EMBEDDED_OWNER_READ');
    await decision();
    pass();
    return;
  }
  begin('vacancies-normal-excluded');
  await waitFor(visible(normal), 'PROBE_VACANCIES_NORMAL');
  await waitFor('(() => {const node = ' + selector + '; if (!node) return false; node.value = "EXCLUDED"; node.dispatchEvent(new Event("change", {bubbles:true})); return true;})()', 'PROBE_VACANCIES_SELECTOR');
  await waitFor(visible(excluded) + ' && !(' + visible(normal) + ')', 'PROBE_VACANCIES_EXCLUDED');
  pass();
  begin('skills-inventory');
  await click('Skills');
  await waitFor(visible(skill), 'PROBE_SKILLS_INVENTORY');
  pass();
  begin('protected-write-idempotent-retry');
  await waitFor(`(() => {
    const edit = [...document.querySelectorAll('button')].find(b => b.ariaLabel === 'Edit ' + ${JSON.stringify(skill)});
    if (!edit || edit.disabled) return false;
    edit.click();
    return true;
  })()`, 'PROBE_EDIT');
  await waitFor(`(() => {
    const level = document.querySelector('.skill-editor-row label:nth-of-type(2) select');
    if (!level || level.disabled || ![...level.options].some(o => o.value === '0')) return false;
    level.value = '0';
    level.dispatchEvent(new Event('change', {bubbles:true}));
    return true;
  })()`, 'PROBE_ZERO');
  await click('Save');
  await click('Retry saved request');
  await waitFor(visible('confirmed the earlier save'), 'PROBE_WRITE_CONFIRMATION');
  pass();
  if (mode === 'extended') {
    await click('Vacancies');
    await waitFor('Boolean(' + selector + ')', 'PROBE_VACANCIES_SELECTOR');
    await select('select', 'NORMAL');
    await waitFor(visible(normal), 'PROBE_DECISION_CARD');
    begin('vacancy-decision-replay');
    await decision();
    pass();
    begin('skills-override-replay');
    await click('Details');
    await click('Correct this requirement');
    await select('details[open] select', '4');
    await click('Save correction');
    await waitFor(visible('Correction not confirmed'), 'PROBE_OVERRIDE_NOT_RETAINED');
    await click('Skills');
    await click('Retry saved request');
    await waitFor(visible('confirmed the earlier save'), 'PROBE_OVERRIDE_RECEIPT');
    pass();
    begin('source-report');
    await click('Source Report');
    await waitFor(`Boolean(document.querySelector('[aria-label="Source report table"]'))`,
      'PROBE_SOURCE_REPORT');
    await waitFor(`[...document.querySelectorAll('[aria-label="Source report table"] td')].some(cell => cell.textContent === '7')`, 'PROBE_SOURCE_REPORT_ROWS');
    pass();
    begin('market-analysis');
    await click('Market Analysis');
    await waitFor(`Boolean(document.querySelector('[aria-label="Market analysis table"]'))`,
      'PROBE_MARKET_ANALYSIS');
    await waitFor(`[...document.querySelectorAll('[aria-label="Market analysis table"] td')].some(cell => cell.textContent === '7')`, 'PROBE_MARKET_ANALYSIS_ROWS');
    pass();

    begin('session-lifecycle');
    const header = {Cookie: '__Host-job-agent-session=' + cookie};
    const sessionState = async (headers) => (await fetch(origin + '/session',
      {headers, signal: AbortSignal.timeout(3000)})).json();
    assert.equal((await sessionState(header)).state, 'ACTIVE', 'owner session refreshed');
    const activeWithoutCsrf = await fetch(origin + '/feedback', {method:'POST',
      headers:{...header, Origin:origin}, body:'{}', signal:AbortSignal.timeout(3000)});
    assert.equal(activeWithoutCsrf.status, 403, 'missing CSRF on an active session');
    assert.equal((await sessionState({Cookie: '__Host-job-agent-session=' + 'b'.repeat(42) + 'Q'})).state,
      'ENDED', 'expired owner session');
    const wrong = await fetch(origin + '/feedback', {method:'POST',
      headers:{...header, Origin:origin, 'X-CSRF-Token':'obsolete'}, body:'{}', signal:AbortSignal.timeout(3000)});
    assert.equal(wrong.status, 403, 'obsolete CSRF rejected');
    await click('Sign out');
    await waitFor(visible('Sign in'), 'PROBE_SIGNED_OUT');
    assert.equal((await sessionState(header)).state, 'ENDED', 'previous session revoked by logout');
    const after = await fetch(origin + '/feedback', {method:'POST',
      headers:{...header, Origin:origin, 'X-CSRF-Token':'synthetic-csrf'}, body:'{}', signal:AbortSignal.timeout(3000)});
    assert.equal(after.status, 403, 'logged-out CSRF rejected');
    pass();
  }

}

browserChecks().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
}).finally(() => {
  console.log(JSON.stringify({version: version || null, checks}));
  clearTimeout(stop);
  browser.kill();
});
