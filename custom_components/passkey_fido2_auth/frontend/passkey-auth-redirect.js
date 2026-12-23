/* Passkeys on Home Assistant's own sign-in page.
 *
 * Core renders the page and stays in charge of it. This script only steps in where a
 * passkey is needed: after a click on the passkey provider, and in the second step of a
 * password login.
 */
(function () {
  const DOMAIN = "passkey_fido2_auth";
  const ASSETS_URL = document.currentScript.src.replace(/\/[^/]*$/, "");
  const MFA_BUTTON_ID = "ha-passkey-mfa-action";
  const MFA_FEEDBACK_ID = "ha-passkey-mfa-feedback";
  const OVERLAY_ID = "ha-passkey-auth-overlay";

  const auth = window.haPasskeyAuth;
  const messages = window.haPasskeyMessages;
  if (window.__haPasskeyAuthRedirectLoaded || !auth) return;
  if (!/\/auth\/authorize\/?$/.test(window.location.pathname)) return;
  window.__haPasskeyAuthRedirectLoaded = true;

  let texts = messages.ENGLISH;
  let busy = false;

  // --- Progress and errors ----------------------------------------------------------------

  const OVERLAY_STYLE = `
    @keyframes ha-passkey-auth-spin { to { transform: rotate(360deg); } }
    #ha-passkey-auth-overlay {
      position: fixed;
      inset: 0;
      z-index: 2147483647;
      display: grid;
      place-items: center;
      box-sizing: border-box;
      padding: 24px;
      background: rgba(8, 10, 14, .48);
      -webkit-backdrop-filter: blur(9px);
      backdrop-filter: blur(9px);
      font: 500 1rem/1.5 Roboto, "Noto Sans", Arial, sans-serif;
    }
    #ha-passkey-auth-card {
      display: flex;
      width: min(100%, 520px);
      box-sizing: border-box;
      flex-direction: column;
      align-items: center;
      gap: 22px;
      padding: 32px 28px;
      border: 1px solid var(--divider-color, rgba(255,255,255,.14));
      border-radius: 28px;
      background: var(--card-background-color, rgb(28,30,34));
      color: var(--primary-text-color, #fff);
      box-shadow: 0 16px 56px rgba(0,0,0,.35);
      text-align: center;
    }
    #ha-passkey-auth-spinner {
      width: 104px;
      height: 104px;
      box-sizing: border-box;
      border: 3px solid rgba(3,169,244,.18);
      border-top-color: var(--primary-color, #03a9f4);
      border-right-color: var(--primary-color, #03a9f4);
      border-radius: 50%;
      animation: ha-passkey-auth-spin .9s linear infinite;
    }
    #ha-passkey-auth-logo {
      display: block;
      width: min(100%, 440px);
      height: auto;
      max-height: min(38vh, 220px);
      object-fit: contain;
    }
    #ha-passkey-auth-status { margin: 0; }
    #ha-passkey-auth-actions {
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      gap: 12px;
    }
    #ha-passkey-auth-card button {
      min-height: 44px;
      padding: 9px 20px;
      border: 0;
      border-radius: 22px;
      background: var(--primary-color, #03a9f4);
      color: var(--text-primary-color, #07151b);
      font: inherit;
      cursor: pointer;
    }
    @media (prefers-reduced-motion: reduce) {
      #ha-passkey-auth-spinner { animation: none; }
    }
  `;

  function createElement(tag, name, properties = {}) {
    return Object.assign(document.createElement(tag), {
      id: `ha-passkey-auth-${name}`,
      ...properties,
    });
  }

  function closeOverlay() {
    document.getElementById(OVERLAY_ID)?.remove();
  }

  function showOverlay(role, ...content) {
    closeOverlay();
    const card = createElement("div", "card");
    card.append(...content);
    const overlay = createElement("div", "overlay");
    overlay.setAttribute("role", role);
    overlay.append(createElement("style", "style", { textContent: OVERLAY_STYLE }), card);
    document.body.append(overlay);
  }

  function createButton(key, onClick) {
    const button = createElement("button", key, { textContent: texts[key] });
    button.addEventListener("click", onClick);
    return button;
  }

  /** Show the progress. `actions` name the text of a button and what it does. */
  function showStatus(key, actions = {}) {
    if (!document.getElementById("ha-passkey-auth-spinner")) {
      const spinner = createElement("div", "spinner");
      spinner.setAttribute("aria-hidden", "true");
      showOverlay(
        "status",
        spinner,
        createElement("img", "logo", { src: `${ASSETS_URL}/logo.png`, alt: "" }),
        createElement("p", "status"),
        createElement("div", "actions"),
      );
    }
    document.getElementById("ha-passkey-auth-status").textContent = texts[key];
    document
      .getElementById("ha-passkey-auth-actions")
      .replaceChildren(...Object.entries(actions).map((action) => createButton(...action)));
  }

  function showError(error) {
    closeOverlay();
    // Closing the browser prompt is a decision of the user, not a problem.
    if (["AbortError", "NotAllowedError"].includes(error?.name)) return;
    const close = createButton("login_back", closeOverlay);
    showOverlay(
      "alertdialog",
      createElement("p", "status", {
        textContent: texts[messages.LOGIN_ERRORS[error?.message] || "login_error"],
      }),
      close,
    );
    close.focus();
  }

  // --- Sign-in with a passkey instead of a password -----------------------------------------

  async function signIn() {
    if (busy) return;
    busy = true;
    try {
      window.location.replace(await auth.signIn(showStatus));
      closeOverlay();
    } catch (error) {
      showError(error);
    } finally {
      busy = false;
    }
  }

  document.addEventListener(
    "pick-auth-provider",
    (event) => {
      if (event.detail?.type !== DOMAIN) return undefined;
      // Core would open a text form now. The event is sent while the click is handled,
      // which allows opening the browser prompt.
      event.preventDefault();
      event.stopImmediatePropagation();
      return signIn();
    },
    true,
  );

  // --- Passkey as the second step of a password login -----------------------------------------

  // Older Core releases keep the form in shadow roots and name some parts differently.
  const contentOf = (element) => element?.shadowRoot || element;

  function findInLoginPage(selector) {
    return contentOf(document.querySelector("ha-authorize"))?.querySelector(selector);
  }

  function getStep(flow) {
    return flow.step || flow._step;
  }

  function setStep(flow, step) {
    flow["step" in flow ? "step" : "_step"] = step;
  }

  function needsPasskey(step) {
    return (
      step?.type === "form" &&
      step.step_id === "mfa" &&
      step.description_placeholders?.mfa_module_id === DOMAIN
    );
  }

  async function confirmLogin(flow) {
    if (busy) return;
    busy = true;
    const step = getStep(flow);
    try {
      const result = await auth.confirmLogin(step.flow_id, flow.clientId, showStatus);
      if (result.type === "create_entry") {
        const context = auth.getPageContext();
        window.location.replace(
          auth.buildCallbackUrl(
            flow.redirectUri || context.redirectUri,
            result.result,
            flow.oauth2State ?? context.state,
            flow._storeToken ?? context.storeToken,
          ),
        );
      } else {
        // Core counts the attempts and decides how to continue.
        setStep(flow, result);
      }
      closeOverlay();
    } catch (error) {
      showError(error);
    } finally {
      busy = false;
      updatePage();
    }
  }

  function createMfaElements(flow, coreButton) {
    const button = document.createElement(coreButton.localName);
    button.id = MFA_BUTTON_ID;
    button.setAttribute("raised", "");
    button.setAttribute("appearance", "filled");
    button.addEventListener("click", () => confirmLogin(flow));

    const feedback = document.createElement("p");
    feedback.id = MFA_FEEDBACK_ID;
    feedback.setAttribute("role", "alert");
    feedback.style.cssText = "margin:12px 0 0;color:var(--error-color,#db4437)";
    coreButton.after(button, feedback);
  }

  function setText(element, text) {
    // An unconditional change would wake up the observer again and again.
    if (element.textContent !== text) element.textContent = text;
  }

  /** Show a passkey button in place of Core's text field, or restore Core's form. */
  function updateMfaForm(flow) {
    const content = contentOf(flow);
    const form = content.querySelector("ha-auth-form, ha-form");
    const coreButton = content.querySelector(`.action > :not(#${MFA_BUTTON_ID})`);
    if (!form || !coreButton) return;

    const step = getStep(flow);
    const active = needsPasskey(step);
    form.style.display = active ? "none" : "";
    coreButton.style.display = active ? "none" : "";
    if (!active) {
      content.querySelector(`#${MFA_BUTTON_ID}`)?.remove();
      content.querySelector(`#${MFA_FEEDBACK_ID}`)?.remove();
      return;
    }

    if (!content.querySelector(`#${MFA_BUTTON_ID}`)) {
      createMfaElements(flow, coreButton);
      auth.preloadPasskeyLoginOptions({ flowId: step.flow_id }).catch(() => {});
    }
    const failed = Object.keys(step.errors || {}).length > 0;
    setText(content.querySelector(`#${MFA_BUTTON_ID}`), texts.login_action);
    setText(content.querySelector(`#${MFA_FEEDBACK_ID}`), failed ? texts.login_invalid : "");
  }

  // --- Following the page ------------------------------------------------------------------

  const observer = new MutationObserver(updatePage);
  let preloaded = false;

  function observe(element) {
    // Observing the same element again changes nothing.
    if (element) observer.observe(element, { childList: true, subtree: true });
  }

  function preloadForProviderClick() {
    const providers = findInLoginPage("ha-pick-auth-provider")?.authProviders || [];
    if (preloaded || !providers.some((provider) => provider.type === DOMAIN)) return;
    preloaded = true;
    auth.preloadPasskeyLoginOptions().catch(() => {});
    auth.ensureCorePkceSupport().catch(() => {});
  }

  function updatePage() {
    observe(document.querySelector("ha-authorize")?.shadowRoot);
    preloadForProviderClick();
    const flow = findInLoginPage("ha-auth-flow");
    if (flow) {
      observe(flow.shadowRoot);
      updateMfaForm(flow);
    }
  }

  async function translatePage() {
    const languages = navigator.languages || [navigator.language];
    ({ texts } = await messages.load(languages, ASSETS_URL));
    updatePage();
  }

  observe(document.documentElement);
  updatePage();
  translatePage();
})();
