/* Standalone passkey sign-in page. The Companion App opens it as well. */
(function () {
  const ASSETS_URL = document.currentScript.src.replace(/\/[^/]*$/, "");

  const auth = window.haPasskeyAuth;
  const messages = window.haPasskeyMessages;
  const { leaving, signIn: appSignIn } = window.haPasskeyApp.openedByApp();
  if (leaving) return;

  const button = document.getElementById("passkey-login");
  const backLink = document.getElementById("back-link");
  const status = document.getElementById("login-status");
  const error = document.getElementById("login-error");
  const usernameSection = document.getElementById("username-section");
  const usernameInput = document.getElementById("login-username");
  let texts = messages.ENGLISH;

  // --- Texts ------------------------------------------------------------------------------

  function setMessage(element, key) {
    element.dataset.message = key;
    element.textContent = texts[key];
  }

  function showStatus(key) {
    status.textContent = texts[key];
    error.hidden = true;
  }

  function showError(code) {
    error.textContent = texts[messages.LOGIN_ERRORS[code] || "login_error"];
    error.hidden = false;
    status.textContent = "";
  }

  async function translatePage() {
    const loaded = await messages.load(navigator.languages || [navigator.language], ASSETS_URL);
    texts = loaded.texts;
    document.documentElement.lang = loaded.locale;
    for (const element of document.querySelectorAll("[data-message]")) {
      element.textContent = texts[element.dataset.message];
    }
  }

  // --- Sign-in of this browser ---------------------------------------------------------------

  // Older security keys cannot be found without a username. Only the mode for external
  // keys supports them, so the field stays hidden otherwise.
  async function prepareSignIn() {
    try {
      const options = await auth.preloadPasskeyLoginOptions();
      usernameSection.hidden = !options.usernameLookup;
    } catch (_error) {
      // The click tries again and then explains the problem.
    }
  }

  async function checkPkceSupport() {
    try {
      await auth.ensureCorePkceSupport();
    } catch (reason) {
      if (reason.message !== "oauth_pkce_unsupported") return;
      button.disabled = true;
      showError(reason.message);
    }
  }

  async function signIn() {
    button.disabled = true;
    try {
      const username = usernameInput.value.trim();
      window.location.replace(await auth.signIn(showStatus, { username }));
    } catch (reason) {
      showError(reason?.message);
      button.disabled = false;
    }
  }

  // --- Sign-in of the app ------------------------------------------------------------------------

  function showAppSignIn() {
    setMessage(document.getElementById("page-title"), "app_title");
    setMessage(document.getElementById("page-intro"), "app_intro");
    setMessage(backLink, "app_return");
    backLink.href = appSignIn.link;
  }

  /** Load the request early, because browsers only ask for a passkey right after a click. */
  async function prepareAppSignIn() {
    button.disabled = true;
    try {
      if (!auth.isSupported("get")) throw new Error("login_unsupported");
      const options = await appSignIn.loadOptions();
      button.addEventListener("click", () => answerForApp(options));
      button.disabled = false;
    } catch (reason) {
      showError(reason.message);
    }
  }

  async function answerForApp(options) {
    button.disabled = true;
    try {
      await appSignIn.sendAnswer(await auth.completePasskeyLogin(options, showStatus));
    } catch (reason) {
      showError(reason?.message);
      button.disabled = false;
      return;
    }
    button.hidden = true;
    backLink.className = "button";
    showStatus("app_done");
    appSignIn.returnToApp();
  }

  // ------------------------------------------------------------------------------------------------

  if (appSignIn) {
    showAppSignIn();
    translatePage().then(prepareAppSignIn);
  } else {
    button.addEventListener("click", signIn);
    prepareSignIn();
    translatePage().then(checkPkceSupport);
  }
})();
