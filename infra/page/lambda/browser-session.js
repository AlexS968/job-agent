/* Session metadata and CSRF live in memory only. No OAuth token reaches this file. */
function createBrowserSession({request = fetch, ended = () => {}, restored = () => {},
                              delay = ms => new Promise(r => setTimeout(r, ms))} = {}) {
  const transport = request;
  request = async (url, options) => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 22000);
    try { return await transport(url, {...options, signal:controller.signal}); }
    finally { clearTimeout(timer); }
  };
  let metadata, authority, pending, expiryTimer, generation = 0;
  const failure = (message, code) => Object.assign(Error(message), {code});
  const changed = () => failure("Session changed; retry the read or reconcile the retained decision.", "AUTHORITY_CHANGED");
  const temporary = () => failure("Session temporarily unavailable. Retry without replacing pending decisions.", "SESSION_UNAVAILABLE");
  function finish(reason) {
    generation++; clearTimeout(expiryTimer); metadata = undefined; authority = undefined;
    ended(reason);
  }
  function validate(value) {
    if (typeof value.issuer !== "string" || !value.issuer.startsWith("https://") || value.issuer.length > 256
        || typeof value.subject !== "string" || !/^[A-Za-z0-9_-]{1,128}$/.test(value.subject)
        || !Number.isSafeInteger(value.expires) || value.expires <= Date.now()/1000
        || typeof value.csrf !== "string" || !value.csrf || value.csrf.length > 128)
      throw temporary();
  }
  // CSRF is stable for this session, changes on a new session and never leaves memory.
  // Comparing it does not authorize anything: the server remains authoritative.
  const identity = value => JSON.stringify([value.issuer, value.subject, value.expires, value.csrf]);
  const parse = async response => {
    if (!response.ok) throw temporary();
    return response.json();
  };
  async function bootstrap() {
    const value = await parse(await request("/session", {cache:"no-store", credentials:"same-origin"}));
    if (!["ACTIVE", "REFRESH_REQUIRED", "ENDED", "REAUTHENTICATE"].includes(value.state)) throw temporary();
    if (["ACTIVE", "REFRESH_REQUIRED"].includes(value.state)) validate(value);
    return value;
  }
  async function reconcile() {
    let current = generation, replaced = false, refreshed = false;
    const check = () => { if (current !== generation) throw changed(); };
    function observe(value) {
      check();
      if (["ENDED", "REAUTHENTICATE"].includes(value.state)) {
        finish(value.state);
        return false;
      }
      const next = identity(value);
      if (authority && authority !== next) {
        generation++; current = generation; replaced = true;
        clearTimeout(expiryTimer); metadata = undefined;
        ended("AUTHORITY_CHANGED");
      }
      authority = next;
      return true;
    }
    let value = await bootstrap();
    if (!observe(value)) return null;
    if (value.state === "REFRESH_REQUIRED") {
      let result;
      try {
        result = await request("/auth/refresh", {method:"POST", credentials:"same-origin", cache:"no-store",
          headers:{"X-CSRF-Token":value.csrf, "Content-Type":"application/json"}, body:"{}"});
      } catch {
        check(); // Transport uncertainty is reconciled once, never by replaying refresh.
      }
      check();
      let busy = false;
      if (result && !result.ok) {
        let body;
        try { body = await result.json(); } catch { body = {}; }
        check();
        busy = body.code === "REFRESH_IN_PROGRESS";
      }
      // This authoritative read also handles terminal error responses and a lost
      // refresh response. No error label alone is treated as proof of logout.
      value = await bootstrap();
      if (!observe(value)) return null;
      for (let attempt = 0; busy && value.state === "REFRESH_REQUIRED" && attempt < 3; attempt++) {
        await delay(500); check();
        value = await bootstrap();
        if (!observe(value)) return null;
      }
      if (value.state !== "ACTIVE") {
        if (busy) throw failure("Another tab is refreshing access. Retry shortly; pending decisions are retained.", "SESSION_BUSY");
        throw temporary();
      }
      refreshed = true;
    }
    check();
    metadata = value;
    clearTimeout(expiryTimer);
    expiryTimer = setTimeout(() => finish("ENDED"), Math.max(0, value.expires * 1000 - Date.now()));
    expiryTimer.unref?.();
    restored(value, {replaced});
    return {...value, refreshed};
  }
  const ensure = () => {
    if (!pending) pending = reconcile().finally(() => { pending = undefined; });
    return pending;
  };
  return {
    ensure,
    owner: () => metadata?.state === "ACTIVE" ? JSON.stringify([metadata.issuer, metadata.subject]) : undefined,
    async read(url, options, read) {
      const admitted = generation;
      if (!await ensure()) throw failure("Sign in to view vacancies.", "SESSION_ENDED");
      if (admitted !== generation) throw changed();
      let response = await read(url, {...options, credentials:"same-origin"});
      if (admitted !== generation) throw changed();
      if (response.status === 401 || response.status === 403) {
        const recovered = await ensure();
        if (admitted !== generation) throw changed();
        if (recovered?.refreshed) response = await read(url, {...options, credentials:"same-origin"});
      }
      if (admitted !== generation) throw changed();
      const json = response.json.bind(response);
      response.json = async () => {
        const body = await json();
        if (admitted !== generation) throw changed();
        return body;
      };
      return response;
    },
    async write(url, payload) {
      const admitted = generation, prior = authority;
      if (!await ensure() || admitted !== generation || prior !== authority) throw changed();
      // Exactly one write. No retry after transport/503/authorization failures.
      const response = await request(url, {method:"POST", cache:"no-store", credentials:"same-origin",
        headers:{"Content-Type":"application/json", "X-CSRF-Token":metadata.csrf}, body:payload});
      if (admitted !== generation) throw changed();
      const json = response.json.bind(response);
      response.json = async () => {
        const body = await json();
        if (admitted !== generation) throw changed();
        return body;
      };
      return response;
    },
    async login() {
      generation++;
      const result = await parse(await request("/auth/login", {method:"POST", credentials:"same-origin", cache:"no-store",
        headers:{"Content-Type":"application/json", "X-Job-Agent-Intent":"login"}, body:"{}"}));
      if (typeof result.url !== "string" || !result.url.startsWith("https://")) throw Error("Sign-in unavailable.");
      return result.url;
    },
    async logout() {
      generation++; // Already committed feedback is not undone by logout.
      const current = await bootstrap();
      const result = await request("/logout", {method:"POST", credentials:"same-origin", cache:"no-store",
        headers:{"Content-Type":"application/json", "X-CSRF-Token":current.csrf || "",
          "X-Job-Agent-Intent":"login"}, body:"{}"});
      await parse(result);
      finish("ENDED");
    },
    invalidate() { finish("ENDED"); }
  };
}
if (typeof module !== "undefined") module.exports = {createBrowserSession};
