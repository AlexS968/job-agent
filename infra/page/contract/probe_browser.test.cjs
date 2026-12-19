'use strict';

const assert = require('node:assert/strict');
const {test} = require('node:test');
const {selectInterestedDecision, checkSessionLifecycle} = require('./probe_browser.cjs');

for (const client of ['React', 'embedded']) {
  test(client + ' selects INTERESTED in the editor even when the list filter comes first', () => {
    const changes = [];
    function field(name, value) {
      return {value, offsetWidth: 100, options: [{value}, {value: 'INTERESTED'}],
        dispatchEvent: event => changes.push([name, event.type, event.bubbles])};
    }
    const filter = field('Owner decision', 'ALL');
    const editor = field('Decision', '');
    const headings = [
      {textContent: 'Vacancy filters', closest: () => ({querySelectorAll: () => [filter]})},
      {textContent: 'Your decision', closest: tag => {
        assert.equal(tag, 'section');
        return {querySelectorAll: () => {
          assert.equal(editor.offsetWidth > 0, true);
          return [editor];
        }};
      }}
    ];
    const document = {querySelectorAll: selector => selector === 'h3' ? headings : [filter, editor]};

    assert.equal(selectInterestedDecision(document, Event), true);
    assert.equal(filter.value, 'ALL');
    assert.equal(editor.value, 'INTERESTED');
    assert.deepEqual(changes, [['Decision', 'change', true]]);
  });
}

function lifecycleFixture(failure) {
  const origin = 'http://127.0.0.1:8000', cookie = 'synthetic-cookie';
  const header = '__Host-job-agent-session=' + cookie;
  const steps = [];
  let server = 'ACTIVE', signedOut = false;
  let confirm, entered;
  const confirmation = new Promise(resolve => { confirm = resolve; });
  const waiting = new Promise(resolve => { entered = resolve; });
  const fail = code => { if (failure === code) throw new Error('private-response-not-for-logs'); };
  const options = {origin, cookie,
    visible(text) { return text; },
    async click(text) {
      assert.equal(text, 'Sign out'); steps.push('logout-control');
      fail('PROBE_LIFECYCLE_LOGOUT_CONTROL'); signedOut = true;
    },
    async waitFor(expression, diagnostic) {
      steps.push(diagnostic);
      fail(diagnostic);
      if (diagnostic === 'PROBE_LIFECYCLE_SIGNED_OUT') {
        assert.equal(expression, 'Sign in'); assert.equal(signedOut, true); assert.equal(server, 'ACTIVE');
      } else {
        assert.equal(diagnostic, 'PROBE_LIFECYCLE_LOGOUT_CONFIRMED');
        assert.match(expression, /#auth-state/); assert.match(expression, /=== 'Signed out\. Pending requests are retained\.'/);
        assert.equal(server, 'ACTIVE'); entered(); await confirmation; server = 'ENDED';
      }
    },
    async request(url, init) {
      const route = new URL(url).pathname;
      if (route === '/session') {
        if (init.headers.Cookie !== header) {
          assert.equal(init.headers.Cookie, '__Host-job-agent-session=' + 'b'.repeat(42) + 'Q');
          steps.push('expired'); return {json: async () => ({state: failure === 'PROBE_LIFECYCLE_EXPIRED_SESSION' ? 'ACTIVE' : 'ENDED'})};
        }
        const revoked = signedOut;
        steps.push(revoked ? 'old-session-after-logout' : 'active-session');
        const code = revoked ? 'PROBE_LIFECYCLE_REVOKED_SESSION' : 'PROBE_LIFECYCLE_OWNER_ACTIVE';
        return {json: async () => ({state: failure === code ? (revoked ? 'ACTIVE' : 'ENDED') : server})};
      }
      assert.equal(route, '/feedback'); assert.equal(init.method, 'POST');
      assert.equal(init.headers.Cookie, header); assert.equal(init.headers.Origin, origin); assert.equal(init.body, '{}');
      const csrf = init.headers['X-CSRF-Token'];
      const code = csrf === undefined ? 'PROBE_LIFECYCLE_ACTIVE_CSRF' :
        csrf === 'obsolete' ? 'PROBE_LIFECYCLE_OBSOLETE_CSRF' : 'PROBE_LIFECYCLE_REVOKED_CSRF';
      if (code === 'PROBE_LIFECYCLE_REVOKED_CSRF') assert.equal(csrf, 'synthetic-csrf');
      steps.push(code); return {status: failure === code ? 200 : 403};
    }
  };
  return {options, steps, waiting, confirm};
}

test('lifecycle waits for confirmed logout before reading the previous server session', async () => {
  const fixture = lifecycleFixture();
  const checking = checkSessionLifecycle(fixture.options);
  await fixture.waiting;
  assert.equal(fixture.steps.at(-1), 'PROBE_LIFECYCLE_LOGOUT_CONFIRMED');
  assert.ok(!fixture.steps.includes('old-session-after-logout'));
  fixture.confirm(); await checking;
  assert.deepEqual(fixture.steps, ['active-session', 'PROBE_LIFECYCLE_ACTIVE_CSRF', 'expired',
    'PROBE_LIFECYCLE_OBSOLETE_CSRF', 'logout-control', 'PROBE_LIFECYCLE_SIGNED_OUT',
    'PROBE_LIFECYCLE_LOGOUT_CONFIRMED', 'old-session-after-logout', 'PROBE_LIFECYCLE_REVOKED_CSRF']);
});

for (const code of ['PROBE_LIFECYCLE_OWNER_ACTIVE', 'PROBE_LIFECYCLE_ACTIVE_CSRF',
  'PROBE_LIFECYCLE_EXPIRED_SESSION', 'PROBE_LIFECYCLE_OBSOLETE_CSRF', 'PROBE_LIFECYCLE_LOGOUT_CONTROL',
  'PROBE_LIFECYCLE_SIGNED_OUT', 'PROBE_LIFECYCLE_LOGOUT_CONFIRMED', 'PROBE_LIFECYCLE_REVOKED_SESSION',
  'PROBE_LIFECYCLE_REVOKED_CSRF']) {
  test('lifecycle failure emits only ' + code, async () => {
    const fixture = lifecycleFixture(code); fixture.confirm();
    await assert.rejects(checkSessionLifecycle(fixture.options), error => error.message === code);
    if (code === 'PROBE_LIFECYCLE_LOGOUT_CONFIRMED') assert.ok(!fixture.steps.includes('old-session-after-logout'));
  });
}
