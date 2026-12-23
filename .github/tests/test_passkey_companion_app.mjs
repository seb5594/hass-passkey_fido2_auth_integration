/** The Companion App leaves the passkey to the browser and finishes the sign-in itself. */
import assert from "node:assert/strict";
import test from "node:test";
import {
  ANDROID_APP,
  createElement,
  createPage,
  createServer,
  jsonResponse,
  settle,
} from "../tests_support/browser_page.mjs";

const IPHONE_APP = "Mozilla/5.0 (iPhone; CPU iPhone OS 26_2 like Mac OS X) Mobile/HomeAssistant";
const APP_PAGE =
  "https://ha.example/auth/authorize?response_type=code" +
  "&client_id=https%3A%2F%2Fhome-assistant.io%2Fandroid" +
  "&redirect_uri=homeassistant%3A%2F%2Fauth-callback";
const APP_SIGN_IN = "POST /api/passkey_fido2_auth/app_sign_in";
const RESULT = `${APP_SIGN_IN}/sign-in-1`;
const ANSWER = { challenge_id: "challenge-1", assertion: '{"id":"credential-id"}' };

// --- In the app -----------------------------------------------------------------------------

function openAppPage({ answers = {}, results = [{ answer: ANSWER }], ...options } = {}) {
  const pending = [...results];
  const server = createServer({
    [APP_SIGN_IN]: () =>
      jsonResponse({ sign_in_id: "sign-in-1", secret: "secret-1", origin: "https://ha.example" }),
    [RESULT]: () => {
      const result = pending.length > 1 ? pending.shift() : pending[0];
      if (result instanceof Error) throw result;
      return jsonResponse(result, result.error ? 404 : 200);
    },
    ...answers,
  });
  const page = createPage({ url: APP_PAGE, userAgent: ANDROID_APP, server, ...options });
  delete page.window.PublicKeyCredential;
  page.run(
    "passkey-messages.js",
    "passkey-auth-login.js",
    "passkey-companion-app.js",
    "passkey-auth-redirect.js",
  );
  const [pickProvider] = page.listeners["pick-auth-provider"];
  return {
    ...page,
    overlay: () => page.document.getElementById("ha-passkey-auth-overlay"),
    find: (name) => page.document.getElementById(`ha-passkey-auth-${name}`),
    signIn: () =>
      pickProvider({
        detail: { type: "passkey_fido2_auth" },
        preventDefault() {},
        stopImmediatePropagation() {},
      }),
  };
}

test("finishes the sign-in with the answer from the browser", async () => {
  const page = openAppPage({ results: [{ answer: null }, { answer: null }, { answer: ANSWER }] });

  await page.signIn();

  assert.deepEqual(page.server.bodyOf(RESULT), { secret: "secret-1" });
  assert.equal(page.server.count(RESULT), 3);
  assert.deepEqual(page.server.bodyOf("POST /auth/login_flow"), {
    client_id: "https://home-assistant.io/android",
    redirect_uri: "homeassistant://auth-callback",
    handler: ["passkey_fido2_auth", null],
  });
  assert.deepEqual(page.server.bodyOf("POST /auth/login_flow/flow-1"), {
    ...ANSWER,
    client_id: "https://home-assistant.io/android",
  });
  assert.equal(page.location.replaced, "homeassistant://auth-callback?code=auth-code");
  assert.equal(page.overlay(), null);
});

test("opens an address that Android's app takes for another server", async () => {
  const page = openAppPage();

  await page.signIn();

  assert.equal(
    page.location.assigned,
    "https://ha.example./auth/passkey_fido2_auth#app=android&id=sign-in-1",
  );
});

test("opens the public address directly if the app uses the local one", async () => {
  const page = openAppPage({ url: APP_PAGE.replace("https://ha.example", "http://10.0.0.2:8123") });

  await page.signIn();

  assert.match(page.location.assigned, /^https:\/\/ha\.example\/auth\/passkey_fido2_auth#/);
});

test("asks the iPhone for a new window, which its app shows in the browser", async () => {
  const page = openAppPage({ userAgent: IPHONE_APP });

  await page.signIn();

  assert.deepEqual(page.window.opened, [
    ["https://ha.example/auth/passkey_fido2_auth#app=apple&id=sign-in-1", "_blank"],
  ]);
  assert.equal(page.location.assigned, null);
});

test("keeps waiting while the phone has no connection", async () => {
  const page = openAppPage({
    results: [new TypeError("Failed to fetch"), { error: "request_failed" }, { answer: ANSWER }],
  });

  await page.signIn();

  assert.equal(page.location.replaced, "homeassistant://auth-callback?code=auth-code");
});

test("lets the user open the browser again or give up", async () => {
  const page = openAppPage({ results: [{ answer: null }] });
  const done = page.signIn();
  await settle();
  assert.match(page.find("status").textContent, /^Continue in your browser/);

  page.location.assigned = null;
  page.find("app_open_browser").click();
  assert.match(page.location.assigned, /^https:\/\/ha\.example\./);

  page.find("app_cancel").click();
  await done;
  await settle();
  assert.equal(page.overlay(), null);
  assert.equal(page.location.replaced, null);
  assert.equal(page.server.count("DELETE /auth/login_flow/flow-1"), 1);
});

for (const [code, message] of [
  ["app_sign_in_disabled", /^The app cannot use passkeys on its own/],
  ["app_network_unknown", /^Home Assistant cannot see the address of your device/],
  ["no_credentials_registered", /^No passkeys are registered yet/],
]) {
  test(`explains ${code} without opening the browser`, async () => {
    const page = openAppPage({
      answers: { [APP_SIGN_IN]: () => jsonResponse({ error: code }, 403) },
    });

    await page.signIn();

    assert.equal(page.overlay().attributes.role, "alertdialog");
    assert.match(page.find("status").textContent, message);
    assert.equal(page.location.assigned, null);
  });
}

test("stops when the sign-in has expired", async () => {
  const page = openAppPage({ results: [{ answer: null }, { error: "app_sign_in_expired" }] });

  await page.signIn();

  assert.match(page.find("status").textContent, /^This sign-in has expired/);
});

test("lets the server open Chrome if it refuses the address with a dot", async () => {
  const page = openAppPage({ unreachableHosts: ["ha.example."] });

  await page.signIn();

  assert.equal(
    page.location.assigned,
    "https://ha.example/api/passkey_fido2_auth/open_chrome" +
      "?origin=https%3A%2F%2Fha.example&app=android&id=sign-in-1",
  );
  assert.equal(page.location.replaced, "homeassistant://auth-callback?code=auth-code");
});

test("leaves ordinary web views without passkeys alone", async () => {
  const page = openAppPage({ url: APP_PAGE.replace("homeassistant%3A", "https%3A") });

  await page.signIn();

  assert.match(page.find("status").textContent, /^This browser does not support passkey/);
  assert.equal(page.server.calls.length, 0);
});

// --- In the browser ------------------------------------------------------------------------------

const REQUEST_URL = "/api/passkey_fido2_auth/app_sign_in/sign-in-1";
const BROWSER_PAGE = "https://ha.example/auth/passkey_fido2_auth#app=android&id=sign-in-1";

async function openBrowserPage({ url = BROWSER_PAGE, answers = {}, supported = true } = {}) {
  const elements = Object.fromEntries(
    Object.entries({
      title: "page-title",
      intro: "page-intro",
      button: "passkey-login",
      status: "login-status",
      error: "login-error",
      usernameSection: "username-section",
      username: "login-username",
      backLink: "back-link",
    }).map(([name, id]) => [name, createElement("div", { id, hidden: false, value: "" })]),
  );
  const server = createServer({
    [`GET ${REQUEST_URL}`]: () =>
      jsonResponse({ challenge_id: "challenge-1", publicKey: { challenge: "AQID" } }),
    [`PUT ${REQUEST_URL}`]: () => jsonResponse({ status: "answered" }),
    ...answers,
  });
  const page = createPage({ url, server, elements: Object.values(elements) });
  if (!supported) delete page.window.PublicKeyCredential;
  page.run(
    "passkey-messages.js",
    "passkey-auth-login.js",
    "passkey-companion-app.js",
    "passkey-login-page.js",
  );
  await settle();
  return { ...page, ...elements };
}

test("moves to the real address before anything else", async () => {
  const page = await openBrowserPage({ url: BROWSER_PAGE.replace("ha.example", "ha.example.") });

  assert.equal(page.location.replaced, BROWSER_PAGE);
  assert.equal(page.server.calls.length, 0);
});

test("asks for the passkey only after a warning and a click", async () => {
  const page = await openBrowserPage();
  assert.match(page.intro.textContent, /^Only continue if you just started this sign-in yourself/);
  assert.equal(page.server.count(`PUT ${REQUEST_URL}`), 0);

  await page.button.click();

  const answer = page.server.bodyOf(`PUT ${REQUEST_URL}`);
  assert.equal(answer.challenge_id, "challenge-1");
  assert.equal(JSON.parse(answer.assertion).id, "credential-id");
  // This browser does not sign in itself.
  assert.equal(page.server.count("POST /auth/login_flow"), 0);
});

for (const [app, link] of [
  ["android", "homeassistant://invite"],
  ["apple", "homeassistant:/"],
  ["https://evil.example", "homeassistant:/"],
]) {
  test(`returns to the app: ${app}`, async () => {
    const url = BROWSER_PAGE.replace("app=android", `app=${encodeURIComponent(app)}`);
    const page = await openBrowserPage({ url });
    assert.equal(page.backLink.href, link);

    await page.button.click();

    assert.equal(page.location.assigned, link);
    assert.equal(page.window.closed, false);
    page.document.hidden = true;
    page.dispatch("visibilitychange");
    assert.equal(page.window.closed, true);
  });
}

test("lets the user try again after a cancelled prompt", async () => {
  const page = await openBrowserPage();
  const { get } = page.navigator.credentials;
  page.navigator.credentials.get = async () => {
    throw new DOMException("cancelled", "NotAllowedError");
  };

  await page.button.click();
  assert.equal(page.error.hidden, false);
  assert.equal(page.location.assigned, null);

  page.navigator.credentials.get = get;
  await page.button.click();
  assert.equal(page.location.assigned, "homeassistant://invite");
});

for (const [code, message] of [
  ["app_other_network", /^The app and this browser use different connections/],
  ["app_sign_in_expired", /^This sign-in has expired/],
]) {
  test(`explains ${code}`, async () => {
    const page = await openBrowserPage({
      answers: { [`GET ${REQUEST_URL}`]: () => jsonResponse({ error: code }, 403) },
    });

    assert.match(page.error.textContent, message);
    assert.equal(page.button.disabled, true);
  });
}

test("explains a browser without passkeys", async () => {
  const page = await openBrowserPage({ supported: false });

  assert.match(page.error.textContent, /^This browser does not support passkey/);
  assert.equal(page.button.disabled, true);
});
