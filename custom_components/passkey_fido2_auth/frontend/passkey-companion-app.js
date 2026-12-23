/* Passkeys for the Companion App, with the help of the system browser.
 *
 * The app shows Home Assistant in a web view that cannot use passkeys. Its sign-in page
 * therefore opens the browser and waits (askBrowser). There, the standalone sign-in page
 * asks for the passkey, leaves the answer on the server, and returns to the app, which
 * finishes the sign-in it started.
 */
(function () {
  const auth = window.haPasskeyAuth;
  if (window.haPasskeyApp || !auth) return;

  const APP_SIGN_IN_URL = "/api/passkey_fido2_auth/app_sign_in";
  const OPEN_CHROME_URL = "/api/passkey_fido2_auth/open_chrome";
  const LOGIN_PAGE_PATH = "/auth/passkey_fido2_auth";
  const PANEL_PATH = "/passkey-fido2-auth";
  const PROBE_IMAGE = "/static/icons/favicon-192x192.png";
  const PROBE_TIMEOUT_MS = 3_000;
  const POLL_INTERVAL_MS = 2_000;

  const ANDROID = "android";
  const APPLE = "apple";

  // Links that bring the app to the front and change nothing in it. Android's app needs
  // a known name and ignores an invitation without an address.
  const RETURN_LINKS = { [ANDROID]: "homeassistant://invite", [APPLE]: "homeassistant:/" };

  // The server will not change its mind about these.
  const FINAL_REFUSALS = ["app_sign_in_disabled", "app_sign_in_expired"];

  function getPlatform() {
    return /android/i.test(navigator.userAgent) ? ANDROID : APPLE;
  }

  // --- Opening the browser --------------------------------------------------------------

  /** Return an address that the app opens in the browser instead of following it itself.
   *
   * On its sign-in page, Android's app keeps its own server inside. A dot at the end makes
   * the host look like another one, although it means the same. The page in the browser
   * removes it again. Some servers, for example Caddy and Traefik, refuse such a host. They
   * send the app to Chrome instead, the only browser with a scheme of its own.
   */
  async function addressForBrowser(origin, task) {
    const address = new URL(LOGIN_PAGE_PATH, origin);
    address.hash = new URLSearchParams(task);
    if (getPlatform() !== ANDROID || address.hostname !== window.location.hostname) {
      return address.href;
    }
    const disguised = new URL(address);
    disguised.hostname += ".";
    if (await isReachable(disguised)) return disguised.href;
    const detour = new URL(OPEN_CHROME_URL, window.location.origin);
    detour.search = new URLSearchParams({ origin, ...task });
    return detour.href;
  }

  /** Try an image, because the page may not read anything else from another host. */
  function isReachable(address) {
    return new Promise((resolve) => {
      const image = new Image();
      image.addEventListener("load", () => resolve(true));
      image.addEventListener("error", () => resolve(false));
      image.src = new URL(PROBE_IMAGE, address).href;
      setTimeout(() => resolve(false), PROBE_TIMEOUT_MS);
    });
  }

  function openBrowser(address) {
    if (getPlatform() === ANDROID) {
      window.location.assign(address);
    } else {
      window.open(address, "_blank");
    }
  }

  /** Show the Passkeys panel in the browser. Android's signed-in app has a link for that. */
  function openPanelInBrowser() {
    const { protocol, host, origin } = window.location;
    openBrowser(
      getPlatform() === ANDROID
        ? `intent://${host}${PANEL_PATH}#Intent;scheme=${protocol.slice(0, -1)};end`
        : `${origin}${PANEL_PATH}`,
    );
  }

  // --- In the app: let the browser ask for the passkey ----------------------------------

  /** Wait for the next attempt. It is due at once when the user comes back or gives up. */
  function pause(signal) {
    return new Promise((resolve) => {
      const finish = () => {
        clearTimeout(timer);
        document.removeEventListener("visibilitychange", finish);
        signal.removeEventListener("abort", finish);
        resolve();
      };
      const timer = setTimeout(finish, POLL_INTERVAL_MS);
      document.addEventListener("visibilitychange", finish);
      signal.addEventListener("abort", finish);
    });
  }

  async function waitForAnswer({ sign_in_id: id, secret }, signal) {
    for (;;) {
      await pause(signal);
      if (signal.aborted) throw new DOMException("The sign-in was cancelled.", "AbortError");
      try {
        const { answer } = await auth.requestJson(`${APP_SIGN_IN_URL}/${id}`, {
          body: { secret },
        });
        if (answer) return answer;
      } catch (error) {
        // A phone often loses its connection for a moment while it switches programs.
        if (FINAL_REFUSALS.includes(error.message)) throw error;
      }
    }
  }

  /** Get the signed answer from the browser, like completePasskeyLogin() on this page. */
  async function askBrowser(onStatus, loginOptionsBody, signal) {
    const signIn = await auth.requestJson(APP_SIGN_IN_URL, { body: loginOptionsBody });
    const address = await addressForBrowser(signIn.origin, {
      app: getPlatform(),
      id: signIn.sign_in_id,
    });
    if (signal?.aborted) throw signal.reason;

    const waiting = new AbortController();
    const cancel = () => waiting.abort();
    const open = () => openBrowser(address);
    signal?.addEventListener("abort", cancel);
    onStatus("app_waiting", { app_open_browser: open, app_cancel: cancel });
    open();
    return waitForAnswer(signIn, waiting.signal);
  }

  // --- In the browser: answer for the app -------------------------------------------------

  /** Return the sign-in that the app opened this page for, if there is one. */
  function openedByApp() {
    const address = new URL(window.location.href);
    const task = new URLSearchParams(address.hash.slice(1));
    if (address.hostname.endsWith(".")) {
      address.hostname = address.hostname.slice(0, -1);
      window.location.replace(address.href);
      return { leaving: true };
    }
    if (!task.has("app")) return {};
    const url = `${APP_SIGN_IN_URL}/${encodeURIComponent(task.get("id"))}`;
    const link = RETURN_LINKS[task.get("app")] || RETURN_LINKS[APPLE];
    return {
      signIn: {
        link,
        loadOptions: async () =>
          auth.readLoginOptions(await auth.requestJson(url, { method: "GET" })),
        sendAnswer: (answer) => auth.requestJson(url, { method: "PUT", body: answer }),
        returnToApp: () => returnToApp(link),
      },
    };
  }

  function returnToApp(link) {
    // The browser only opens this page for the app, so it can go once the app is visible.
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) window.close();
    });
    window.location.assign(link);
  }

  window.haPasskeyApp = { askBrowser, openPanelInBrowser, openedByApp };
})();
