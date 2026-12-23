/** Shared WebAuthn, OAuth, and login-flow helpers. */
import assert from "node:assert/strict";
import test from "node:test";
import {
  authorizationUrl,
  createAssertion,
  createPage,
  createServer,
  jsonResponse,
  PKCE_CHALLENGE,
  settle,
} from "../tests_support/browser_page.mjs";

const ORIGIN = "https://ha.example";

function loadHelpers(options) {
  const page = createPage(options);
  page.run("passkey-auth-login.js");
  return { ...page, auth: page.window.haPasskeyAuth };
}

function plain(value) {
  return JSON.parse(JSON.stringify(value));
}

function contextOf(parameters) {
  const { auth } = loadHelpers();
  const context = auth.getAuthorizationContext(`?${new URLSearchParams(parameters)}`, ORIGIN);
  return { auth, context };
}

// --- OAuth parameters ------------------------------------------------------------------

test("keeps OAuth state, redirect URI, and PKCE from an authorize URL", () => {
  const { auth } = loadHelpers({ url: authorizationUrl() });

  assert.deepEqual(plain(auth.getPageContext()), {
    clientId: "https://ha.example/",
    redirectUri: "https://ha.example/?auth_callback=1&source=mobile",
    state: "encoded-state+/=",
    codeChallenge: PKCE_CHALLENGE,
    codeChallengeMethod: "S256",
    responseType: "code",
    storeToken: true,
  });
});

test("uses the defaults of the own page when no OAuth parameters are present", () => {
  const { auth, context } = contextOf({});

  assert.equal(context.clientId, "https://ha.example/");
  assert.equal(context.redirectUri, "https://ha.example/?auth_callback=1");
  assert.deepEqual(JSON.parse(atob(context.state)), {
    hassUrl: ORIGIN,
    clientId: "https://ha.example/",
  });
  assert.equal(context.storeToken, true);
  assert.deepEqual(plain(auth.buildLoginFlowRequest(context, "passkey_fido2_auth")), {
    client_id: "https://ha.example/",
    redirect_uri: "https://ha.example/?auth_callback=1",
    handler: ["passkey_fido2_auth", null],
  });
});

test("forwards PKCE but not response_type, which older Core releases refuse", () => {
  const { auth } = loadHelpers({ url: authorizationUrl() });
  const request = auth.buildLoginFlowRequest(auth.getPageContext(), "passkey_fido2_auth");

  assert.deepEqual(plain(request), {
    client_id: "https://ha.example/",
    redirect_uri: "https://ha.example/?auth_callback=1&source=mobile",
    handler: ["passkey_fido2_auth", null],
    code_challenge: PKCE_CHALLENGE,
    code_challenge_method: "S256",
  });
});

const client = { client_id: "https://ha.example/" };
for (const [name, parameters, error] of [
  [
    "a malformed PKCE challenge",
    { ...client, state: "s", code_challenge: "short", code_challenge_method: "S256" },
    /invalid_pkce_parameters/,
  ],
  [
    "the plain PKCE method",
    { ...client, state: "s", code_challenge: PKCE_CHALLENGE, code_challenge_method: "plain" },
    /invalid_pkce_parameters/,
  ],
  [
    "PKCE without a state",
    { ...client, code_challenge: PKCE_CHALLENGE, code_challenge_method: "S256" },
    /oauth_state_missing/,
  ],
  ["a client without a state", client, /oauth_state_missing/],
  [
    "other response types",
    { ...client, state: "s", response_type: "token" },
    /unsupported_response_type/,
  ],
]) {
  test(`refuses ${name}`, () => {
    const { auth, context } = contextOf(parameters);
    assert.throws(() => auth.buildLoginFlowRequest(context, "passkey_fido2_auth"), error);
  });
}

test("accepts the Companion App, which sends no state", () => {
  const { auth, context } = contextOf({
    client_id: "https://home-assistant.io/iOS",
    redirect_uri: "homeassistant://auth-callback",
    response_type: "code",
  });

  auth.buildLoginFlowRequest(context, "passkey_fido2_auth");
  assert.equal(
    auth.buildCallbackUrl(context.redirectUri, "auth-code", context.state, context.storeToken),
    "homeassistant://auth-callback?code=auth-code",
  );
});

test("honors an explicit request not to store a token", () => {
  const { auth, context } = contextOf({ ...client, storeToken: "false" });
  const callback = auth.buildCallbackUrl(
    "https://ha.example/?auth_callback=1&storeToken=true",
    "auth-code",
    null,
    context.storeToken,
  );

  assert.equal(context.storeToken, false);
  assert.equal(new URL(callback).searchParams.has("storeToken"), false);
});

test("returns to the original callback with its query and auth data intact", () => {
  const { auth } = loadHelpers();
  const target = new URL(
    auth.buildCallbackUrl(
      "https://ha.example/?auth_callback=1&source=mobile",
      "auth-code+/=",
      "original-state+/=",
      true,
    ),
  );

  assert.deepEqual(Object.fromEntries(target.searchParams), {
    auth_callback: "1",
    source: "mobile",
    code: "auth-code+/=",
    state: "original-state+/=",
    storeToken: "true",
  });
});

// --- Sign-in ---------------------------------------------------------------------------

test("signs in and returns the address that finishes the login", async () => {
  const { auth, server } = loadHelpers({ url: authorizationUrl() });
  const statuses = [];

  const callback = new URL(await auth.signIn((key) => statuses.push(key)));

  assert.equal(callback.searchParams.get("code"), "auth-code");
  assert.equal(callback.searchParams.get("state"), "encoded-state+/=");
  assert.deepEqual([...new Set(statuses)], [
    "login_starting",
    "login_touch",
    "login_submitting",
  ]);
  const flow = server.bodyOf("POST /auth/login_flow");
  assert.equal(flow.code_challenge, PKCE_CHALLENGE);
  const answer = server.bodyOf("POST /auth/login_flow/flow-1");
  assert.equal(answer.challenge_id, "challenge-1");
  assert.equal(JSON.parse(answer.assertion).response.signature, "Bg");
  assert.equal(server.count("DELETE /auth/login_flow/flow-1"), 0);
});

test("opens the prompt within the click when the options are preloaded", async () => {
  const { auth, navigator } = loadHelpers({ url: authorizationUrl() });
  await auth.preloadPasskeyLoginOptions();
  let prompted = false;
  navigator.credentials.get = async ({ publicKey }) => {
    prompted = true;
    assert.ok(publicKey.challenge instanceof ArrayBuffer);
    // Password managers offer their passkeys only if this field is missing.
    assert.equal(Object.hasOwn(publicKey, "allowCredentials"), false);
    return createAssertion();
  };

  const signIn = auth.signIn();

  assert.equal(prompted, true);
  await signIn;
});

test("uses preloaded options for one attempt only", async () => {
  const { auth, server } = loadHelpers();
  await auth.preloadPasskeyLoginOptions();

  await auth.signIn();
  await auth.signIn();

  assert.equal(server.count("POST /api/passkey_fido2_auth/login/options"), 2);
});

test("does not use options that were loaded for another account", async () => {
  const { auth, server } = loadHelpers();
  await auth.preloadPasskeyLoginOptions({ username: "anna" });

  assert.equal(auth.takePreloadedPasskeyLoginOptions({ username: "ben" }), null);
  await auth.signIn(undefined, { username: "ben" });

  const bodies = server.calls
    .filter((call) => call.name === "POST /api/passkey_fido2_auth/login/options")
    .map((call) => call.body);
  assert.deepEqual(bodies, [{ username: "anna" }, { username: "ben" }]);
});

test("deletes the login flow when the user cancels", async () => {
  const { auth, navigator, server } = loadHelpers();
  navigator.credentials.get = async () => {
    throw new DOMException("cancelled", "NotAllowedError");
  };

  await assert.rejects(auth.signIn(), { name: "NotAllowedError" });
  await settle();

  assert.equal(server.count("DELETE /auth/login_flow/flow-1"), 1);
});

test("deletes a login flow that is created after the sign-in failed", async () => {
  let createFlow;
  const server = createServer({
    "POST /auth/login_flow": () =>
      new Promise((resolve) => {
        createFlow = () => resolve(jsonResponse({ flow_id: "flow-1" }));
      }),
    "POST /api/passkey_fido2_auth/login/options": () =>
      jsonResponse({ error: "no_credentials_registered" }, 404),
  });
  const { auth } = loadHelpers({ server });

  await assert.rejects(auth.signIn(), /no_credentials_registered/);
  assert.equal(server.count("DELETE /auth/login_flow/flow-1"), 0);
  createFlow();
  await settle();

  assert.equal(server.count("DELETE /auth/login_flow/flow-1"), 1);
});

test("closes the prompt when Core would ignore PKCE", async () => {
  const server = createServer({
    "GET /.well-known/oauth-authorization-server": () => jsonResponse({}),
  });
  const { auth, navigator } = loadHelpers({ url: authorizationUrl(), server });
  await auth.preloadPasskeyLoginOptions();
  navigator.credentials.get = ({ signal }) =>
    new Promise((_resolve, reject) => {
      signal.addEventListener("abort", () => reject(new DOMException("", "AbortError")));
    });

  await assert.rejects(auth.signIn(), /oauth_pkce_unsupported/);

  assert.equal(server.count("POST /auth/login_flow"), 0);
});

test("reports a refused passkey and deletes the flow", async () => {
  const server = createServer({
    "POST /auth/login_flow/flow-1": () =>
      jsonResponse({ type: "form", errors: { base: "invalid_auth" } }),
  });
  const { auth } = loadHelpers({ server });

  await assert.rejects(auth.signIn(), /invalid_auth/);
  await settle();

  assert.equal(server.count("DELETE /auth/login_flow/flow-1"), 1);
});

test("explains missing WebAuthn support without contacting the server", async () => {
  const { auth, server, window } = loadHelpers();
  window.isSecureContext = false;

  await assert.rejects(auth.signIn(), /login_unsupported/);

  assert.equal(server.calls.length, 0);
});

// --- Password managers -----------------------------------------------------------------

/** Password managers replace the functions of this page, but not those of the browser. */
function installPasswordManager(page, method) {
  const asked = [];
  const { credentials } = page.navigator;
  const builtIn = credentials[method];
  page.window.CredentialsContainer = class {};
  page.window.CredentialsContainer.prototype[method] = function (...args) {
    assert.equal(this, credentials);
    asked.push("browser");
    return builtIn(...args);
  };
  credentials[method] = async (...args) => {
    asked.push("password manager");
    return builtIn(...args);
  };
  return asked;
}

for (const [hints, expected] of [
  [["security-key"], "browser"],
  [undefined, "password manager"],
]) {
  test(`asks the ${expected} to sign in with hints ${hints}`, async () => {
    const page = loadHelpers({
      server: createServer({
        "POST /api/passkey_fido2_auth/login/options": () =>
          jsonResponse({ challenge_id: "challenge-1", publicKey: { challenge: "AQID", hints } }),
      }),
    });
    const asked = installPasswordManager(page, "get");

    await page.auth.triggerPasskeyLogin();

    assert.deepEqual(asked, [expected]);
  });
}

// --- Registration ----------------------------------------------------------------------

function createRegistrationPage(attachment) {
  const page = loadHelpers();
  const requests = [];
  page.navigator.credentials.create = async ({ publicKey }) => {
    assert.ok(publicKey.challenge instanceof ArrayBuffer);
    assert.ok(publicKey.user.id instanceof ArrayBuffer);
    return {
      ...createAssertion(),
      authenticatorAttachment: attachment,
      response: {
        clientDataJSON: Uint8Array.from([4]).buffer,
        attestationObject: Uint8Array.from([5]).buffer,
        getTransports: () => ["internal"],
      },
      getClientExtensionResults: () => ({ credProps: { rk: true }, other: 1 }),
    };
  };
  const hass = {
    async fetchWithAuth(url, init) {
      const body = JSON.parse(init.body);
      requests.push({ url, body });
      return url.endsWith("/register/options")
        ? jsonResponse({
            challenge_id: "challenge-2",
            publicKey: {
              challenge: "AQID",
              user: { id: "AQID", name: "anna" },
              ...(body.security_key && { hints: ["security-key"] }),
            },
          })
        : jsonResponse({ credential: { label: body.label || body.fallback_label } });
    },
  };
  return { ...page, hass, requests };
}

test("registers a passkey and lets the server find a name", async () => {
  const { auth, hass, requests } = createRegistrationPage("cross-platform");

  const credential = await auth.registerPasskey(hass, {
    fallbackLabels: { platform: "This device", "cross-platform": "Security key" },
    securityKey: true,
  });

  assert.equal(credential.label, "Security key");
  assert.deepEqual(requests[0].body, { security_key: true, discoverable: true });
  const { challenge_id: challengeId, credential: answer, label } = requests[1].body;
  assert.equal(challengeId, "challenge-2");
  assert.equal(label, "");
  assert.deepEqual(answer.response.transports, ["internal"]);
  assert.deepEqual(answer.clientExtensionResults, { credProps: { rk: true } });
});

for (const [securityKey, expected] of [
  [true, "browser"],
  [false, "password manager"],
]) {
  test(`asks the ${expected} to register with securityKey: ${securityKey}`, async () => {
    const page = createRegistrationPage("cross-platform");
    const asked = installPasswordManager(page, "create");

    await page.auth.registerPasskey(page.hass, { securityKey });

    assert.deepEqual(asked, [expected]);
  });
}

test("offers registration to custom cards", async () => {
  const { auth, document, hass, requests } = createRegistrationPage("platform");
  const app = document.createElement("home-assistant");
  app.hass = hass;
  document.body.append(app);

  assert.equal((await auth.registerNewPasskey("Kitchen tablet")).label, "Kitchen tablet");
  assert.equal(requests[1].body.label, "Kitchen tablet");
});

test("passes on why the server refused a registration", async () => {
  const { auth, hass } = createRegistrationPage("platform");
  hass.fetchWithAuth = async () => jsonResponse({ error: "already_registered" }, 409);

  await assert.rejects(auth.registerPasskey(hass), /already_registered/);
  await assert.rejects(auth.registerPasskey(undefined), /session_error/);
});
