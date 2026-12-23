/* Panel to add, rename, and remove passkeys. */
import "./passkey-messages.js";
import "./passkey-auth-login.js";
import "./passkey-companion-app.js";

const ASSETS_URL = new URL(".", import.meta.url).href.replace(/\/$/, "");
const { haPasskeyApp: app, haPasskeyAuth: auth, haPasskeyMessages: messages } = window;

const MAX_LABEL_LENGTH = 80;

const TARGET_AUTO = "auto";
const TARGET_KEY = "key";
const TARGET_OLD_KEY = "old_key";

const REGISTRATION_ERRORS = {
  // Names of browser errors
  AbortError: "cancelled",
  InvalidStateError: "already_registered",
  NotAllowedError: "cancelled",
  SecurityError: "rp_mismatch",
  // Codes of the server
  already_registered: "already_registered",
  challenge_expired: "cancelled",
  external_key_required: "external_key_required",
  session_error: "session_error",
};

const STYLE = `
  :host { display:block; color:var(--primary-text-color); }
  * { box-sizing:border-box; }
  main { max-width:760px; margin:0 auto; padding:24px 16px 40px; }
  h1 { margin:0 0 8px; font-size:var(--ha-font-size-3xl, 2rem); font-weight:400; }
  h2 { margin:0; font-size:1.2rem; font-weight:500; }
  h3 { margin:0 0 8px; font-size:1rem; }
  p { line-height:1.5; }
  .intro { margin:0 0 24px; color:var(--secondary-text-color); }
  .panel-heading { display:flex; align-items:flex-start; gap:8px; margin-bottom:8px; }
  ha-menu-button { flex:0 0 auto; margin:4px 0 0 -12px; }
  .heading-copy { min-width:0; flex:1; }
  .section-heading { display:flex; align-items:center; justify-content:space-between; gap:12px; }
  .card { margin:0 0 20px; padding:20px; border:1px solid var(--divider-color,#444); border-radius:var(--ha-card-border-radius,12px); background:var(--ha-card-background,var(--card-background-color,#1c1c1c)); box-shadow:var(--ha-card-box-shadow,none); }
  .fields { display:grid; gap:16px; margin-top:18px; }
  label { display:block; font-size:.9rem; font-weight:500; }
  input, select { display:block; width:100%; min-height:46px; margin-top:7px; padding:10px 12px; border:1px solid var(--input-idle-line-color,var(--divider-color,#777)); border-radius:8px; background:var(--card-background-color,transparent); color:var(--primary-text-color); font:inherit; }
  input:focus, select:focus { outline:2px solid var(--primary-color,#03a9f4); outline-offset:1px; }
  button { min-height:44px; padding:9px 16px; border:0; border-radius:8px; font:inherit; font-weight:600; cursor:pointer; }
  button:focus-visible { outline:2px solid var(--primary-color,#03a9f4); outline-offset:2px; }
  button:disabled { opacity:.55; cursor:default; }
  .primary { background:var(--primary-color,#03a9f4); color:var(--text-primary-color,#fff); }
  .secondary { color:var(--primary-text-color); background:var(--secondary-background-color,var(--card-background-color,#333)); }
  .danger { color:var(--text-primary-color,#fff); background:var(--error-color,#db4437); }
  .status { margin-top:16px; padding:12px 14px; border-radius:8px; line-height:1.45; }
  .status + button { margin-top:16px; }
  .status.info { background:var(--secondary-background-color,#333); }
  .status.success { background:rgba(67,160,71,.18); }
  .status.warning { background:rgba(255,166,0,.18); }
  .status.error { background:rgba(219,68,55,.18); }
  .hint, .muted { color:var(--secondary-text-color); font-size:.9rem; }
  .hint { margin:14px 0 0; }
  .empty { margin-top:18px; padding:16px; border-radius:8px; background:var(--secondary-background-color,rgba(127,127,127,.12)); }
  .empty p { margin:0; color:var(--secondary-text-color); }
  ul { list-style:none; padding:0; margin:14px 0 0; }
  .credential { display:flex; align-items:flex-start; justify-content:space-between; flex-wrap:wrap; gap:12px 16px; padding:16px 0; border-top:1px solid var(--divider-color,#444); }
  .credential-info { min-width:0; flex:1 1 260px; overflow-wrap:anywhere; }
  .meta { margin:5px 0 0; color:var(--secondary-text-color); font-size:.82rem; line-height:1.5; }
  .actions { display:flex; justify-content:flex-end; flex-wrap:wrap; gap:8px; }
  .editor { flex:1 1 100%; padding:14px; border-radius:8px; background:var(--secondary-background-color,#333); font-size:.9rem; }
  .editor .secondary { background:var(--card-background-color,#444); }
  .editor .actions { margin-top:12px; }
  .footer { margin-top:20px; padding:18px 0 4px; text-align:center; font-size:.8rem; line-height:1.6; color:var(--secondary-text-color); }
  .footer-actions, .footer-attribution { display:flex; flex-wrap:wrap; justify-content:center; gap:8px 12px; }
  .footer-attribution { margin-top:10px; }
  .footer a { color:inherit; text-decoration:none; }
  .footer a:hover, .footer a:focus-visible { text-decoration:underline; }
  .footer .footer-button { display:inline-flex; align-items:center; justify-content:center; min-height:36px; padding:6px 12px; border:1px solid currentColor; border-radius:999px; }
  @media(max-width:560px) { main { padding:16px 12px 28px; } .card { padding:16px; } .fields > button { width:100%; } }
`;

const FOOTER = `
  <footer class="footer" aria-label="Application information">
    <div class="footer-actions">
      <a class="footer-button" href="https://github.com/seb5594/Home-Assistant-Hub" target="_blank" rel="noopener noreferrer">Take a look at my other Home Assistant Projects!</a>
      <a class="footer-button" href="https://PayPal.me/seb5594" target="_blank" rel="noopener noreferrer">☕ Support my work 🍺</a>
    </div>
    <div class="footer-attribution">
      <a href="https://github.com/seb5594/hass-passkey_fido2_auth_integration" target="_blank" rel="noopener noreferrer">Application developed by seb5594 (Sebastian Schmidt)</a>
      <a href="https://github.com/seb5594" target="_blank" rel="noopener noreferrer">Made with ❤️‍🔥 in Germany 🇩🇪</a>
    </div>
  </footer>
`;

/** Marks text that `html` already made safe. */
class Markup extends String {}

function toMarkup(value) {
  if (value instanceof Markup) return value;
  if (Array.isArray(value)) return value.map(toMarkup).join("");
  if (value === null || value === undefined || value === false) return "";
  return String(value).replace(/[&<>"']/g, (char) => `&#${char.charCodeAt(0)};`);
}

/** Template tag that escapes every value except nested templates. */
function html(strings, ...values) {
  return new Markup(String.raw({ raw: strings }, ...values.map(toMarkup)));
}

class PasskeyManagerPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <main>
        <header class="panel-heading">
          <ha-menu-button></ha-menu-button>
          <div class="heading-copy"></div>
        </header>
        <section class="card" id="register" aria-labelledby="register-heading"></section>
        <section class="card" id="registered" aria-labelledby="registered-heading"></section>
        ${FOOTER}
      </main>
    `;
    this._menuButton = this.shadowRoot.querySelector("ha-menu-button");
    this.shadowRoot.addEventListener("submit", (event) => this._handleSubmit(event));
    this.shadowRoot.addEventListener("click", (event) => this._handleClick(event));

    this._texts = messages.ENGLISH;
    this._language = undefined;
    this._userId = undefined;
    this._credentials = [];
    this._externalKeysOnly = false;
    this._loading = true;
    this._busy = false;
    // Messages of the two cards: { kind, key } or nothing
    this._registerStatus = null;
    this._listStatus = null;
    // The passkey that is being renamed or removed: { id, action } or nothing
    this._editing = null;
  }

  // --- Properties set by Home Assistant ----------------------------------------------------

  set hass(hass) {
    this._hass = hass;
    this._menuButton.hass = hass;
    if (hass.language !== this._language) this._translate(hass.language);
    if (hass.user?.id !== this._userId) {
      this._userId = hass.user?.id;
      this._credentials = [];
      this._loadCredentials();
    }
  }

  set narrow(narrow) {
    this._menuButton.narrow = narrow;
  }

  async _translate(language) {
    this._language = language;
    const { texts } = await messages.load([language, ...(navigator.languages || [])], ASSETS_URL);
    if (language !== this._language) return;
    this._texts = texts;
    this._renderHeading();
    this._renderRegistration();
    this._renderCredentials();
  }

  // --- Actions ------------------------------------------------------------------------------

  async _loadCredentials() {
    this._loading = true;
    this._listStatus = null;
    this._editing = null;
    this._renderCredentials();
    try {
      const result = await auth.requestAsUser(this._hass, "/credentials", { method: "GET" });
      this._credentials = result.credentials;
      this._externalKeysOnly = result.external_keys_only;
    } catch (_error) {
      this._listStatus = { kind: "error", key: "load_error" };
    }
    this._loading = false;
    this._renderRegistration();
    this._renderCredentials();
  }

  /** Run one change at a time and keep the buttons disabled meanwhile. */
  async _runExclusively(action) {
    if (this._busy) return;
    this._busy = true;
    try {
      await action();
    } finally {
      this._busy = false;
      this._renderRegistration();
      this._renderCredentials();
    }
  }

  async _registerPasskey(label, target) {
    const showStatus = (key) => {
      this._registerStatus = { kind: "info", key };
      this._renderRegistration();
    };
    showStatus("starting");
    this._renderCredentials();
    try {
      const credential = await auth.registerPasskey(
        this._hass,
        {
          label,
          fallbackLabels: {
            platform: this._texts.this_device,
            "cross-platform": this._texts.security_key,
          },
          securityKey: target !== TARGET_AUTO,
          discoverable: target !== TARGET_OLD_KEY,
        },
        showStatus,
      );
      this._credentials = [...this._credentials, credential];
      const wrongTarget = target !== TARGET_AUTO && credential.storage === "password_manager";
      this._registerStatus = wrongTarget
        ? { kind: "warning", key: "wrong_target" }
        : { kind: "success", key: "success" };
      this.shadowRoot.querySelector("#passkey-label").value = "";
    } catch (error) {
      const key = REGISTRATION_ERRORS[error?.name] || REGISTRATION_ERRORS[error?.message];
      this._registerStatus = { kind: "error", key: key || "register_error" };
    }
  }

  async _renamePasskey(credential, label) {
    this._listStatus = null;
    try {
      const result = await auth.requestAsUser(this._hass, "/credentials", {
        method: "PATCH",
        body: {
          credential_id: credential.credential_id,
          label,
          fallback_label: this._describeStorage(credential) || this._texts.this_device,
        },
      });
      this._credentials = this._credentials.map((item) =>
        item === credential ? result.credential : item,
      );
      this._editing = null;
    } catch (_error) {
      this._listStatus = { kind: "error", key: "rename_error" };
    }
  }

  async _removePasskey(credential) {
    this._listStatus = { kind: "info", key: "removing" };
    this._renderCredentials();
    try {
      await auth.requestAsUser(this._hass, "/credentials", {
        method: "DELETE",
        body: { credential_id: credential.credential_id },
      });
      this._credentials = this._credentials.filter((item) => item !== credential);
      this._listStatus = { kind: "success", key: "delete_success" };
    } catch (error) {
      const neededForMfa = error.message === "last_passkey_required_for_mfa";
      this._listStatus = {
        kind: "error",
        key: neededForMfa ? "remove_mfa_error" : "delete_error",
      };
    }
    this._editing = null;
  }

  // --- Events ---------------------------------------------------------------------------------

  _handleSubmit(event) {
    event.preventDefault();
    const { label, target } = event.target.elements;
    if (event.target.id === "register-form") {
      this._runExclusively(() => this._registerPasskey(label.value, target.value));
      return;
    }
    const credential = this._findCredential(this._editing?.id);
    if (credential) this._runExclusively(() => this._renamePasskey(credential, label.value));
  }

  _handleClick(event) {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    const { action, id } = button.dataset;
    if (action === "refresh") {
      this._loadCredentials();
    } else if (action === "open-browser") {
      app.openPanelInBrowser();
    } else if (action === "confirm-remove") {
      const credential = this._findCredential(id);
      if (credential) this._runExclusively(() => this._removePasskey(credential));
    } else {
      this._editing = action === "close" ? null : { id, action };
      this._listStatus = null;
      this._renderCredentials();
      this.shadowRoot.querySelector(".editor input, .editor button")?.focus();
    }
  }

  _findCredential(id) {
    return this._credentials.find((item) => item.credential_id === id);
  }

  // --- Rendering --------------------------------------------------------------------------------

  _render(selector, content) {
    this.shadowRoot.querySelector(selector).innerHTML = content;
  }

  _renderHeading() {
    this._render(
      ".heading-copy",
      html`<h1>${this._texts.title}</h1>
        <p class="intro">${this._texts.intro}</p>`,
    );
  }

  _renderStatus(status) {
    if (!status) return "";
    const role = status.kind === "error" ? "alert" : "status";
    return html`<div class="status ${status.kind}" role="${role}">${this._texts[status.key]}</div>`;
  }

  _renderRegistration() {
    const t = this._texts;
    const form = this.shadowRoot.querySelector("#register-form");
    const label = form?.elements.label.value || "";
    const targets = this._externalKeysOnly
      ? [TARGET_KEY, TARGET_OLD_KEY]
      : [TARGET_AUTO, TARGET_KEY];
    const selected = form?.elements.target.value;
    const supported = auth.isSupported("create");
    const disabled = this._busy || !supported ? "disabled" : "";
    // Only the Companion App has restrictions that depend on the device.
    const embedded =
      window.externalApp || window.externalAppV2 || window.webkit?.messageHandlers?.getExternalAuth;
    const needsBrowser = embedded && !supported && window.isSecureContext;

    this._render(
      "#register",
      html`<h2 id="register-heading">${t.add_passkey}</h2>
        <form id="register-form" class="fields">
          <label>
            ${t.target_label}
            <select name="target" ${disabled}>
              ${targets.map(
                (target) =>
                  html`<option value="${target}" ${target === selected && "selected"}>
                    ${t[`target_${target}`]}
                  </option>`,
              )}
            </select>
          </label>
          <label>
            ${t.device_label}
            <input
              id="passkey-label"
              name="label"
              maxlength="${MAX_LABEL_LENGTH}"
              autocomplete="off"
              placeholder="${t.label_placeholder}"
              value="${label}"
              ${disabled}
            />
          </label>
          <button class="primary" type="submit" ${disabled}>${t.add_passkey}</button>
        </form>
        ${this._renderStatus(
          supported
            ? this._registerStatus
            : { kind: "error", key: window.isSecureContext ? "unsupported" : "secure_context" },
        )}
        ${needsBrowser &&
        html`<button class="primary" type="button" data-action="open-browser">
          ${t.app_open_browser}
        </button>`}
        ${embedded && supported && html`<p class="hint">${t.webview_note}</p>`}`,
    );
  }

  _renderCredentials() {
    const t = this._texts;
    let content;
    if (this._loading) {
      content = html`<p class="muted">${t.loading}</p>`;
    } else if (this._credentials.length) {
      content = html`<ul>
        ${this._credentials.map((item) => this._renderCredential(item))}
      </ul>`;
    } else if (!this._listStatus || this._listStatus.kind !== "error") {
      content = html`<div class="empty">
        <h3>${t.empty_title}</h3>
        <p>${t.empty_text}</p>
      </div>`;
    }
    const disabled = this._loading || this._busy ? "disabled" : "";
    this._render(
      "#registered",
      html`<div class="section-heading">
          <h2 id="registered-heading">${t.registered_title}</h2>
          <button class="secondary" type="button" data-action="refresh" ${disabled}>
            ${t.refresh}
          </button>
        </div>
        ${this._renderStatus(this._listStatus)} ${content}`,
    );
  }

  _renderCredential(credential) {
    const t = this._texts;
    const details = [
      this._describeStorage(credential),
      credential.synced && t.synced,
      `${t.created}: ${this._formatDate(credential.created_at)}`,
      credential.last_used_at && `${t.last_used}: ${this._formatDate(credential.last_used_at)}`,
    ];
    const notOnKey = credential.storage === "security_key" && credential.discoverable === false;
    return html`<li class="credential">
      <div class="credential-info">
        <strong>${credential.label}</strong>
        <p class="meta">${details.filter(Boolean).join(" · ")}</p>
        ${notOnKey && html`<p class="meta">${t.not_discoverable}</p>`}
      </div>
      ${this._renderEditor(credential)}
    </li>`;
  }

  _renderEditor(credential) {
    const t = this._texts;
    const id = credential.credential_id;
    const disabled = this._busy ? "disabled" : "";
    const action = this._editing?.id === id ? this._editing.action : "";
    if (action === "rename") {
      return html`<form class="editor">
        <label>
          ${t.device_label}
          <input
            name="label"
            maxlength="${MAX_LABEL_LENGTH}"
            autocomplete="off"
            placeholder="${t.label_placeholder}"
            value="${credential.label}"
            ${disabled}
          />
        </label>
        <div class="actions">
          <button class="secondary" type="button" data-action="close" ${disabled}>
            ${t.cancel}
          </button>
          <button class="primary" type="submit" ${disabled}>${t.save}</button>
        </div>
      </form>`;
    }
    if (action === "remove") {
      return html`<div class="editor">
        ${t.confirm_remove}
        <div class="actions">
          <button class="secondary" type="button" data-action="close" ${disabled}>
            ${t.cancel}
          </button>
          <button
            class="danger"
            type="button"
            data-action="confirm-remove"
            data-id="${id}"
            ${disabled}
          >
            ${t.confirm}
          </button>
        </div>
      </div>`;
    }
    return html`<div class="actions">
      <button class="secondary" type="button" data-action="rename" data-id="${id}" ${disabled}>
        ${t.rename}
      </button>
      <button class="secondary" type="button" data-action="remove" data-id="${id}" ${disabled}>
        ${t.remove}
      </button>
    </div>`;
  }

  /** Name the place of a passkey, unless nothing certain is known about it. */
  _describeStorage(credential) {
    if (credential.provider) return credential.provider;
    if (credential.storage === "security_key") return this._texts.security_key;
    if (credential.storage === "phone") return this._texts.phone;
    return "";
  }

  _formatDate(value) {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "—";
    return date.toLocaleString(this._language, { dateStyle: "medium", timeStyle: "short" });
  }
}

if (!customElements.get("ha-passkey-fido2-auth-panel")) {
  customElements.define("ha-passkey-fido2-auth-panel", PasskeyManagerPanel);
}
