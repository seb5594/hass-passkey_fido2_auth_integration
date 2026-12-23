/** The panel to add, rename, and remove passkeys. */
import assert from "node:assert/strict";
import test from "node:test";
import {
  ANDROID_APP,
  ASSETS_URL,
  createAssertion,
  createPage,
  jsonResponse,
  readScript,
  settle,
} from "../tests_support/browser_page.mjs";

const PASSKEY = {
  credential_id: "passkey-1",
  label: "Bitwarden",
  provider: "Bitwarden",
  storage: "password_manager",
  discoverable: true,
  synced: true,
  created_at: "2026-01-02T03:04:05+00:00",
  last_used_at: null,
};

/** Keeps the HTML of every section instead of building elements from it. */
class FakeShadowRoot {
  sections = {};
  listeners = {};

  querySelector(selector) {
    return (this.sections[selector] ||= {
      innerHTML: "",
      elements: { label: { value: "" }, target: { value: "" } },
      focus() {},
    });
  }

  addEventListener(type, listener) {
    this.listeners[type] = listener;
  }
}

class FakeHTMLElement {
  attachShadow() {
    this.shadowRoot = new FakeShadowRoot();
  }
}

async function openPanel({
  credentials = [PASSKEY],
  externalKeysOnly = false,
  api = {},
  inApp = false,
  ...options
} = {}) {
  let Panel;
  const page = createPage({
    ...options,
    globals: {
      HTMLElement: FakeHTMLElement,
      customElements: {
        get: () => undefined,
        define: (_name, definition) => {
          Panel = definition;
        },
      },
    },
  });
  if (inApp) {
    page.window.externalApp = {};
    delete page.window.PublicKeyCredential;
  }
  page.run("passkey-messages.js", "passkey-auth-login.js", "passkey-companion-app.js");
  page.evaluate(
    readScript("passkey-manager-panel.js")
      .replace(/^import .*$/gm, "")
      .replace("import.meta.url", JSON.stringify(`${ASSETS_URL}/passkey-manager-panel.js`)),
  );

  const requests = [];
  const hass = {
    language: "en",
    user: { id: "user-1" },
    async fetchWithAuth(url, { method, body }) {
      const name = `${method} ${url.replace("/api/passkey_fido2_auth", "")}`;
      requests.push({ name, body: body && JSON.parse(body) });
      if (api[name]) return api[name]();
      return jsonResponse({ credentials, external_keys_only: externalKeysOnly });
    },
  };
  const panel = new Panel();
  panel.hass = hass;
  await settle();

  const { sections, listeners } = panel.shadowRoot;
  return {
    ...{ page, panel, requests },
    list: () => String(sections["#registered"].innerHTML),
    registration: () => String(sections["#register"].innerHTML),
    async click(action, id) {
      listeners.click({ target: { closest: () => ({ dataset: { action, id } }) } });
      await settle();
    },
    async submit(id, values) {
      const elements = Object.fromEntries(
        Object.entries(values).map(([name, value]) => [name, { value }]),
      );
      listeners.submit({ preventDefault() {}, target: { id, elements } });
      await settle();
    },
  };
}

function answerRegistration(page, credential) {
  page.navigator.credentials.create = async () => ({
    ...createAssertion(),
    response: { ...createAssertion().response, attestationObject: new ArrayBuffer(1) },
  });
  return {
    "POST /register/options": () =>
      jsonResponse({
        challenge_id: "challenge-1",
        publicKey: { challenge: "AQID", user: { id: "AQID" } },
      }),
    "POST /register/verify": () => jsonResponse({ credential }),
  };
}

test("shows where each passkey is stored", async () => {
  const credentials = [
    PASSKEY,
    {
      ...PASSKEY,
      credential_id: "passkey-2",
      label: "My key",
      provider: null,
      storage: "security_key",
      synced: false,
      discoverable: false,
    },
  ];
  const { list } = await openPanel({ credentials });

  assert.match(list(), /Bitwarden · Synced across your devices · Added:/);
  assert.match(list(), /Security key · Added:/);
  assert.equal(list().match(/apps such as Yubico Authenticator/g).length, 1);
});

test("never treats a name as HTML", async () => {
  const label = `<img src=x onerror="alert('1')">`;
  const { click, list } = await openPanel({ credentials: [{ ...PASSKEY, label }] });
  await click("rename", PASSKEY.credential_id);

  assert.equal(list().includes("<img"), false);
  assert.equal(list().includes('onerror="'), false);
  assert.ok(list().includes("&#60;img src=x onerror=&#34;alert(&#39;1&#39;)&#34;&#62;"));
});

test("renames a passkey and keeps the list up to date", async () => {
  const api = {
    "PATCH /credentials": () =>
      jsonResponse({ credential: { ...PASSKEY, label: "Family vault" } }),
  };
  const { click, list, requests, submit } = await openPanel({ api });

  await click("rename", PASSKEY.credential_id);
  await submit("", { label: "Family vault" });

  assert.deepEqual(requests.at(-1).body, {
    credential_id: PASSKEY.credential_id,
    label: "Family vault",
    fallback_label: "Bitwarden",
  });
  assert.match(list(), /<strong>Family vault<\/strong>/);
  assert.equal(list().includes('class="editor"'), false);
});

test("explains why the last passkey cannot be removed", async () => {
  const api = {
    "DELETE /credentials": () =>
      jsonResponse({ error: "last_passkey_required_for_mfa" }, 409),
  };
  const { click, list } = await openPanel({ api });

  await click("remove", PASSKEY.credential_id);
  await click("confirm-remove", PASSKEY.credential_id);

  assert.match(list(), /role="alert">You cannot remove your last passkey/);
  assert.match(list(), /<strong>Bitwarden<\/strong>/);
});

test("removes a passkey after a confirmation", async () => {
  const api = { "DELETE /credentials": () => jsonResponse({ success: true }) };
  const { click, list, requests } = await openPanel({ api });

  await click("remove", PASSKEY.credential_id);
  assert.equal(requests.some(({ name }) => name.startsWith("DELETE")), false);
  await click("confirm-remove", PASSKEY.credential_id);

  assert.match(list(), /Passkey removed\./);
  assert.match(list(), /No passkeys registered/);
});

test("warns if a password manager took a passkey meant for a security key", async () => {
  const api = {};
  const { page, registration, requests, submit } = await openPanel({ credentials: [], api });
  Object.assign(api, answerRegistration(page, PASSKEY));

  await submit("register-form", { label: "", target: "key" });

  assert.deepEqual(requests[1].body, { security_key: true, discoverable: true });
  assert.match(registration(), /class="status warning"/);
  assert.match(registration(), /Saved in a password manager, not on your security key/);
});

test("offers only security keys if the administrator requires them", async () => {
  const { registration } = await openPanel({ externalKeysOnly: true });

  assert.deepEqual(registration().match(/<option value="\w+"/g), [
    '<option value="key"',
    '<option value="old_key"',
  ]);
});

test("shows the reason of a failed registration", async () => {
  const api = {
    "POST /register/options": () => jsonResponse({ error: "external_key_required" }, 400),
  };
  const { registration, submit } = await openPanel({ api });

  await submit("register-form", { label: "", target: "auto" });

  assert.match(registration(), /role="alert">Only security keys are accepted here/);
});

test("reports a lost connection instead of an empty list", async () => {
  const api = { "GET /credentials": () => jsonResponse({}, 500) };
  const { list } = await openPanel({ api });

  assert.match(list(), /Could not load your passkeys/);
  assert.equal(list().includes("No passkeys registered"), false);
});

test("leads from the app to the panel in the browser", async () => {
  const { click, page, registration } = await openPanel({ inApp: true, userAgent: ANDROID_APP });
  assert.match(registration(), /does not provide WebAuthn passkeys here/);

  await click("open-browser");

  assert.equal(
    page.location.assigned,
    "intent://ha.example/passkey-fido2-auth#Intent;scheme=https;end",
  );
});

test("offers the browser only inside the app", async () => {
  const { registration } = await openPanel();

  assert.equal(registration().includes("open-browser"), false);
});
