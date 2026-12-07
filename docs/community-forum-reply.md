# Home Assistant Community forum reply (BBCode)

Reply draft for [the WebAuthn / passkeys / security keys discussion](https://community.home-assistant.io/t/webauthn-authentication-passkeys-security-keys/439166/40).

Copy and paste this into the forum:

```bbcode
Home Assistant Core does not currently include passkey sign-in. If you want to try it today, I maintain this HACS integration:
[url=https://github.com/seb5594/hass-passkey_fido2_auth_integration]Passkey / FIDO2 / WebAuthn Auth Provider[/url]

[list]
[*]Passwordless sign-in with device passkeys, Bitwarden, or FIDO2 security keys such as YubiKeys.
[*]Optional passkey MFA alongside the normal Home Assistant password login.
[*]Register and manage passkeys from inside Home Assistant.
[/list]

On the regular login page, select [b]Passkey / YubiKey (WebAuthn)[/b]. The second screenshot shows the view while the browser opens its passkey prompt.

[b]This is a HACS integration, not a feature built into Home Assistant Core.[/b] It requires HTTPS and a browser/device that supports WebAuthn. Setup and compatibility details are in the [url=https://github.com/seb5594/hass-passkey_fido2_auth_integration]repository README[/url].

[b]English Home Assistant Core login page[/b]
[img]https://raw.githubusercontent.com/seb5594/hass-passkey_fido2_auth_integration/main/docs/screenshots/01-home-assistant-login.png[/img]

[b]After selecting the passkey provider[/b]
[img]https://raw.githubusercontent.com/seb5594/hass-passkey_fido2_auth_integration/main/docs/screenshots/02-passkey-login-prompt.png[/img]
```
