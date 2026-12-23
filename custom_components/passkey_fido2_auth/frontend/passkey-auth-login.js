/* WebAuthn and sign-in helpers shared by all passkey pages.
 * Passkey support provided by seb5594 (https://github.com/seb5594)
 */
(function () {
  if (window.haPasskeyAuth) return;

  const DOMAIN = "passkey_fido2_auth";
  const API_BASE = `/api/${DOMAIN}`;
  const LOGIN_FLOW_URL = "/auth/login_flow";
  const LOGIN_OPTIONS_MAX_AGE_MS = 90_000;
  const noStatus = () => {};

  let cachedLoginOptions = null;
  let loginOptionsRequest = null;
  let pkceCheck = null;

  // --- Conversion between JSON and the binary fields of WebAuthn -----------------------

  function b64urlToBuffer(text) {
    const base64 = text.replace(/-/g, "+").replace(/_/g, "/");
    const binary = atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, "="));
    return Uint8Array.from(binary, (char) => char.charCodeAt(0)).buffer;
  }

  function bufferToB64url(buffer) {
    let binary = "";
    for (const byte of new Uint8Array(buffer)) binary += String.fromCharCode(byte);
    return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }

  function prepareCredentials(credentials) {
    return credentials.map((item) => ({ ...item, id: b64urlToBuffer(item.id) }));
  }

  function prepareGetOptions(publicKey) {
    const options = { ...publicKey, challenge: b64urlToBuffer(publicKey.challenge) };
    // Password managers offer their passkeys only if this field is missing.
    if (publicKey.allowCredentials) {
      options.allowCredentials = prepareCredentials(publicKey.allowCredentials);
    }
    return options;
  }

  function prepareCreateOptions(publicKey) {
    return {
      ...publicKey,
      challenge: b64urlToBuffer(publicKey.challenge),
      user: { ...publicKey.user, id: b64urlToBuffer(publicKey.user.id) },
      excludeCredentials: prepareCredentials(publicKey.excludeCredentials || []),
    };
  }

  function serializeCredential(credential, response) {
    return {
      id: credential.id,
      rawId: bufferToB64url(credential.rawId),
      type: credential.type,
      authenticatorAttachment: credential.authenticatorAttachment || null,
      response: {
        clientDataJSON: bufferToB64url(credential.response.clientDataJSON),
        ...response,
      },
    };
  }

  function serializeAssertion(credential) {
    const { authenticatorData, signature, userHandle } = credential.response;
    return serializeCredential(credential, {
      authenticatorData: bufferToB64url(authenticatorData),
      signature: bufferToB64url(signature),
      userHandle: userHandle ? bufferToB64url(userHandle) : null,
    });
  }

  function serializeAttestation(credential) {
    const { response } = credential;
    const { credProps } = credential.getClientExtensionResults?.() || {};
    return {
      ...serializeCredential(credential, {
        attestationObject: bufferToB64url(response.attestationObject),
        transports: response.getTransports?.() || [],
      }),
      clientExtensionResults: credProps ? { credProps } : {},
    };
  }

  // --- Requests -------------------------------------------------------------------------

  /** Send JSON and return the JSON answer; a refusal becomes an Error with its code. */
  async function requestJson(url, { body, send = fetch, ...init } = {}) {
    const response = await send(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      ...init,
      body: body && JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || "request_failed");
    return data;
  }

  function isSupported(method) {
    return Boolean(
      window.isSecureContext &&
        window.PublicKeyCredential &&
        typeof navigator.credentials?.[method] === "function",
    );
  }

  /** Ask for a passkey; a security key is reached without a detour.
   *
   * Password managers replace the functions of `navigator.credentials` with their own
   * dialog, which cannot use a security key. The browser's functions stay available on
   * the prototype.
   */
  function askAuthenticator(method, request) {
    const { hints = [] } = request.publicKey;
    const builtIn = window.CredentialsContainer?.prototype[method];
    const ask =
      hints.includes("security-key") && builtIn ? builtIn : navigator.credentials[method];
    return ask.call(navigator.credentials, request);
  }

  // --- OAuth parameters of the sign-in page ----------------------------------------------

  /** The Companion App waits for an address of its own instead of a web page. */
  function isCompanionApp({ redirectUri }) {
    return /^homeassistant[a-z-]*:/i.test(redirectUri);
  }

  /** Whether passkeys work here, or in the browser that the app can open. */
  function canSignIn() {
    return isSupported("get") || isCompanionApp(getPageContext());
  }

  function getAuthorizationContext(search, origin) {
    const params = new URLSearchParams(search);
    const defaultClientId = `${origin}/`;
    const clientId = params.get("client_id") || defaultClientId;
    const requestedStoreToken = params.get("storeToken");
    const hasOAuthParameters = [
      "client_id",
      "redirect_uri",
      "state",
      "code_challenge",
      "code_challenge_method",
      "response_type",
    ].some((key) => params.has(key));

    return {
      clientId,
      redirectUri: params.get("redirect_uri") || `${origin}/?auth_callback=1`,
      state:
        params.get("state") ||
        (hasOAuthParameters ? null : btoa(JSON.stringify({ hassUrl: origin, clientId }))),
      codeChallenge: params.get("code_challenge") || undefined,
      codeChallengeMethod: params.get("code_challenge_method") || undefined,
      responseType: params.get("response_type") || undefined,
      storeToken:
        requestedStoreToken === null
          ? clientId === defaultClientId
          : requestedStoreToken === "true",
    };
  }

  function getPageContext() {
    return getAuthorizationContext(window.location.search, window.location.origin);
  }

  function buildLoginFlowRequest(context, providerType) {
    if (context.responseType && context.responseType !== "code") {
      throw new Error("unsupported_response_type");
    }
    // A state protects web pages. The app catches the answer itself and sends none.
    if (!context.state && !isCompanionApp(context)) throw new Error("oauth_state_missing");

    // Older Core releases refuse a response_type here. The authorization code is the
    // default anyway, so the field is checked above and then left out.
    const request = {
      client_id: context.clientId,
      redirect_uri: context.redirectUri,
      handler: [providerType, null],
    };
    if (context.codeChallenge || context.codeChallengeMethod) {
      if (
        !/^[A-Za-z0-9_-]{43}$/.test(context.codeChallenge || "") ||
        context.codeChallengeMethod !== "S256"
      ) {
        throw new Error("invalid_pkce_parameters");
      }
      request.code_challenge = context.codeChallenge;
      request.code_challenge_method = context.codeChallengeMethod;
    }
    return request;
  }

  function buildCallbackUrl(redirectUri, authCode, state, storeToken) {
    const target = new URL(redirectUri);
    target.searchParams.set("code", authCode);
    if (state !== null && state !== undefined) target.searchParams.set("state", state);
    if (storeToken) {
      target.searchParams.set("storeToken", "true");
    } else {
      target.searchParams.delete("storeToken");
    }
    return target.toString();
  }

  /** Refuse to continue if the client asked for PKCE and Core would ignore it. */
  function ensureCorePkceSupport(context = getPageContext()) {
    if (!context.codeChallenge && !context.codeChallengeMethod) return Promise.resolve();
    if (!pkceCheck) {
      pkceCheck = requestJson("/.well-known/oauth-authorization-server", { method: "GET" })
        .then((metadata) => {
          const methods = metadata.code_challenge_methods_supported;
          return Array.isArray(methods) && methods.includes("S256");
        })
        .catch((error) => {
          pkceCheck = null;
          throw error;
        });
    }
    return pkceCheck.then((supported) => {
      if (!supported) throw new Error("oauth_pkce_unsupported");
    });
  }

  // --- Asking an authenticator for a passkey ----------------------------------------------

  // A scope names one account: `username` from the sign-in page, or `flowId` of a Core
  // login flow that waits for the second factor. Without a scope, every passkey that is
  // stored together with its username can answer.
  function loginOptionsBody({ username, flowId }) {
    return {
      ...(username && { username }),
      ...(flowId && { flow_id: flowId }),
    };
  }

  function readLoginOptions(data) {
    return {
      challengeId: data.challenge_id,
      publicKey: data.publicKey,
      usernameLookup: data.username_lookup === true,
    };
  }

  function isFresh(entry, key) {
    return entry?.key === key && Date.now() - entry.createdAt < LOGIN_OPTIONS_MAX_AGE_MS;
  }

  async function preloadPasskeyLoginOptions(scope = {}) {
    if (!isSupported("get")) throw new Error("login_unsupported");
    const body = loginOptionsBody(scope);
    const key = JSON.stringify(body);
    if (isFresh(cachedLoginOptions, key)) return cachedLoginOptions.value;
    if (loginOptionsRequest?.key === key) return loginOptionsRequest.promise;

    const promise = requestJson(`${API_BASE}/login/options`, { body })
      .then((data) => {
        const value = readLoginOptions(data);
        cachedLoginOptions = { key, value, createdAt: Date.now() };
        return value;
      })
      .finally(() => {
        if (loginOptionsRequest?.promise === promise) loginOptionsRequest = null;
      });
    loginOptionsRequest = { key, promise };
    return promise;
  }

  /** Return preloaded options once, because a challenge is valid for one answer only. */
  function takePreloadedPasskeyLoginOptions(scope = {}) {
    if (!isFresh(cachedLoginOptions, JSON.stringify(loginOptionsBody(scope)))) return null;
    const { value } = cachedLoginOptions;
    cachedLoginOptions = null;
    return value;
  }

  async function loadPasskeyLoginOptions(onStatus = noStatus, scope = {}) {
    onStatus("login_starting");
    const options = await preloadPasskeyLoginOptions(scope);
    if (cachedLoginOptions?.value === options) cachedLoginOptions = null;
    return options;
  }

  async function completePasskeyLogin(options, onStatus = noStatus, signal = undefined) {
    onStatus("login_touch");
    const credential = await askAuthenticator("get", {
      publicKey: prepareGetOptions(options.publicKey),
      ...(signal && { signal }),
    });
    if (!credential) throw new Error("no_credential");
    return {
      challenge_id: options.challengeId,
      assertion: JSON.stringify(serializeAssertion(credential)),
    };
  }

  /** Let the user pick a passkey and return the signed answer for the server. */
  async function triggerPasskeyLogin(onStatus = noStatus, scope = {}, signal = undefined) {
    if (!isSupported("get")) {
      return window.haPasskeyApp.askBrowser(onStatus, loginOptionsBody(scope), signal);
    }
    // Browsers only open their prompt while a click is fresh. Preloaded options avoid
    // waiting for the network in between.
    const options =
      takePreloadedPasskeyLoginOptions(scope) ||
      (await loadPasskeyLoginOptions(onStatus, scope));
    return completePasskeyLogin(options, onStatus, signal);
  }

  // --- Home Assistant's login flow ---------------------------------------------------------

  async function createLoginFlow(context) {
    const flow = await requestJson(LOGIN_FLOW_URL, {
      body: buildLoginFlowRequest(context, DOMAIN),
    });
    if (!flow.flow_id) throw new Error("login_flow_failed");
    return flow.flow_id;
  }

  function submitLoginFlow(flowId, answer) {
    return requestJson(`${LOGIN_FLOW_URL}/${encodeURIComponent(flowId)}`, { body: answer });
  }

  function deleteLoginFlow(flowId) {
    // Core forgets unfinished flows on its own, so a failure does not matter.
    fetch(`${LOGIN_FLOW_URL}/${encodeURIComponent(flowId)}`, {
      method: "DELETE",
      credentials: "same-origin",
    }).catch(() => {});
  }

  /** Sign in with a passkey and return the address that finishes the login. */
  async function signIn(onStatus = noStatus, scope = {}) {
    onStatus("login_starting");
    if (!canSignIn()) throw new Error("login_unsupported");

    const context = getPageContext();
    const prompt = typeof AbortController === "function" ? new AbortController() : null;
    // The flow is created while the browser prompt is already open.
    const flow = ensureCorePkceSupport(context).then(() => createLoginFlow(context));
    let flowError = null;
    flow.catch((error) => {
      flowError = error;
      prompt?.abort();
    });

    try {
      const answer = await triggerPasskeyLogin(onStatus, scope, prompt?.signal);
      const flowId = await flow;
      onStatus("login_submitting");
      const result = await submitLoginFlow(flowId, {
        ...answer,
        client_id: context.clientId,
      });
      if (result.type !== "create_entry" || !result.result) {
        throw new Error(result.errors?.base || "invalid_auth");
      }
      return buildCallbackUrl(
        context.redirectUri,
        result.result,
        context.state,
        context.storeToken,
      );
    } catch (error) {
      flow.then(deleteLoginFlow, () => {});
      throw flowError || error;
    }
  }

  /** Answer the second step of a password login and return Core's next step. */
  async function confirmLogin(flowId, clientId, onStatus = noStatus) {
    if (!canSignIn()) throw new Error("login_unsupported");
    // Naming the flow lets older keys answer that do not store passkeys.
    const answer = await triggerPasskeyLogin(onStatus, { flowId });
    onStatus("login_submitting");
    return submitLoginFlow(flowId, {
      client_id: clientId,
      passkey_response: JSON.stringify({
        challenge_id: answer.challenge_id,
        assertion: JSON.parse(answer.assertion),
      }),
    });
  }

  // --- Registration ------------------------------------------------------------------------

  /** Send an authenticated request; the frontend renews an expired token by itself. */
  function requestAsUser(hass, path, init = {}) {
    if (!hass?.fetchWithAuth) return Promise.reject(new Error("session_error"));
    return requestJson(`${API_BASE}${path}`, {
      ...init,
      send: (url, options) => hass.fetchWithAuth(url, options),
    });
  }

  /** Create a passkey for the signed-in user and return its public details.
   *
   * Without a `label` the server names the passkey after its provider. The
   * `fallbackLabels` are used for unknown providers, by authenticator attachment.
   */
  async function registerPasskey(
    hass,
    { label = "", fallbackLabels = {}, securityKey = false, discoverable = true } = {},
    onStatus = noStatus,
  ) {
    const options = await requestAsUser(hass, "/register/options", {
      body: { security_key: securityKey, discoverable },
    });
    onStatus("waiting");
    const credential = await askAuthenticator("create", {
      publicKey: prepareCreateOptions(options.publicKey),
    });
    if (!credential) throw new Error("no_credential");
    const result = await requestAsUser(hass, "/register/verify", {
      body: {
        challenge_id: options.challenge_id,
        credential: serializeAttestation(credential),
        label,
        fallback_label: fallbackLabels[credential.authenticatorAttachment],
      },
    });
    return result.credential;
  }

  function registerNewPasskey(label = "") {
    return registerPasskey(document.querySelector("home-assistant")?.hass, { label });
  }

  // Also available to custom cards and dialogs.
  window.haPasskeyAuth = {
    buildCallbackUrl,
    buildLoginFlowRequest,
    completePasskeyLogin,
    confirmLogin,
    ensureCorePkceSupport,
    getAuthorizationContext,
    getPageContext,
    isSupported,
    loadPasskeyLoginOptions,
    preloadPasskeyLoginOptions,
    readLoginOptions,
    registerNewPasskey,
    registerPasskey,
    requestAsUser,
    requestJson,
    signIn,
    takePreloadedPasskeyLoginOptions,
    triggerPasskeyLogin,
  };
})();
