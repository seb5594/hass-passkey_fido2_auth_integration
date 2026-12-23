/* Standalone passkey sign-in page. */
(function () {
  const ASSETS_URL = document.currentScript.src.replace(/\/[^/]*$/, "");
  const ERROR_TEXTS = {
    invalid_auth: "login_invalid",
    login_unsupported: "login_unsupported",
    no_credentials_registered: "login_no_credentials",
    oauth_pkce_unsupported: "login_pkce_required",
  };

  const auth = window.haPasskeyAuth;
  const button = document.getElementById("passkey-login");
  const status = document.getElementById("login-status");
  const error = document.getElementById("login-error");
  const usernameSection = document.getElementById("username-section");
  const usernameInput = document.getElementById("login-username");
  let texts = window.haPasskeyMessages.ENGLISH;

  function showStatus(key) {
    status.textContent = texts[key];
    error.hidden = true;
  }

  function showError(code) {
    error.textContent = texts[ERROR_TEXTS[code] || "login_error"];
    error.hidden = false;
    status.textContent = "";
  }

  async function translatePage() {
    const loaded = await window.haPasskeyMessages.load(
      navigator.languages || [navigator.language],
      ASSETS_URL,
    );
    texts = loaded.texts;
    document.documentElement.lang = loaded.locale;
    for (const element of document.querySelectorAll("[data-message]")) {
      element.textContent = texts[element.dataset.message];
    }
  }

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

  button.addEventListener("click", signIn);
  prepareSignIn();
  translatePage().then(checkPkceSupport);
})();
