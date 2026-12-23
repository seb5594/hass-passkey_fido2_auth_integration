# AGENTS.md — Engineering & Architecture Specification

This file defines the mandatory architecture, security invariants, Home Assistant Core integration patterns, and coding rules for `hass-passkey-auth-integration` maintained by **Sebastian Schmidt (`seb5594`)**.

---

## 1. Core Architectural Mission

Unlike MFA-only modules (`AuthModule`), `passkey_fido2_auth` implements a **first-class Home Assistant `AuthProvider`** (`homeassistant.auth.providers.AuthProvider`) dynamically injected at runtime so beginners can enable passwordless FIDO2 / WebAuthn login (especially **YubiKey Security Key NFC** and **YubiKey 5 NFC**) without editing `configuration.yaml`, while preserving the built-in `homeassistant` (username + password) provider.

---

## 2. Clean 4-Layer Structure

1. **Domain Layer (`custom_components/passkey_fido2_auth/domain/`)**
   - Pure Python dataclasses, enums, and domain exceptions (`StoredPasskeyCredential`, `AuthChallenge`, `PasskeyDomainError`).
   - Zero Home Assistant or HTTP imports.
2. **Application Layer (`custom_components/passkey_fido2_auth/application/`)**
   - `WebAuthnService`: Creates the options for registration and sign-in and checks who may use the answer (known credential, active user, `sign_count` clone detection).
   - `response_verifier.py`: The only module that touches Yubico's `fido2`. It hides the differences between the library versions and verifies challenge, origin, RP ID, user verification, and signature.
   - `algorithms.py`: Signature algorithms the integration offers, limited to what the installed `cryptography` can verify.
   - `ChallengeStore`: In-memory single-use TTL store (`CHALLENGE_TTL_SECONDS`, five minutes) preventing replay attacks.
   - `AppSignIns`: Passes the request of the Companion App to the browser and the signed answer back, once each. It never signs anybody in; the app's own login flow verifies the answer.
   - `expiring_store.py`: The size-limited store with expiry that both of them use.
3. **Infrastructure Layer (`custom_components/passkey_fido2_auth/infrastructure/`)**
   - `CredentialRepository`: Persists registered credentials and sign counts in Home Assistant `.storage` (`homeassistant.helpers.storage.Store`).
4. **Presentation & HA Core Layer (`custom_components/passkey_fido2_auth/` + `frontend/`)**
   - `auth_provider.py`: `PasskeyAuthProvider(AuthProvider)` + `PasskeyLoginFlow(LoginFlow)` implementing Home Assistant's native login state machine (`async_step_init`).
   - `mfa_provider.py`: `Passkey / WebAuthn` as a second factor for the password login.
   - `auth_manager.py`: Adds and removes the provider in `hass.auth._providers` and the MFA module, without disabling the default `homeassistant` provider. All access to these private Core attributes belongs here.
   - `authorize_page.py`: Guarded wrapper around Core's `/auth/authorize` route that adds the scripts below.
   - `runtime.py` / `settings.py`: State of the loaded config entry and its validated options. Changed options apply without a reload.
   - `web_assets.py`: Serves the frontend files, with the matching API for old and new Core releases.
   - `__init__.py`: Connects these parts. `async_setup` registers the services and has to exist for Core before 2021.6.
   - `http_views.py`: Authenticated registration endpoints (`/api/passkey_fido2_auth/register/options`, `/api/passkey_fido2_auth/register/verify`, `/api/passkey_fido2_auth/credentials`) and unauthenticated login challenge endpoint (`/api/passkey_fido2_auth/login/options`).
   - `app_sign_in_views.py`: Endpoints for the Companion App and the browser that helps it (`/api/passkey_fido2_auth/app_sign_in`, `/api/passkey_fido2_auth/open_chrome`).
   - `visitor_network.py`: Tells whether the app and the browser share a network. It does not need Core's web server, so the unit tests can load it alone.
   - `frontend/passkey-companion-app.js`: Leads from the app to the browser and back. The app needs tricks for that; the comments explain them.
   - `frontend/passkey-auth-login.js`: The WebAuthn ceremonies, shared by all pages.
   - `frontend/passkey-manager-panel.js`: The **Passkeys** panel in the sidebar: add, rename, and remove passkeys.
   - `frontend/passkey-messages.js` and `frontend/locales/`: English texts and their translations. A page loads only the language it needs.
   - Core serves `/auth/authorize` as a static page without the modules of integrations. `authorize_page.py` adds `passkey-messages.js`, `passkey-auth-login.js`, `passkey-companion-app.js`, and `passkey-auth-redirect.js` there; keep `/auth/passkey_fido2_auth` as the fallback if Core changes that private route API.

---

## 3. Non-Negotiable Technical & Security Rules

- **Preserve Password Login:** Never remove or shadow the built-in `("homeassistant", None)` provider. Both providers must coexist in `hass.auth._providers`.
- **One requirement for every Core:** `manifest.json` names a single `fido2` range, so Core always installs the newest version that fits its own `cryptography` pin. Do not pin packages Core pins itself: Core would replace them on every start. The start check in the compatibility matrix fails when a second start changes a package.
- **Old Core releases:** The integration supports every Core since January 2020 (0.104, Python 3.7). Import what newer releases added inside a guard, and keep syntax and type annotations valid for Python 3.7.
- **Modern HA APIs:**
  - Use `await hass.http.async_register_static_paths([StaticPathConfig(...)])` whenever Core offers it. Older releases get the files from `PasskeyAssetView`, never from the blocking `register_static_path`.
  - Always pass `step_id=...` explicitly in `LoginFlow` and `ConfigFlow` results.
- **YubiKey Compatibility:**
  - Request a discoverable credential (`residentKey: required`) unless the user picks **Older security key without its own storage**. With `preferred`, Windows creates credentials that Yubico Authenticator cannot list.
  - New setups require user verification. Existing entries keep their option, so keys without a FIDO2 PIN that sign in with a touch continue to work.
- **Companion App Sign-in:** Passkeys protect against phishing because the browser checks the address. A sign-in that starts in the app and continues in the browser gives up part of this: a victim could confirm the sign-in of somebody else. Therefore, keep `allow_app_sign_in` off by default, refuse different networks and visitors without a known address (only an app with a local address may be answered from anywhere, because passkeys need the public one), and let only the app that knows the secret collect the answer.
- **Attribution Requirement:**
  - Keep the visible attribution link `"Passkey support provided by seb5594"` pointing to `https://github.com/seb5594` in documentation and the login UI footer.

---

## 4. Testing & Quality Gates

- Fast unit, storage-model, translation, and repository-contract tests belong in `.github/tests/` to match `seb5594/hass-workflows`.
- Tests that boot a genuine Home Assistant core belong in `.github/ha_tests/` and run in the Compatibility matrix from the `hacs.json` minimum.
- `.github/start_check.py` runs inside that matrix against a Core that installed the integration itself; Core releases before 2021.4 have no test plugin and rely on it.
- Attack scenarios live in `.github/ha_tests/test_sign_in_security.py` and `test_app_sign_in.py`. Every change to the verification needs one.
- `.github/workflows/security.yml` must stay free of open findings.
- Cover domain serialization, challenge lifecycle and replay handling, WebAuthn option generation and verification, config-flow validation, legacy credential migration, and translation-key parity.
- Code must use `from __future__ import annotations`, full PEP 484 type hints, and pass `flake8` and `hacs/action`.
