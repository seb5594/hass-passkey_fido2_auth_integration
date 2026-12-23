/** Passkeys on the sign-in page of Home Assistant itself. */
import assert from "node:assert/strict";
import test from "node:test";
import {
  ASSETS_URL,
  authorizationUrl,
  createElement,
  createPage,
  createServer,
  jsonResponse,
  settle,
} from "../tests_support/browser_page.mjs";

const SCRIPTS = [
  "passkey-messages.js",
  "passkey-auth-login.js",
  "passkey-companion-app.js",
  "passkey-auth-redirect.js",
];

function loadLoginPage(options = {}) {
  const page = createPage({ url: authorizationUrl(), ...options });
  page.run(...SCRIPTS);
  return page;
}

function pickProvider(page, type = "passkey_fido2_auth") {
  const event = {
    detail: { type },
    prevented: false,
    preventDefault() {
      this.prevented = true;
    },
    stopImmediatePropagation() {},
  };
  const [listener] = page.listeners["pick-auth-provider"];
  return { event, done: listener(event) };
}

// --- Sign-in with a passkey instead of a password ----------------------------------------

test("signs in after a click on the passkey provider", async () => {
  const page = loadLoginPage();
  const originalGet = page.navigator.credentials.get;
  page.navigator.credentials.get = (...args) => {
    const overlay = page.document.getElementById("ha-passkey-auth-overlay");
    assert.equal(overlay.attributes.role, "status");
    assert.equal(overlay.querySelector("img").src, `${ASSETS_URL}/logo.png`);
    return originalGet(...args);
  };

  const { event, done } = pickProvider(page);
  assert.equal(event.prevented, true);
  await done;

  const callback = new URL(page.location.replaced);
  assert.equal(callback.searchParams.get("code"), "auth-code");
  assert.equal(callback.searchParams.get("state"), "encoded-state+/=");
  assert.equal(page.document.getElementById("ha-passkey-auth-overlay"), null);
});

test("leaves other providers to Core", () => {
  const page = loadLoginPage();

  assert.equal(pickProvider(page, "homeassistant").event.prevented, false);
});

test("ignores a second click while the prompt is open", async () => {
  const page = loadLoginPage();
  await Promise.all([pickProvider(page).done, pickProvider(page).done]);

  assert.equal(page.server.count("POST /auth/login_flow"), 1);
});

for (const errorName of ["AbortError", "NotAllowedError"]) {
  test(`returns to the login form without a message after ${errorName}`, async () => {
    const page = loadLoginPage();
    page.navigator.credentials.get = async () => {
      throw new DOMException("cancelled", errorName);
    };

    await pickProvider(page).done;
    await settle();

    assert.equal(page.location.replaced, null);
    assert.equal(page.document.getElementById("ha-passkey-auth-overlay"), null);
    assert.equal(page.server.count("DELETE /auth/login_flow/flow-1"), 1);
  });
}

test("explains why a sign-in is not possible", async () => {
  const page = loadLoginPage({
    server: createServer({
      "POST /api/passkey_fido2_auth/login/options": () =>
        jsonResponse({ error: "no_credentials_registered" }, 404),
    }),
  });

  await pickProvider(page).done;

  const overlay = page.document.getElementById("ha-passkey-auth-overlay");
  assert.equal(overlay.attributes.role, "alertdialog");
  assert.match(overlay.querySelector("p").textContent, /^No passkeys are registered yet/);
  overlay.querySelector("button").click();
  assert.equal(page.document.getElementById("ha-passkey-auth-overlay"), null);
  assert.equal(page.location.replaced, null);
});

test("preloads the options only if Core offers the passkey provider", () => {
  const optionsRequests = (type) => {
    const picker = createElement("ha-pick-auth-provider", { authProviders: [{ type }] });
    const page = loadLoginPage({ elements: [createElement("ha-authorize", {}, picker)] });
    return page.server.count("POST /api/passkey_fido2_auth/login/options");
  };

  assert.equal(optionsRequests("passkey_fido2_auth"), 1);
  assert.equal(optionsRequests("homeassistant"), 0);
});

test("installs its listener once and only on Core's sign-in page", () => {
  const page = loadLoginPage();
  page.run("passkey-auth-redirect.js");
  assert.equal(page.listeners["pick-auth-provider"].length, 1);

  const otherPage = loadLoginPage({ url: "https://ha.example/auth/passkey_fido2_auth" });
  assert.equal(otherPage.listeners["pick-auth-provider"], undefined);
});

// --- Passkey as the second step of a password login -----------------------------------------

const MFA_STEP = {
  type: "form",
  step_id: "mfa",
  flow_id: "flow-1",
  description_placeholders: { mfa_module_id: "passkey_fido2_auth" },
};

/** The structure of the login form in current and in older Core releases. */
const CORE_GENERATIONS = {
  "current Core": { shadow: false, step: "step", form: "ha-auth-form", button: "ha-button" },
  "Core before 2023.8": { shadow: true, step: "_step", form: "ha-form", button: "mwc-button" },
};

function loadMfaPage(generation, { step = MFA_STEP, ...options } = {}) {
  const coreButton = createElement(generation.button);
  const form = createElement(generation.form);
  const flow = createElement("ha-auth-flow", {
    clientId: "https://ha.example/",
    redirectUri: "https://ha.example/?auth_callback=1&source=mobile",
    oauth2State: "encoded-state+/=",
    [generation.step]: step,
  });
  const authorize = createElement("ha-authorize");
  for (const element of [authorize, flow]) {
    if (generation.shadow) element.attachShadow();
  }
  const contentOf = (element) => element.shadowRoot || element;
  contentOf(flow).append(form, createElement("div", { className: "action" }, coreButton));
  contentOf(authorize).append(flow);

  const page = loadLoginPage({ elements: [authorize], ...options });
  const find = (id) => contentOf(flow).querySelector(`#${id}`);
  return {
    ...{ page, flow, form, coreButton },
    button: () => find("ha-passkey-mfa-action"),
    feedback: () => find("ha-passkey-mfa-feedback").textContent,
  };
}

for (const [name, generation] of Object.entries(CORE_GENERATIONS)) {
  test(`${name}: confirms a password login with a passkey`, async () => {
    const { page, form, coreButton, button } = loadMfaPage(generation);

    assert.equal(form.style.display, "none");
    assert.equal(coreButton.style.display, "none");
    assert.equal(button().localName, generation.button);
    assert.equal(button().textContent, "Continue with passkey");
    await button().click();

    // Naming the flow lets older keys answer that do not store passkeys.
    const options = page.server.bodyOf("POST /api/passkey_fido2_auth/login/options");
    assert.deepEqual(options, { flow_id: "flow-1" });
    const answer = page.server.bodyOf("POST /auth/login_flow/flow-1");
    assert.equal(answer.client_id, "https://ha.example/");
    const passkey = JSON.parse(answer.passkey_response);
    assert.equal(passkey.challenge_id, "challenge-1");
    assert.equal(passkey.assertion.id, "credential-id");
    const callback = new URL(page.location.replaced);
    assert.equal(callback.searchParams.get("code"), "auth-code");
    assert.equal(callback.searchParams.get("state"), "encoded-state+/=");
  });

  test(`${name}: lets the user try again after cancelling`, async () => {
    const { page, button } = loadMfaPage(generation);
    page.navigator.credentials.get = async () => {
      throw new DOMException("cancelled", "NotAllowedError");
    };

    await button().click();

    assert.ok(button());
    assert.equal(page.location.replaced, null);
    assert.equal(page.document.getElementById("ha-passkey-auth-overlay"), null);
  });

  test(`${name}: follows Core after a refused passkey`, async () => {
    let nextStep = { ...MFA_STEP, errors: { base: "invalid_code" } };
    const server = createServer({
      "POST /auth/login_flow/flow-1": () => jsonResponse(nextStep),
    });
    const { flow, form, coreButton, button, feedback } = loadMfaPage(generation, { server });

    await button().click();
    assert.equal(feedback(), "This passkey could not sign you in. Try again or use your password.");

    // After too many attempts Core starts again with the password.
    nextStep = { type: "abort", reason: "too_many_retry" };
    await button().click();
    assert.equal(flow[generation.step], nextStep);
    assert.equal(button(), null);
    assert.equal(form.style.display, "");
    assert.equal(coreButton.style.display, "");
  });

  test(`${name}: leaves other MFA methods to Core`, () => {
    const { form, button } = loadMfaPage(generation, {
      step: { ...MFA_STEP, description_placeholders: { mfa_module_id: "totp" } },
    });

    assert.equal(button(), null);
    assert.notEqual(form.style.display, "none");
  });
}
