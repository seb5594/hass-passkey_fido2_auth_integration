/* Texts of all passkey pages in the language of the visitor.
 *
 * English is built in, so there is always something to show. Every other language is a
 * small file of its own and is only loaded when somebody needs it.
 */
(function () {
  if (window.haPasskeyMessages) return;

  const ENGLISH = {
    title: "Passkeys",
    intro:
      "Add a passkey for this Home Assistant account. When asked where to save it, choose Bitwarden, your device's passkey manager, or a security key.",
    device_label: "Name this passkey",
    this_device: "This device",
    label_placeholder: "Detected automatically if left empty",
    target_label: "Where to save the passkey",
    target_auto: "Choose in the browser (password manager, phone, or this device)",
    target_key: "Security key, for example a YubiKey",
    target_old_key: "Older security key without its own storage",
    rename: "Rename",
    save: "Save name",
    rename_error: "Could not save the name. Please try again.",
    security_key: "Security key",
    phone: "Phone or tablet",
    synced: "Synced across your devices",
    not_discoverable:
      "Not stored on the security key itself: apps such as Yubico Authenticator do not show this passkey.",
    wrong_target:
      "Saved in a password manager, not on your security key. To use the key instead, remove this entry, add it again, and choose the hardware key option when the password manager opens.",
    external_key_required:
      "Only security keys are accepted here. If a password manager opens, choose its option for a hardware key.",
    add_passkey: "Add a passkey",
    registered_title: "Your passkeys",
    empty_title: "No passkeys registered",
    empty_text:
      "Add a passkey here. You can still sign in with your Home Assistant password at any time.",
    loading: "Loading your passkeys…",
    refresh: "Refresh list",
    starting: "Preparing secure registration…",
    removing: "Removing passkey…",
    waiting: "Follow the prompt from your device or security key.",
    success: "Passkey added. You can now use it for this account.",
    load_error: "Could not load your passkeys. Check your connection and try again.",
    register_error: "Could not add this passkey. Please try again.",
    cancelled: "Registration was cancelled or timed out. Start again when you are ready.",
    already_registered: "This passkey is already registered to this account.",
    rp_mismatch:
      "The passkey could not be used for this address. Check the integration’s domain and origin settings.",
    secure_context: "Passkey registration requires a secure HTTPS connection.",
    unsupported:
      "This app or browser does not provide WebAuthn passkeys here. Open Home Assistant in an up-to-date system browser such as Chrome or Safari, then return to this page.",
    webview_note:
      "Passkey support inside an embedded app window depends on the Companion App and device operating system.",
    created: "Added",
    last_used: "Last used",
    remove: "Remove",
    confirm_remove: "Remove this passkey? It will no longer work for this account.",
    confirm: "Remove passkey",
    cancel: "Keep it",
    delete_success: "Passkey removed.",
    delete_error: "Could not remove this passkey. Refresh the list and try again.",
    remove_mfa_error:
      "You cannot remove your last passkey while your account needs one as a second factor. Add another passkey first, or disable passkey MFA in your profile.",
    session_error: "Your Home Assistant session is not ready. Sign in again and reopen this page.",
    login_title: "Sign in with a passkey",
    login_intro:
      "Use a passkey from Bitwarden, this device, or your registered security key. Choose Bitwarden in the browser or system prompt.",
    login_action: "Continue with passkey",
    login_username_label: "Username (only needed for older security keys)",
    login_back: "Back to Home Assistant",
    login_starting: "Preparing passkey sign-in…",
    login_touch: "Follow the prompt from your device or security key.",
    login_submitting: "Checking your passkey…",
    login_invalid: "This passkey could not sign you in. Try again or use your password.",
    login_error: "Passkey sign-in could not be completed. Try again or use your password.",
    login_no_credentials:
      "No passkeys are registered yet. Sign in with your password first and add one from the Passkeys panel.",
    login_unsupported:
      "This browser does not support passkey sign-in here. Try a current browser over HTTPS.",
    login_pkce_required:
      "Home Assistant Core 2026.10 or newer is required for secure passkey sign-in from the standard login. Update Core or open /auth/passkey_fido2_auth directly.",
    app_waiting: "Continue in your browser. This page carries on by itself when you come back.",
    app_open_browser: "Open the browser",
    app_cancel: "Cancel",
    app_title: "Sign in to the app",
    app_intro:
      "Only continue if you just started this sign-in yourself, in the Home Assistant app on this device. Whoever started it gets access to your account.",
    app_done: "Done. You can go back to the app now.",
    app_return: "Back to the app",
    app_sign_in_expired:
      "This sign-in has expired or was already used. Go back to the app and start again.",
    app_other_network:
      "The app and this browser use different connections. Turn off VPN and iCloud Private Relay or connect both to the same network. Then start again in the app.",
    app_network_unknown:
      "Home Assistant cannot see the address of your device. An administrator has to set up the reverse proxy so that it passes on the addresses of visitors.",
    app_sign_in_disabled:
      "The app cannot use passkeys on its own. An administrator can allow it to use the browser in the options of the passkey integration. Until then, please sign in with your password.",
  };

  // What to say about the refusals of the server and the scripts during a sign-in
  const LOGIN_ERRORS = {
    app_network_unknown: "app_network_unknown",
    app_other_network: "app_other_network",
    app_sign_in_disabled: "app_sign_in_disabled",
    app_sign_in_expired: "app_sign_in_expired",
    invalid_auth: "login_invalid",
    login_unsupported: "login_unsupported",
    no_credentials_registered: "login_no_credentials",
    oauth_pkce_unsupported: "login_pkce_required",
  };

  const LOCALES = `
    af ar bg bn bs ca cs cy da de el eo es es-419 et eu fa fi fr fy ga gl gsw he hi hr hu hy
    id is it ja ka ko lb lt lv mk ml ms nb nl nn pl pt pt-BR ro ru sk sl sq sr sr-Latn sv ta
    te th tr uk ur vi zh-Hans zh-Hant
  `.trim().split(/\s+/);

  // Browsers name these languages by country, Home Assistant by script.
  const ALIASES = {
    no: "nb",
    zh: "zh-Hans",
    "zh-hk": "zh-Hant",
    "zh-mo": "zh-Hant",
    "zh-tw": "zh-Hant",
  };

  function findLocale(language) {
    const wanted = String(language).replace(/_/g, "-").toLowerCase();
    const parts = wanted.split("-");
    // "zh-Hant-TW" is tried as "zh-hant-tw", "zh-hant", and "zh".
    for (let length = parts.length; length > 0; length -= 1) {
      const name = parts.slice(0, length).join("-");
      if (name === "en") return "en";
      const locale = ALIASES[name] || LOCALES.find((item) => item.toLowerCase() === name);
      if (locale) return locale;
    }
    return null;
  }

  /** Return the first of the preferred languages that is available. */
  function matchLocale(languages) {
    for (const language of languages) {
      const locale = language && findLocale(language);
      if (locale) return locale;
    }
    return "en";
  }

  async function loadTexts(locale, assetsUrl) {
    if (locale === "en") return {};
    try {
      const response = await fetch(`${assetsUrl}/locales/${locale}.json`, {
        credentials: "same-origin",
      });
      return response.ok ? await response.json() : {};
    } catch (_error) {
      return {};
    }
  }

  /** Load the texts for the preferred languages; missing ones stay English. */
  async function load(languages, assetsUrl) {
    const locale = matchLocale(languages);
    return { locale, texts: { ...ENGLISH, ...(await loadTexts(locale, assetsUrl)) } };
  }

  window.haPasskeyMessages = { ENGLISH, LOCALES, LOGIN_ERRORS, load, matchLocale };
})();
