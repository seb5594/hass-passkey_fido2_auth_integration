# Home Assistant Passkey Auth

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Home Assistant](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fseb5594%2Fhass-passkey_fido2_auth_integration%2Fmain%2Fhacs.json&query=%24.homeassistant&label=Home%20Assistant&prefix=%E2%89%A5%20&color=18BCF2)](https://www.home-assistant.io/)
[![WebAuthn](https://img.shields.io/badge/Authentifizierung-WebAuthn%20%2F%20FIDO2-84bd00.svg)](https://www.w3.org/TR/webauthn-2/)
[![Lizenz: MIT](https://img.shields.io/badge/Lizenz-MIT-green.svg)](LICENSE)
[![Stabile Version 2026.12.23.1](https://img.shields.io/badge/Stabil-2026.12.23.1-1877A5.svg)](https://github.com/seb5594/hass-passkey_fido2_auth_integration/releases/tag/2026.12.23.1)

> **Stabile Version: `2026.12.23.1`**

> Passwortloses Anmelden bei Home Assistant mit WebAuthn-Passkeys und FIDO2-Sicherheitsschlüsseln. Die Integration ergänzt einen nativen Home-Assistant-Authentifizierungsanbieter. Der eingebaute Anbieter für Benutzername und Passwort bleibt als Fallback erhalten.

> Passkey-Unterstützung von [seb5594](https://github.com/seb5594).

**Dokumentation:** [Deutsch](README.de.md) · [English](README.md)

Der Einrichtungsablauf der Integration, Dienste, Passkey-Verwaltung und Passkey-Anmeldeseite sind in allen 65 Sprachcodes verfügbar, die Home Assistant Core derzeit aufführt. Die ergänzten Texte wurden maschinell übersetzt und können noch sprachliche Fehler enthalten.

## Funktionen

- Nativer Home-Assistant-`AuthProvider` mit einem eigenen Passkey-Anmeldeablauf.
- Unterstützt Plattform-Passkeys (zum Beispiel Face ID, Touch ID, Android und Windows Hello) sowie WebAuthn-fähige Sicherheitsschlüssel wie YubiKeys über USB oder NFC.
- Funktioniert mit Passkeys, die in Bitwarden und anderen Passwortmanagern gespeichert sind, und zeigt dir an, wo sich die einzelnen Passkeys befinden: in Bitwarden, auf einem YubiKey, auf deinem Smartphone oder auf diesem Gerät.
- Funktioniert in der Companion App mithilfe deines Browsers, der nach dem Passkey fragt und anschließend zur App zurückkehrt.
- Benennt einen neuen Passkey automatisch nach seinem Anbieter oder Modell. Du kannst ihn jederzeit umbenennen.
- Bietet Administratoren eine Auswahl zwischen allen Passkeys und ausschließlich externen Sicherheitsschlüsseln. Bei neuen Einrichtungen wird eine PIN oder Biometrie abgefragt, sodass ein gefundener Sicherheitsschlüssel ohne diese nutzlos ist.
- Erhält die normale Home-Assistant-Anmeldung mit Benutzername und Passwort.
- Speichert registrierte Zugangsdaten in Home Assistants `.storage`-Verzeichnis. Sie können über Integrationsdienste aufgelistet und widerrufen werden.
- Verwendet einmalige, kurzlebige Challenges und prüft WebAuthn-Antworten serverseitig.

## Voraussetzungen

- Home Assistant in der im obigen Badge angegebenen Version oder neuer. Der Kompatibilitäts-Workflow testet die letzte Version jedes Monats; die Integration besteht die Tests zurück bis Januar 2020 (Core 0.104.3).
- Apps, die sich über die eigene Passkey-Seite mit S256-PKCE anmelden, benötigen Home Assistant Core **2026.10.0 oder neuer**.
- Ein Browser mit WebAuthn-Unterstützung.
- Ein sicherer Browserkontext: Home Assistant muss über HTTPS mit einem vertrauenswürdigen Zertifikat aufgerufen werden. `http://localhost` ist für lokale Entwicklung zulässig; eine unverschlüsselte LAN-Adresse ist kein sicherer WebAuthn-Kontext.
- Die RP-ID muss dem Hostnamen entsprechen, über den Home Assistant geöffnet wird. Jeder erlaubte Origin muss das Schema und bei Bedarf den Port enthalten. Mehrere Origins werden durch Kommas getrennt.

## Installation mit HACS

1. Öffne in Home Assistant **HACS → Integrationen → ⋮ → Benutzerdefinierte Repositories**.
2. Füge [`seb5594/hass-passkey_fido2_auth_integration`](https://github.com/seb5594/hass-passkey_fido2_auth_integration) hinzu und wähle **Integration** als Kategorie.
3. Installiere **Passkey / FIDO2 / WebAuthn Auth Provider** und starte Home Assistant neu.
4. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **Passkey / WebAuthn Auth Provider**.
5. Trage als **Relying Party ID** den Hostnamen ein (zum Beispiel `ha.example.com`), als **Allowed origins** den genauen Browser-Origin (zum Beispiel `https://ha.example.com`) und wähle, ob eine PIN oder biometrische Verifikation erforderlich ist.

Für eine manuelle Installation kopierst du `custom_components/passkey_fido2_auth` in das `custom_components`-Verzeichnis von Home Assistant, startest Home Assistant neu und fügst die Integration unter **Geräte & Dienste** hinzu.

## Zulässige Passkey-Arten auswählen

Öffne in der Integration **Optionen**, um zwischen **Alle Passkeys und Sicherheitsschlüssel** und **Nur externe Sicherheitsschlüssel** zu wählen. Standardmäßig sind alle Passkeys erlaubt. Bei der Registrierung werden auffindbare Anmeldedaten verlangt. Die Anmeldung verwendet eine Passkey-Abfrage, über die Browser und Betriebssysteme Bitwarden und andere Passkey-Anbieter anbieten können. Registriere dafür einen eigenen Passkey in Bitwarden für deine Home-Assistant-Domain. Ein YubiKey-Credential kann nicht von Bitwarden verwendet werden, sofern es nicht dort registriert wurde.

Die Option für externe Schlüssel fordert plattformübergreifende Authenticatoren an und lehnt Antworten ab, die der Browser als Plattform-Authenticator meldet. Ältere, nicht auffindbare Sicherheitsschlüssel bleiben in diesem Modus nutzbar: Die Anmeldeseite zeigt dann ein optionales Feld **Benutzername**, und nur die Credential-IDs genau dieses Kontos werden an den Browser übergeben. Bei Passkey-MFA nach einer Passwortanmeldung wird automatisch das Konto dieser Anmeldung verwendet. Ein Smartphone mit QR-Übergabe kann ebenfalls als plattformübergreifend gelten. Der vom Browser gemeldete Typ ist keine kryptografische Hardwareattestierung. Welche Anbieter im WebAuthn-Dialog erscheinen, hängt weiterhin von Browser und Betriebssystem ab.

## FIDO2.0- und FIDO2.1-Kompatibilität

FIDO2 verbindet die WebAuthn-Schnittstelle mit CTAP, dem Protokoll zwischen Browser beziehungsweise Plattform und Authenticator. Diese Integration arbeitet als WebAuthn-Relying-Party: Sie erstellt Registrierungs- und Anmeldeoptionen und prüft die kryptografischen Antworten serverseitig. Browser oder Betriebssystem sprechen mit dem Schlüssel über dessen verfügbare Schnittstelle. Die Integration selbst implementiert weder CTAP-Transport über USB/NFC/BLE noch CTAP-Geräteverwaltung und kann die ausgehandelte CTAP-Version nicht auslesen. [FIDO Alliance: FIDO2 und CTAP](https://fidoalliance.org/specifications/)

Die Integration verwendet die standardisierten WebAuthn-Abläufe, die Authenticatoren mit CTAP2.0 und CTAP2.1 bereitstellen können. Sie fordert keine CTAP2.1-spezifischen Verwaltungsfunktionen an. Die einzige WebAuthn-Erweiterung, die sie anfragt, ist `credProps`; sie gibt an, ob der Schlüssel den Passkey selbst gespeichert hat. Ob ein bestimmter Schlüssel funktioniert, hängt davon ab, ob Browser, Betriebssystem und Authenticator die angeforderten WebAuthn-Funktionen gemeinsam unterstützen. Das ist eine Kompatibilitätsausrichtung und keine FIDO-Zertifizierung.

Der Standardmodus **Alle Passkeys und Sicherheitsschlüssel** braucht einen auffindbaren Passkey (discoverable/resident credential), damit die Anmeldung ohne vorherige Benutzerauswahl möglich ist. Wenn ein älterer CTAP2.0-Schlüssel keine auffindbaren Zugangsdaten speichern kann, stelle die Integration auf **Nur externe Sicherheitsschlüssel** um, wähle im Panel **Älterer Sicherheitsschlüssel ohne eigenen Speicher** und gib auf der Passkey-Anmeldeseite deinen Benutzernamen ein. Angeboten werden nur die Credential-IDs dieses Kontos, sodass nicht auffindbare Schlüssel funktionieren, ohne Schlüssel anderer Benutzer preiszugeben. Wenn ein Schlüssel weder eine PIN noch einen Fingerabdruckleser hat, deaktiviere in den Optionen **PIN oder Biometrie verlangen**; eine Berührung reicht dann aus.

## Passkey registrieren

Melde dich in einem Browser bei Home Assistant an und öffne in der Seitenleiste **Passkeys**. Wähle aus, wo der Passkey gespeichert werden soll, und tippe anschließend auf **Passkey hinzufügen**. Die Integration erkennt den Passwortmanager, das Smartphone oder den Sicherheitsschlüssel, der geantwortet hat, und verwendet ihn als Namen. Wenn du einen eigenen Namen bevorzugst, gib ihn vor dem Hinzufügen ein oder tippe später auf **Umbenennen**. Bitwarden beschreibt unterstützte Plattformen und die Einrichtung in der Anleitung [Passkeys speichern und automatisch ausfüllen](https://bitwarden.com/help/storing-passkeys/).

In der Companion App zeigt das Panel stattdessen die Schaltfläche **Browser öffnen** an, da die App keine Passkeys erstellen kann.

### Warum ein Passkey nicht im Yubico Authenticator erscheint

Das Panel zeigt an, wo ein Passkey gespeichert ist. Steht dort **Bitwarden**, obwohl du deinen YubiKey verwenden wolltest, hat die Browser-Erweiterung zuerst reagiert. Entferne den Eintrag, wähle **Sicherheitsschlüssel, zum Beispiel ein YubiKey** und füge den Passkey erneut hinzu. Das Panel fragt dann direkt nach dem Schlüssel, ohne den Dialog des Passwortmanagers. Es warnt dich, falls ein Passwortmanager den Passkey trotzdem gespeichert hat.

Yubico Authenticator listet nur Passkeys auf, die auf dem Schlüssel selbst gespeichert sind. Dazu sind Firmware 5.2.3 oder neuer sowie eine FIDO2-PIN erforderlich. Ein **älterer Sicherheitsschlüssel ohne eigenen Speicher** funktioniert zwar weiterhin zum Anmelden, aber keine App kann seine Passkeys auflisten.

### Passkeys verwalten

Das Seitenleisten-Panel **Passkeys** zeigt nur Passkeys des aktuell angemeldeten Home-Assistant-Benutzers. Du kannst Einträge dort auch entfernen. Home Assistant stellt keine öffentliche Integrations-API bereit, um Passkey-Verwaltung in **Profil → Sicherheit** einzubauen. Passkeys werden deshalb in diesem Panel verwaltet; die optionale MFA-Anmeldung erscheint separat in den nativen Sicherheitseinstellungen.

Das Passkeys-Panel und die Passkey-Anmeldeseite enthalten vollständige Texte für alle 65 Sprachcodes, die Home Assistant Core derzeit aufführt. Die neu ergänzten Übersetzungen wurden maschinell erstellt und sollten von Muttersprachlern geprüft werden. Die neuesten Texte sind in der thailändischen Version noch auf Englisch.

Die Integration stellt unter `/.well-known/assetlinks.json` die Digital-Asset-Links für die Signaturzertifikate der offiziellen Android-Companion-App bereit. Zusätzlich muss die Companion App WebAuthn in ihrem eingebetteten WebView aktivieren. App-Versionen ohne diese Unterstützung [verwenden deinen Browser](#in-der-companion-app-anmelden). WebView-Passkeys setzen voraus, dass die RP-Domain diese Datei direkt über HTTPS ausliefert.

## Mit einem Passkey anmelden

Core liefert `/auth/authorize` aus einer eigenen statischen Vorlage aus und lädt dort normale Frontend-Module von Integrationen nicht. Deshalb ergänzt die Integration diese Antwort über einen lokalen Routen-Hook um eine kleine Brücke. Wenn du **Passkey** auswählst, startet WebAuthn direkt aus diesem Klick und erhält OAuth- und PKCE-Parameter. Der zusätzliche Klick auf der Passkey-Seite ist normalerweise nicht mehr nötig. Wenn die Browseraktivierung abläuft, der Vorgang fehlschlägt oder Core den Hook ändert, bleibt die dedizierte Passkey-Seite unten als Rückfallmöglichkeit verfügbar. Der Hook verwendet Core's privaten Aiohttp-Routenhandler; eine zukünftige Core-Änderung kann den automatischen Start daher deaktivieren, ohne die direkte Seite zu entfernen.

### Beispiel der englischen Home-Assistant-Core-Oberfläche

Die Screenshots zeigen die normale Home-Assistant-Anmeldeseite und die Ladeansicht, die nach Auswahl des Passkey-Anbieters erscheint. Das zweite Bild zeigt den Moment, in dem der Browser auf die WebAuthn-Abfrage des Geräts oder Sicherheitsschlüssels wartet.

![Englische Home-Assistant-Core-Anmeldeseite mit Passkey- und YubiKey-Anbieter](docs/screenshots/01-home-assistant-login.png)

*Home-Assistant-Anmeldeseite auf Englisch mit Passwortanmeldung und Passkey-Anbieter.*

![Passkey-Anmeldeansicht mit Integrationslogo und Ladekreis](docs/screenshots/02-passkey-login-prompt.png)

*Die Ladeansicht nach Auswahl des Passkey-Anbieters.*

Wenn die Weiterleitung nicht verfügbar ist, öffne die Passkey-Seite direkt:

`https://<dein-home-assistant-host>/auth/passkey_fido2_auth`

Speichere diese Adresse auf jedem Gerät als Lesezeichen. Die Seite behält ihre eigene Schaltfläche **Mit Passkey fortfahren** und übergibt ein erfolgreiches Ergebnis an Home Assistants normalen Anmeldeablauf. Der Home-Assistant-Passwortanbieter bleibt auf der üblichen Anmeldeseite verfügbar.

Wenn eine App den normalen OAuth-Ablauf unter `/auth/authorize?…` startet, ersetze nur `/auth/authorize` durch `/auth/passkey_fido2_auth` und behalte die gesamte Query-Zeichenfolge bei. Die Passkey-Seite erhält `client_id`, `redirect_uri`, `state` und PKCE und kehrt nach der Anmeldung zum ursprünglichen Callback zurück.

WebAuthn benötigt einen sicheren Kontext. Wenn dein Browser WebAuthn als nicht verfügbar meldet, öffne dieselbe Adresse in einem aktuellen Browser wie Chrome oder Safari.

### In der Companion App anmelden

Die Apps für Android und iOS zeigen Home Assistant in einer Webansicht an, die keine Passkeys verwenden kann. Die Integration kann stattdessen deinen Browser danach fragen lassen. Aktiviere dafür in den **Optionen** der Integration **Companion-App über den Browser mit Passkeys anmelden lassen**. Diese Option ist standardmäßig deaktiviert.

1. Wähle auf der Anmeldeseite der App den Passkey-Anbieter aus. Die App öffnet deinen Browser.
2. Tippe auf **Mit Passkey fortfahren** und verwende deinen Passkey.
3. Der Browser kehrt zur App zurück, die nun angemeldet ist. Safari fragt zunächst, ob die App geöffnet werden darf.

Wer eine solche Anmeldung startet, erhält Zugriff auf das Konto, das sie bestätigt. Jemand könnte daher eine Anmeldung auf dem eigenen Smartphone starten und dir den Link senden. Aus diesem Grund muss ein Administrator die Option aktivieren, und App und Browser müssen Home Assistant über dasselbe Netzwerk erreichen. Verwendet die App zu Hause eine lokale Adresse, darf der Browser trotzdem die öffentliche nutzen. Bestätige nur eine Anmeldung, die du selbst gestartet hast.

Falls es nicht funktioniert:

- **Die App und der Browser nutzen unterschiedliche Verbindungen:** Deaktiviere VPN und iCloud Private Relay oder verbinde beide mit demselben WLAN.
- **Home Assistant kann die Adresse deines Geräts nicht erkennen:** Home Assistant sieht nur deinen Reverse-Proxy oder Tunnel. Lass den Proxy `X-Forwarded-For` weiterleiten und setze `use_x_forwarded_for` und `trusted_proxies` für die [`http`-Integration](https://www.home-assistant.io/integrations/http/#reverse-proxies).
- **Android öffnet Chrome anstelle deines Standardbrowsers oder gar nichts:** Die Android-App öffnet Links zum eigenen Server immer in der App. Die Integration fügt daher dem Hostnamen einen Punkt hinzu (`ha.example.com.`), was dieselbe Adresse bedeutet. Home Assistant selbst und nginx akzeptieren das. Apache, Caddy, HAProxy und Traefik lehnen es ab. Dahinter öffnet die Integration direkt Chrome, daher muss Chrome installiert sein.

## Passkey als zweite Anmeldestufe (MFA)

Wenn du zusätzlich zum Passwort eine zweite Anmeldestufe möchtest, kannst du Passkey-WebAuthn als MFA für den eingebauten Home-Assistant-Passwortanbieter aktivieren. Der Kompatibilitäts-Workflow überprüft die MFA-Einrichtung, die Passwortanmeldung und die Passkey-Schaltfläche auf `/auth/authorize` mit echten Core-Versionen.

1. Melde dich mit Benutzername und Passwort an und registriere zuerst mindestens einen Passkey im Seitenleisten-Panel **Passkeys**.
2. Öffne **Profil → Sicherheit → Multi-Faktor-Authentifizierung**.
3. Aktiviere **Passkey / WebAuthn**. Home Assistant prüft dabei, dass für dein Konto bereits ein Passkey registriert ist.
4. Melde dich ab und wieder an. Nach dem Passwort fragt Home Assistants MFA-Ablauf nach dem Passkey. Wenn du mehrere MFA-Methoden aktiviert hast, wähle **Passkey / WebAuthn**.

Der Passkey-Dialog startet direkt auf Home Assistants Autorisierungsseite. Beim Abbrechen bleibt diese Anmeldung geöffnet; du kannst den Passkey erneut versuchen oder eine andere aktivierte MFA-Methode auswählen. Der separate passwortlose **Passkey**-Anbieter bleibt zusätzlich verfügbar.

**Technischer Hinweis:** Core hat keine öffentliche Registrierungs-API für MFA-Module benutzerdefinierter Integrationen. Diese Integration registriert ihr Modul im bestehenden Manager von Core und ergänzt die WebAuthn-Schaltfläche auf `/auth/authorize`. Beides stützt sich auf interne Core-Schnittstellen, weshalb der Kompatibilitäts-Workflow sie mit jeder monatlichen Veröffentlichung überprüft. Siehe Core [`mfa_modules`](https://github.com/home-assistant/core/blob/2021.11.5/homeassistant/auth/mfa_modules/__init__.py) und [`login_flow`](https://github.com/home-assistant/core/blob/2026.12.0/homeassistant/components/auth/login_flow.py).

**Abhängigkeiten:** Die einzige Voraussetzung ist die Bibliothek [`fido2`](https://github.com/Yubico/python-fido2) von Yubico, die Registrierungen und Anmeldungen überprüft. Core installiert die neueste Version, die zu seinem eigenen festgelegten `cryptography`-Paket passt – von 1.1 bei den ältesten Versionen bis hin zu 2.x bei den aktuellen. Version 1.2.0 ist ausgeschlossen, da sie mit älteren `cryptography`-Versionen nicht funktioniert.

Die native MFA-Auswahl und ihr Einrichtungsdialog verwenden den Übersetzungsnamensraum `auth` von Home Assistant Core. Core bietet benutzerdefinierten MFA-Modulen derzeit keine öffentliche Möglichkeit, eigene Texte zu diesem Namensraum beizusteuern. Diese Core-Ansicht ist deshalb nicht Teil der 65 Integration-Sprachen.

Deaktiviere die Passkey-MFA für alle Benutzer unter **Profil → Sicherheit**, bevor du die Integration entfernst oder neu lädst. Geänderte Optionen werden sofort wirksam und erfordern kein Neuladen. Solange MFA aktiv ist, verhindert die Integration auch das Entfernen des letzten registrierten Passkeys dieses Benutzers. Halte mindestens eine weitere MFA-Methode, zum Beispiel TOTP, und einen angemeldeten Wiederherstellungszugang bereit, falls ein Passkey verloren geht.

## Dienste

| Dienst | Felder | Beschreibung |
| --- | --- | --- |
| `passkey_fido2_auth.list_credentials` | Optionales `user_id` | Nur für Administratoren. Liefert öffentliche Metadaten registrierter Zugangsdaten. Das gespeicherte öffentliche Schlüsselmaterial ist nicht enthalten. Ohne Benutzer-ID werden Zugangsdaten aller Benutzer ausgegeben. |
| `passkey_fido2_auth.revoke_credential` | Erforderliche `credential_id` | Nur für Administratoren. Löscht die Zugangsdaten mit dieser ID. |

Die authentifizierte HTTP-API stellt außerdem Endpunkte für Registrierungsoptionen, Registrierungsprüfung und die Liste des aktuellen Benutzers unter `/api/passkey_fido2_auth/` bereit. Die Anmeldeseite und der Endpunkt für Anmeldeoptionen sind nicht authentifiziert, damit der Browser WebAuthn starten kann, bevor eine Home-Assistant-Sitzung besteht. Solange keine Passkeys registriert sind, gibt der Endpunkt keine Optionen zurück.

## Sicherheit und Betrieb

- Home Assistant prüft Challenge, Origin, RP-ID, Signatur und Authenticator-Antwort auf dem Server.
- Registrierungs- und Anmelde-Challenges sind zufällig, nur einmal verwendbar und verfallen nach fünf Minuten.
- Die Integration speichert die Credential-ID, den öffentlichen COSE-Schlüssel, den Signaturzähler, den Namen und den Anbieter in `.storage/passkey_fido2_auth.credentials`. Sichere den `.storage`-Ordner wie den übrigen Home-Assistant-Datenbestand.
- Ein Passkey ist an seine RP-ID gebunden. Nach einer Änderung des Hostnamens oder der RP-ID können bestehende Schlüssel unbrauchbar werden. Registriere daher einen Ersatzschlüssel, bevor du deine URL änderst.
- Behalte eine funktionierende Passwortanmeldung und mindestens einen zweiten Authenticator, bevor du einen Schlüssel entfernst oder austauschst.
- **PIN oder Biometrie verlangen** ist bei neuen Einrichtungen aktiviert. Ohne diese Einstellung kann sich jeder, der einen Sicherheitsschlüssel findet, mit einer Berührung anmelden. Installationen von vor 2026.12.23 behalten ihre Einstellung bei; aktiviere sie in den Optionen, wenn alle deine Schlüssel eine PIN oder einen Fingerabdruckleser haben.
- Bitte melde Sicherheitslücken [vertraulich](https://github.com/seb5594/hass-passkey_fido2_auth_integration/security/advisories/new). Der Workflow **Security** überprüft täglich Abhängigkeiten, Code und Workflows.

## Entwicklung und Tests

Dieses Repository folgt dem Integrationsschema von [`seb5594/hass-workflows`](https://github.com/seb5594/hass-workflows):

- `.github/tests/` enthält schnelle Unit- und Repository-Vertragstests.
- `.github/ha_tests/` enthält Tests mit einem echten Home-Assistant-Core.
- `.github/tests_support/` enthält einen Sicherheitsschlüssel in Software sowie weitere Hilfen für beide Testsuiten.
- `.github/start_check.py` registriert einen Schlüssel und meldet sich an einem echten, laufenden Core an, der die Integration selbst installiert hat.
- `.github/workflows/compat.yml` testet die jeweils letzte stabile Core-Version jedes Monats ab der Mindestversion. Auf dem Standard-Branch überprüft der Workflow anschließend nacheinander ältere Monate bis zur ersten fehlschlagenden Version und aktualisiert die verifizierte Mindestversion.
- `.github/workflows/security.yml` sucht nach anfälligen Abhängigkeiten, riskantem Code, unsicheren Workflows und offengelegten Zugangsdaten.
- `.github/workflows/ci.yml` delegiert Linting, HACS-Prüfungen, Paketbau, Releases und die Aktualisierung der README-Badges an die gemeinsame Workflow-Engine.

Der Compatibility-Workflow führt beide Testsuiten für seine Home-Assistant-Matrix aus. Für lokale pytest-Läufe werden die Entwicklungsabhängigkeiten und die in `manifest.json` deklarierten Pakete benötigt. Mit dem Kompatibilitäts-Runner der Workflow-Engine kannst du gezielt eine bestimmte Home-Assistant-Version prüfen.

## Lizenz und Mitwirkende

MIT-lizenziert. Entwickelt und betreut von [Sebastian Schmidt (@seb5594)](https://github.com/seb5594).

> Passkey-Unterstützung von [seb5594](https://github.com/seb5594).
