/** Choice and loading of the page texts. */
import assert from "node:assert/strict";
import test from "node:test";
import {
  ASSETS_URL,
  createPage,
  createServer,
  jsonResponse,
} from "../tests_support/browser_page.mjs";

function loadMessages(server) {
  const page = createPage({ server });
  page.run("passkey-messages.js");
  return { ...page, messages: page.window.haPasskeyMessages };
}

for (const [languages, expected] of [
  [["de-DE", "en"], "de"],
  [["pt-BR"], "pt-BR"],
  [["pt-PT"], "pt"],
  [["es-419"], "es-419"],
  [["zh-TW"], "zh-Hant"],
  [["zh-Hant-HK"], "zh-Hant"],
  [["zh-CN"], "zh-Hans"],
  [["no"], "nb"],
  [["sr_Latn"], "sr-Latn"],
  [["en-GB", "de"], "en"],
  [["tlh", undefined, "fr"], "fr"],
  [["tlh"], "en"],
]) {
  test(`shows ${expected} for ${languages}`, () => {
    assert.equal(loadMessages().messages.matchLocale(languages), expected);
  });
}

test("fills missing texts with English", async () => {
  const server = createServer({
    [`GET ${ASSETS_URL}/locales/de.json`]: () => jsonResponse({ rename: "Umbenennen" }),
  });
  const { messages } = loadMessages(server);

  const { locale, texts } = await messages.load(["de"], ASSETS_URL);

  assert.equal(locale, "de");
  assert.equal(texts.rename, "Umbenennen");
  assert.equal(texts.remove, "Remove");
});

test("stays usable in English when a language cannot be loaded", async () => {
  const { messages } = loadMessages(createServer());
  const { texts } = await messages.load(["fr"], ASSETS_URL);

  assert.equal(texts.rename, "Rename");
});

test("does not load a file for English", async () => {
  const { messages, server } = loadMessages();
  await messages.load(["en-US"], ASSETS_URL);

  assert.equal(server.calls.length, 0);
});
