"""Rules that hold the files of this repository together."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPONENT = ROOT / "custom_components" / "passkey_fido2_auth"
FRONTEND = COMPONENT / "frontend"
HOME_ASSISTANT_CORE_LOCALES = {
    "af",
    "ar",
    "bg",
    "bn",
    "bs",
    "ca",
    "cs",
    "cy",
    "da",
    "de",
    "el",
    "en",
    "en-GB",
    "eo",
    "es",
    "es-419",
    "et",
    "eu",
    "fa",
    "fi",
    "fr",
    "fy",
    "ga",
    "gl",
    "gsw",
    "he",
    "hi",
    "hr",
    "hu",
    "hy",
    "id",
    "is",
    "it",
    "ja",
    "ka",
    "ko",
    "lb",
    "lt",
    "lv",
    "mk",
    "ml",
    "nb",
    "nl",
    "nn",
    "pl",
    "pt",
    "pt-BR",
    "ro",
    "ru",
    "sk",
    "sl",
    "sq",
    "sr",
    "sr-Latn",
    "sv",
    "ta",
    "te",
    "th",
    "tr",
    "uk",
    "ur",
    "vi",
    "zh-Hans",
    "zh-Hant",
}


def test_strings_are_the_canonical_english_translation() -> None:
    strings = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))
    english = json.loads(
        (COMPONENT / "translations" / "en.json").read_text(encoding="utf-8")
    )

    assert strings == english


def test_all_translations_have_the_same_keys_as_english() -> None:
    english = json.loads(
        (COMPONENT / "translations" / "en.json").read_text(encoding="utf-8")
    )

    for path in (COMPONENT / "translations").glob("*.json"):
        translation = json.loads(path.read_text(encoding="utf-8"))
        assert _key_shape(translation) == _key_shape(english), path.name


def test_authenticator_mode_dropdown_is_translated_for_every_locale() -> None:
    for path in (COMPONENT / "translations").glob("*.json"):
        translation = json.loads(path.read_text(encoding="utf-8"))
        labels = translation["selector"]["authenticator_mode"]["options"]
        assert set(labels) == {"all", "external_keys"}, path.name
        assert all(isinstance(label, str) and label for label in labels.values())
        assert "authenticator_mode" in translation["options"]["step"]["init"]["data"]


def test_repository_has_all_published_translation_locales() -> None:
    locales = {path.stem for path in (COMPONENT / "translations").glob("*.json")}

    assert locales == HOME_ASSISTANT_CORE_LOCALES | {"ms"}


def test_translations_preserve_webauthn_domains_and_urls() -> None:
    for path in (COMPONENT / "translations").glob("*.json"):
        text = path.read_text(encoding="utf-8")

        assert "ha.example.com" in text, path.name
        assert "https://" in text, path.name
        assert "http://localhost" in text, path.name
        assert "KEEP" not in text, path.name
        assert "ЗКСКЕЕП" not in text, path.name


def test_page_texts_are_translated_completely() -> None:
    script = (FRONTEND / "passkey-messages.js").read_text(encoding="utf-8")
    english = _object_keys(script, "ENGLISH")
    listed = re.search(r"const LOCALES = `(.*?)`", script, re.DOTALL)
    files = {path.stem: path for path in (FRONTEND / "locales").glob("*.json")}

    # English is built in, and British visitors see it as well.
    assert set(files) == (HOME_ASSISTANT_CORE_LOCALES | {"ms"}) - {"en", "en-GB"}
    assert listed and set(listed[1].split()) == set(files)
    for locale, path in files.items():
        texts = json.loads(path.read_text(encoding="utf-8"))
        assert all(isinstance(text, str) and text for text in texts.values()), locale
        assert set(texts) <= english, locale
        # No translation service covers these texts in Thai yet; they appear in English.
        assert locale == "th" or set(texts) == english, locale


def test_scripts_only_use_existing_texts() -> None:
    script = (FRONTEND / "passkey-messages.js").read_text(encoding="utf-8")
    english = _object_keys(script, "ENGLISH")
    panel = (FRONTEND / "passkey-manager-panel.js").read_text(encoding="utf-8")
    page = (FRONTEND / "passkey-login.html").read_text(encoding="utf-8")

    used = set(re.findall(r"\b(?:t|this\._texts|texts)\.(\w+)", panel))
    used |= set(re.findall(r'data-message="(\w+)"', page))
    used |= set(re.findall(r'\bkey: "(\w+)"', panel))
    assert {"title", "rename", "login_title"} <= used
    assert used <= english


def test_panel_is_registered_for_regular_users() -> None:
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    setup = (COMPONENT / "__init__.py").read_text(encoding="utf-8")
    constants = (COMPONENT / "const.py").read_text(encoding="utf-8")
    panel = (FRONTEND / "passkey-manager-panel.js").read_text(encoding="utf-8")

    assert "panel_custom" in manifest["dependencies"]
    assert "require_admin=False" in setup
    assert 'PANEL_NAME = "ha-passkey-fido2-auth-panel"' in constants
    assert 'customElements.define("ha-passkey-fido2-auth-panel"' in panel
    assert "<ha-menu-button></ha-menu-button>" in panel


def _object_keys(script: str, name: str) -> set[str]:
    """Return the keys of a flat object literal in a script."""
    body = re.search(rf"const {name} = {{\n(.*?)\n  }};", script, re.DOTALL)
    assert body, name
    return set(re.findall(r"^    (\w+):", body[1], re.MULTILINE))


def _key_shape(value: object) -> object:
    if isinstance(value, dict):
        return {key: _key_shape(child) for key, child in value.items()}
    if isinstance(value, list):
        return [_key_shape(child) for child in value]
    return None


def test_manifest_and_hacs_metadata_describe_the_component() -> None:
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    constants = (COMPONENT / "const.py").read_text(encoding="utf-8")

    assert manifest["domain"] == COMPONENT.name
    assert f'DOMAIN = "{COMPONENT.name}"' in constants
    assert manifest["config_flow"] is True
    assert manifest["categories"] == ["security_safety"]
    assert re.fullmatch(r"\d{4}\.\d{2}\.\d{2}(?:\.\d+)?", manifest["version"])
    assert re.fullmatch(r"\d+\.\d+\.\d+", hacs["homeassistant"])
    assert hacs["zip_release"] is True
    assert hacs["filename"] == f"{COMPONENT.name}.zip"


def test_one_requirement_covers_every_core_release() -> None:
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    dev_requirements = (ROOT / ".github" / "dev" / "requirements-dev.txt").read_text(
        encoding="utf-8"
    )
    (requirement,) = manifest["requirements"]

    # Lines for single Python versions made Core replace packages at its second start.
    assert re.fullmatch(r"fido2[\w.<>=!,]+", requirement)
    # This release needs a newer cryptography than its metadata says.
    assert "!=1.2.0" in requirement
    assert requirement in dev_requirements.splitlines()


def test_readme_identifies_the_current_stable_release() -> None:
    english = (ROOT / "README.md").read_text(encoding="utf-8")
    german = (ROOT / "README.de.md").read_text(encoding="utf-8")
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))

    assert f"Stable release: `{manifest['version']}`" in english
    assert f"Stabile Version: `{manifest['version']}`" in german


def test_readmes_describe_the_fido2_ctap_boundary() -> None:
    english = (ROOT / "README.md").read_text(encoding="utf-8")
    german = (ROOT / "README.de.md").read_text(encoding="utf-8")

    for readme in (english, german):
        assert "CTAP2.0" in readme
        assert "CTAP2.1" in readme
        assert (
            "does not implement CTAP" in readme
            or "implementiert weder CTAP" in readme
        )
        assert "FIDO certification" in readme or "FIDO-Zertifizierung" in readme


def test_compatibility_workflow_opts_into_five_year_and_backward_probes() -> None:
    settings = json.loads((ROOT / ".github" / "ha-compatibility.json").read_text())
    workflow = (ROOT / ".github" / "workflows" / "compat.yml").read_text()
    probe_job = workflow.split("\n  probe-backwards:\n", maxsplit=1)[1]
    probe_job_settings = probe_job.split("    steps:\n", maxsplit=1)[0]

    assert settings["five_year"] and settings["probe_backwards"]
    assert "passkey_fido2_auth" in settings["start_check"]
    assert "CFLAGS: -Wno-error=incompatible-pointer-types" in probe_job_settings


def test_readmes_describe_the_second_factor() -> None:
    english = (ROOT / "README.md").read_text(encoding="utf-8")
    german = (ROOT / "README.de.md").read_text(encoding="utf-8")

    assert "second factor (MFA)" in english
    assert "zweite Anmeldestufe (MFA)" in german


def test_home_assistant_tests_are_never_skipped() -> None:
    for path in (ROOT / ".github" / "ha_tests").glob("*.py"):
        assert "pytest.skip(" not in path.read_text(encoding="utf-8"), path.name


def test_test_helpers_live_under_github_and_trigger_compatibility_workflow() -> None:
    assert (ROOT / ".github" / "tests_support" / "performance_reporting.py").is_file()
    assert not (ROOT / "tests_support").exists()

    workflow = (ROOT / ".github" / "workflows" / "compat.yml").read_text(
        encoding="utf-8"
    )
    assert workflow.count(".github/tests_support/**") == 2
