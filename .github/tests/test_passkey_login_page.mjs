/** The standalone sign-in page at /auth/passkey_fido2_auth. */
import assert from "node:assert/strict";
import test from "node:test";
import {
  authorizationUrl,
  createElement,
  createPage,
  createServer,
  jsonResponse,
  settle,
} from "../tests_support/browser_page.mjs";

async function loadPage(answers = {}) {
  const elements = {
    button: createElement("button", { id: "passkey-login", disabled: false }),
    status: createElement("p", { id: "login-status" }),
    error: createElement("p", { id: "login-error", hidden: true }),
    usernameSection: createElement("div", { id: "username-section", hidden: true }),
    username: createElement("input", { id: "login-username", value: "" }),
  };
  const page = createPage({
    url: authorizationUrl("/auth/passkey_fido2_auth"),
    server: createServer(answers),
    elements: Object.values(elements),
  });
  page.run(
    "passkey-messages.js",
    "passkey-auth-login.js",
    "passkey-companion-app.js",
    "passkey-login-page.js",
  );
  await settle();
  return { ...page, ...elements };
}

test("signs in and returns to Home Assistant", async () => {
  const { button, location, usernameSection } = await loadPage();
  assert.equal(usernameSection.hidden, true);

  await button.click();

  assert.equal(new URL(location.replaced).searchParams.get("code"), "auth-code");
});

test("asks for the username if security keys without own storage are allowed", async () => {
  const { button, server, username, usernameSection } = await loadPage({
    "POST /api/passkey_fido2_auth/login/options": () =>
      jsonResponse({
        challenge_id: "challenge-1",
        publicKey: { challenge: "AQID" },
        username_lookup: true,
      }),
  });
  assert.equal(usernameSection.hidden, false);

  username.value = " anna ";
  await button.click();

  const { body } = server.calls.findLast((call) => call.name.endsWith("/login/options"));
  assert.deepEqual(body, { username: "anna" });
});

test("shows the reason and allows another attempt after a failure", async () => {
  const { button, error, location } = await loadPage({
    "POST /auth/login_flow/flow-1": () =>
      jsonResponse({ type: "form", errors: { base: "invalid_auth" } }),
  });

  await button.click();

  assert.equal(error.hidden, false);
  assert.match(error.textContent, /^This passkey could not sign you in/);
  assert.equal(button.disabled, false);
  assert.equal(location.replaced, null);
});

test("blocks the sign-in when Core cannot enforce PKCE", async () => {
  const { button, error, server } = await loadPage({
    "GET /.well-known/oauth-authorization-server": () => jsonResponse({}),
  });

  assert.equal(button.disabled, true);
  assert.match(error.textContent, /^Home Assistant Core 2026\.10 or newer is required/);
  assert.equal(server.count("POST /auth/login_flow"), 0);
});
