<!-- header:begin (generated from project metadata) -->
<h1 align="center">
  <img src="https://raw.githubusercontent.com/seb5594/hass-passkey_fido2_auth_integration/main/custom_components/passkey_fido2_auth/brand/logo.png" alt="Passkey / FIDO2 / WebAuthn Auth Provider" width="324" height="160">
  <br>
  Passkey / FIDO2 / WebAuthn Auth Provider
</h1>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=seb5594&amp;repository=hass-passkey_fido2_auth_integration&amp;category=integration"><img src="https://img.shields.io/static/v1?label=HACS%20%C2%B7%20Marketplace&amp;message=Add%20integration&amp;color=41BDF5&amp;logo=homeassistantcommunitystore&amp;logoColor=white&amp;style=for-the-badge" alt="HACS · Marketplace" height="28"></a>
  <a href="https://github.com/seb5594/hass-passkey_fido2_auth_integration/actions/workflows/compat.yml"><img src="https://img.shields.io/static/v1?label=home%20assistant&amp;message=%E2%89%A5%200.104.3&amp;color=1877A5&amp;style=for-the-badge" alt="home assistant" height="28"></a><br>
  <a href="https://github.com/seb5594/hass-passkey_fido2_auth_integration/releases/tag/2026.12.23.1"><img src="https://img.shields.io/static/v1?label=integration%20version&amp;message=2026.12.23.1&amp;color=1877A5&amp;style=for-the-badge" alt="integration version" height="28"></a>
  <a href="https://github.com/seb5594/hass-passkey_fido2_auth_integration/releases"><img src="https://img.shields.io/github/downloads/seb5594/hass-passkey_fido2_auth_integration/2026.12.23.1/total?label=downloads&amp;color=1877A5&amp;style=for-the-badge" alt="downloads" height="28"></a><br>
  <a href="https://github.com/seb5594/hass-passkey_fido2_auth_integration/stargazers"><img src="https://img.shields.io/github/stars/seb5594/hass-passkey_fido2_auth_integration?label=stars&amp;style=flat" alt="stars" height="20"></a>
  <a href="https://github.com/seb5594/hass-passkey_fido2_auth_integration/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/seb5594/hass-passkey_fido2_auth_integration/ci.yml?branch=main&amp;label=checks&amp;style=flat" alt="checks" height="20"></a>
  <img src="https://img.shields.io/static/v1?label=tests&amp;message=286%20passed&amp;color=2F855A&amp;style=flat" alt="tests" height="20">
  <a href="https://github.com/seb5594/hass-passkey_fido2_auth_integration/issues"><img src="https://img.shields.io/github/issues/seb5594/hass-passkey_fido2_auth_integration?label=issues&amp;style=flat" alt="issues" height="20"></a><br>
  <a href="https://paypal.me/seb5594"><img src="https://img.shields.io/static/v1?label=Support&amp;message=PayPal&amp;color=0070BA&amp;logo=paypal&amp;logoColor=white&amp;style=for-the-badge" alt="PayPal" height="24"></a>
  <a href="https://buymeacoffee.com/seb5594"><img src="https://raw.githubusercontent.com/seb5594/Home-Assistant-Apps/473dc258f963096745aac327df54950eb9b59066/.github/assets/support-beer.svg" alt="Buy me a beer" height="24"></a><br>
  <a href="https://github.com/seb5594/hass-passkey_fido2_auth_integration#license"><img src="https://img.shields.io/github/license/seb5594/hass-passkey_fido2_auth_integration?label=license&amp;style=flat" alt="license" height="20"></a>
</p>
<!-- header:end -->

> **Stable release: `2026.12.23.1`**

Passwordless Home Assistant sign-in with WebAuthn passkeys and FIDO2 security keys. The integration adds a native Home Assistant authentication provider and keeps the built-in username and password provider available as a fallback.

> Passkey support provided by [seb5594](https://github.com/seb5594).

**Documentation:** [Deutsch](README.de.md) · [English](README.md)

The integration's setup flow, services, passkey management, and passkey sign-in text are translated for all 65 language codes currently listed by Home Assistant Core. Newly added translations are machine-generated and may need native-speaker review.

## Features

- Native Home Assistant `AuthProvider` with a passkey login flow.
- Works with platform passkeys (such as Face ID, Touch ID, Android, and Windows Hello) and security keys that support WebAuthn, including YubiKeys over USB or NFC.
- Works with passkeys saved in Bitwarden and other password managers, and tells you where each passkey ended up: in Bitwarden, on a YubiKey, on your phone, or on this device.
- Works in the Companion App with the help of your browser, which asks for the passkey and returns to the app.
- Names a new passkey automatically after its provider or model. You can rename it at any time.
- Offers an admin selector for all passkeys or external security keys only. New setups ask for a PIN or biometrics, so a security key that someone finds is worthless without it.
- Preserves Home Assistant's normal username and password login.
- Stores registered credentials in Home Assistant's `.storage` directory and supports listing and revoking them through integration services.
- Uses one-time, short-lived challenges and verifies WebAuthn responses on the Home Assistant server.

## Requirements

- Home Assistant in the version shown in the badge above, or newer. The compatibility workflow tests the last release of every month; the integration passes back to January 2020 (Core 0.104.3).
- Apps that sign in with S256 PKCE through the dedicated passkey page need Home Assistant Core **2026.10.0 or newer**.
- A browser with WebAuthn support.
- A secure browser context: use HTTPS with a trusted certificate. `http://localhost` is allowed for local development by browsers, but plain HTTP on a LAN address is not a secure WebAuthn context.
- The RP ID must be the hostname used to open Home Assistant. Each allowed origin must include its scheme and, when non-default, port; separate multiple origins with commas.

## Install with HACS

1. In Home Assistant, open **HACS → Integrations → ⋮ → Custom repositories**.
2. Add [`seb5594/hass-passkey_fido2_auth_integration`](https://github.com/seb5594/hass-passkey_fido2_auth_integration) and select **Integration**.
3. Install **Passkey / FIDO2 / WebAuthn Auth Provider** and restart Home Assistant.
4. Open **Settings → Devices & services → Add integration** and select **Passkey / WebAuthn Auth Provider**.
5. Set the **Relying Party ID** to the host name (for example `ha.example.com`), the **Allowed origins** to the exact browser origin (for example `https://ha.example.com`), and choose whether a PIN or biometric verification is required.

For a manual install, copy `custom_components/passkey_fido2_auth` into the Home Assistant `custom_components` directory, restart Home Assistant, and add the integration from **Devices & services**.

## Choose supported passkey types

Open the integration's **Options** to choose **All passkeys and security keys** or **External security keys only**. All passkeys is the default. It requires discoverable credentials during registration and uses a discoverable sign-in request so browsers and operating systems can offer Bitwarden and other passkey providers. Register a separate passkey with Bitwarden for this Home Assistant domain; a YubiKey credential cannot be used by Bitwarden unless it was registered there.

The external-key option asks the browser for cross-platform authenticators and rejects responses reported as platform authenticators. Older non-discoverable security keys remain usable in this mode: the sign-in page then shows an optional **Username** field, and only the credential IDs of that one account are sent to the browser. Passkey MFA after a password login uses the account of that login automatically. A phone selected through a QR handoff may also count as cross-platform, and the browser-reported type is not cryptographic hardware attestation. Browser and operating-system settings still control which providers appear in the WebAuthn dialog.

## FIDO2.0 and FIDO2.1 compatibility

FIDO2 combines the WebAuthn API with CTAP, the protocol between a browser or platform and an authenticator. This integration is a WebAuthn relying party: it creates registration and sign-in options and verifies the cryptographic responses on the server. The browser or operating system communicates with the key over its available interface. The integration does not implement CTAP transport over USB/NFC/BLE or CTAP authenticator management, and it cannot inspect the negotiated CTAP version. [FIDO Alliance: FIDO2 and CTAP](https://fidoalliance.org/specifications/)

The integration uses standard WebAuthn ceremonies that authenticators exposing CTAP2.0 and CTAP2.1 can support. It does not request CTAP2.1-specific management features. The only WebAuthn extension it asks for is `credProps`, which reports whether the key stored the passkey itself. Whether a particular key works depends on the shared WebAuthn capabilities of the browser, operating system, and authenticator. This is a compatibility target, not FIDO certification.

The default **All passkeys and security keys** mode requires a discoverable/resident credential so sign-in can start without choosing a username first. If an older CTAP2.0 key cannot store discoverable credentials, switch the integration to **External security keys only**, choose **Older security key without its own storage** in the panel, and enter your username on the passkey sign-in page. Only the credential IDs of that account are offered, so non-discoverable keys can answer without exposing other users' keys. If a key has neither a PIN nor a fingerprint reader, turn off **Require PIN or biometrics** in the options; a touch is then enough.

## Register a passkey

Sign in to Home Assistant in a browser and open **Passkeys** from the sidebar. Choose where the passkey should be saved, then tap **Add a passkey**. The integration recognizes the password manager, phone, or security key that answered and uses it as the name. If you prefer your own name, type it before you add the passkey, or tap **Rename** later. Bitwarden documents its supported platforms and setup in [Autofill Passkeys](https://bitwarden.com/help/storing-passkeys/).

In the Companion App, the panel shows the button **Open the browser** instead, because the app cannot create passkeys.

### Why a passkey does not show up in Yubico Authenticator

The panel shows where a passkey is stored. If it says **Bitwarden** although you wanted to use your YubiKey, the browser extension answered first. Remove the entry, choose **Security key, for example a YubiKey**, and add the passkey again. The panel then asks for the key directly, without the dialog of the password manager. It warns you if a password manager saved the passkey anyway.

Yubico Authenticator lists only passkeys that are stored on the key itself. This needs firmware 5.2.3 or newer and a FIDO2 PIN. An **older security key without its own storage** still works for signing in, but no app can list its passkeys.

### Manage passkeys

The **Passkeys** panel shows only passkeys for the currently signed-in Home Assistant user. You can remove a key from the same screen. Home Assistant does not provide a public integration API for passkey management inside **Profile → Security**, so passkeys are managed through this panel; the optional MFA method appears separately in the native security settings.

The Passkeys panel and passkey login page include complete messages for all 65 locale codes currently listed by Home Assistant Core. Newly added translations were machine-generated and should be reviewed by native speakers. The newest texts are still in English in the Thai version.

The integration serves Digital Asset Links at `/.well-known/assetlinks.json` for the official Android Companion signing certificates. The Companion App must also enable WebAuthn in its embedded WebView; releases that do not support this [use your browser](#sign-in-to-the-companion-app). WebView passkeys require the RP domain to serve this file directly over HTTPS.

## Sign in with a passkey

Core serves `/auth/authorize` from its own static template and does not load normal integration frontend modules there. The integration adds a small, route-local bridge. When you select Passkey, it starts WebAuthn directly from that click and keeps OAuth and PKCE parameters intact, so the extra login-page click is normally unnecessary. If the browser activation expires, the request fails, or the Core hook is unavailable, the dedicated passkey page below remains the fallback. The hook uses Core's private aiohttp route handler, so a future Core change could disable the automatic start without affecting the direct page.

### English Home Assistant Core example

These screenshots show the standard Home Assistant login page and the loading view that appears after selecting the passkey provider. The second image is shown while the browser is waiting for the device or security-key WebAuthn prompt.

![English Home Assistant Core login page with the Passkey / YubiKey provider](docs/screenshots/01-home-assistant-login.png)

*Home Assistant login page in English, with the regular password sign-in and the passkey provider.*

![Passkey sign-in loading view with the integration logo and spinner](docs/screenshots/02-passkey-login-prompt.png)

*The passkey loading view shown after selecting the provider.*

If the redirect is unavailable, open the dedicated passkey page directly:

`https://<your-home-assistant-host>/auth/passkey_fido2_auth`

Save that URL as a bookmark on each device. The page keeps its explicit **Continue with passkey** button and hands a successful result back to Home Assistant's normal sign-in flow. The Home Assistant password provider remains available at the regular sign-in page.

If an app starts the normal OAuth flow at `/auth/authorize?…`, replace only `/auth/authorize` with `/auth/passkey_fido2_auth` and keep the entire query string. The passkey page preserves `client_id`, `redirect_uri`, `state`, and PKCE parameters, then returns to the original callback after authentication.

WebAuthn requires a secure context. If your browser reports WebAuthn as unavailable, open the same URL in an up-to-date browser such as Chrome or Safari.

### Sign in to the Companion App

The apps for Android and iOS show Home Assistant in a web view that cannot use passkeys. The integration can ask your browser instead. To allow this, turn on **Let the Companion App sign in with passkeys through the browser** in the integration's **Options**. It is off by default.

1. Select the passkey provider on the sign-in page of the app. The app opens your browser.
2. Tap **Continue with passkey** and use your passkey.
3. The browser returns to the app, which is now signed in. Safari first asks whether it may open the app.

Whoever starts such a sign-in gets access to the account that confirms it. Somebody could therefore start a sign-in on their own phone and send you the link. This is why an administrator has to turn the option on, and why the app and the browser have to reach Home Assistant from the same network. If the app uses a local address at home, the browser may still use the public one. Only confirm a sign-in that you started yourself.

If it does not work:

- **The app and the browser use different connections:** Turn off VPN and iCloud Private Relay, or connect both to the same Wi-Fi.
- **Home Assistant cannot see the address of your device:** Home Assistant only sees your reverse proxy or tunnel. Let the proxy pass on `X-Forwarded-For`, and set `use_x_forwarded_for` and `trusted_proxies` for the [`http` integration](https://www.home-assistant.io/integrations/http/#reverse-proxies).
- **Android opens Chrome instead of your default browser, or nothing at all:** Android's app keeps links to its own server inside. The integration therefore adds a dot to the host name (`ha.example.com.`), which means the same address. Home Assistant itself and nginx accept this. Apache, Caddy, HAProxy, and Traefik refuse it. Behind these, the integration opens Chrome directly, so Chrome has to be installed.

## Use a passkey as a second factor (MFA)

To require a passkey in addition to the password, enable Passkey / WebAuthn as an MFA method for Home Assistant's built-in password provider. The compatibility workflow runs the MFA setup, the password login, and the passkey button on `/auth/authorize` against genuine Core releases.

1. Sign in with your username and password, then register at least one passkey in the **Passkeys** sidebar panel.
2. Open **Profile → Security → Multi-factor authentication**.
3. Enable **Passkey / WebAuthn**. Home Assistant checks that your account already has a registered passkey.
4. Sign out and sign in again. After the password step, Home Assistant's MFA flow prompts for the passkey. If you enabled multiple MFA methods, choose **Passkey / WebAuthn**.

The passkey prompt starts on Home Assistant's authorization page. Cancelling leaves the same login flow open so you can retry or choose another enabled MFA method. The separate passwordless **Passkey** provider remains available as well.

**Core integration detail:** Core has no public registration API for MFA modules of custom integrations. This integration registers its module in Core's existing manager and adds the WebAuthn button to `/auth/authorize`. Both rely on private Core internals, which is why the compatibility workflow checks them against every monthly release. See Core's [`mfa_modules`](https://github.com/home-assistant/core/blob/2021.11.5/homeassistant/auth/mfa_modules/__init__.py) and [`login_flow`](https://github.com/home-assistant/core/blob/2026.12.0/homeassistant/components/auth/login_flow.py) implementations.

**Dependencies:** The only requirement is Yubico's [`fido2`](https://github.com/Yubico/python-fido2) library, which verifies registrations and sign-ins. Core installs the newest version that fits its own pinned `cryptography` package, from 1.1 on the oldest releases to 2.x on current ones. Version 1.2.0 is excluded because it does not work with older `cryptography` releases.

The native MFA selector and setup dialog use Home Assistant Core's `auth` translation namespace. Core currently exposes no public way for custom MFA modules to contribute strings to that namespace, so this Core-owned view is not included in the integration's 65-language catalog.

Disable Passkey MFA for every user in **Profile → Security** before removing or reloading the integration. Changed options apply immediately and need no reload. While MFA is active, the integration also prevents removal of that user's last registered passkey. Keep another MFA method, such as TOTP, and an active recovery session in case a passkey is lost.

## Services

| Service | Fields | Description |
| --- | --- | --- |
| `passkey_fido2_auth.list_credentials` | Optional `user_id` | Administrators only. Returns public metadata for registered credentials. The response omits stored public-key material. Without a user ID, it lists credentials for all users. |
| `passkey_fido2_auth.revoke_credential` | Required `credential_id` | Administrators only. Deletes the credential with this ID. |

The authenticated HTTP API also provides registration options, registration verification, and the current user's credential list under `/api/passkey_fido2_auth/`. The login options endpoint and dedicated sign-in page are unauthenticated so a browser can start WebAuthn before a Home Assistant session exists. The endpoint returns no options until a passkey is registered.

## Security and operational notes

- Home Assistant verifies the challenge, origin, RP ID, signature, and authenticator response on the server.
- Registration and authentication challenges are random, single-use, and expire after five minutes.
- The integration stores the credential ID, COSE public key, sign counter, name, and provider in `.storage/passkey_fido2_auth.credentials`. Back up Home Assistant's `.storage` data as part of your normal backup plan.
- A passkey is bound to its RP ID. Changing the host name or RP ID can make existing credentials unusable; register a replacement before changing your public URL.
- Keep a working Home Assistant password login and at least one alternate authenticator available before removing or replacing a key.
- **Require PIN or biometrics** is on for new setups. Without it, whoever finds a security key can sign in with a touch. Installations from before 2026.12.23 keep their setting; turn it on in the options if all your keys have a PIN or a fingerprint reader.
- Please report vulnerabilities [privately](https://github.com/seb5594/hass-passkey_fido2_auth_integration/security/advisories/new). The **Security** workflow checks dependencies, code, and workflows every day.

## Development and tests

This repository follows the [`seb5594/hass-workflows`](https://github.com/seb5594/hass-workflows) integration layout:

- `.github/tests/` contains the fast unit and repository-contract suite.
- `.github/ha_tests/` contains tests booted against a real Home Assistant core.
- `.github/tests_support/` contains a security key in software and other helpers for both suites.
- `.github/start_check.py` registers a key and signs in at a genuine, running Core that installed the integration itself.
- `.github/workflows/compat.yml` tests the latest stable Core release of every month since the minimum version. On the default branch, it then probes older months one at a time until the first failing release and updates the verified minimum.
- `.github/workflows/security.yml` looks for vulnerable dependencies, risky code, unsafe workflows, and leaked credentials.
- `.github/workflows/ci.yml` delegates linting, HACS checks, packaging, releases, and README badge refresh to the shared workflow engine.

The Compatibility workflow runs both suites for its Home Assistant matrix. A local pytest run requires the development dependencies and the package requirements from `manifest.json`; use the shared engine's compatibility runner to test against a particular Home Assistant release.

## License and credits

MIT licensed. Developed and maintained by [Sebastian Schmidt (@seb5594)](https://github.com/seb5594).

> Passkey support provided by [seb5594](https://github.com/seb5594).

<!-- support:begin (generated, shared text) -->
## Say thanks ☕

I spend a lot of my free time building these projects because I genuinely enjoy turning new Home Assistant ideas into something useful and sharing them with the community. Many of the smart home gadgets I buy end up here sooner or later – preferably local and cloud-free! As much as I enjoy it, there is still a lot of time and work behind each project.

If you like one of my projects or it makes your everyday life a little easier, a GitHub star ⭐, feedback or a hot drink for my next sleepless night would mean a lot to me. Every bit of support keeps me motivated to bring more ideas to life!

[![PayPal](https://img.shields.io/static/v1?label=Support&message=PayPal&color=0070BA&logo=paypal&logoColor=white&style=for-the-badge)](https://paypal.me/seb5594) [![Buy me a beer](https://raw.githubusercontent.com/seb5594/Home-Assistant-Apps/473dc258f963096745aac327df54950eb9b59066/.github/assets/support-beer.svg)](https://buymeacoffee.com/seb5594)
<!-- support:end -->

<!-- license:begin (generated from the license file) -->
## License

[![license](https://img.shields.io/static/v1?label=license&message=MIT&color=5B6770&style=flat)](LICENSE)

Published under the [MIT License](LICENSE).
<!-- license:end -->
