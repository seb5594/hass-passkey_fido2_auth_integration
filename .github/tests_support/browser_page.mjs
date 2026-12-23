/** A small stand-in for a browser page, just enough to run the frontend scripts. */
import { readFileSync } from "node:fs";
import vm from "node:vm";

const FRONTEND = new URL(
  "../../custom_components/passkey_fido2_auth/frontend/",
  import.meta.url,
);
export const ASSETS_URL = "https://ha.example/passkey_fido2_auth_static/1.0";
export const ANDROID_APP = "Mozilla/5.0 (Linux; Android 16) Home Assistant/2026.12.1-full";
export const PKCE_CHALLENGE = "trNLd_Z5BU1TVa_g2Uh-QqVHVFcuHDCOme7Hf9jnD7c";

export function readScript(name) {
  return readFileSync(new URL(name, FRONTEND), "utf8");
}

/** Wait until all promises that can settle have settled. */
export function settle() {
  return new Promise((resolve) => setTimeout(resolve, 5));
}

export function jsonResponse(body, status = 200) {
  return { ok: status < 400, status, json: async () => body };
}

class FakeElement {
  constructor(tagName) {
    this.localName = tagName;
    this.id = "";
    this.className = "";
    this.style = {};
    this.dataset = {};
    this.children = [];
    this.parent = null;
    this.shadowRoot = null;
    this.attributes = {};
    this.listeners = {};
    this.textContent = "";
  }

  append(...children) {
    for (const child of children) child.parent = this;
    this.children.push(...children);
  }

  replaceChildren(...children) {
    this.children = [];
    this.append(...children);
  }

  after(...siblings) {
    for (const sibling of siblings) sibling.parent = this.parent;
    this.parent.children.splice(this.parent.children.indexOf(this) + 1, 0, ...siblings);
  }

  remove() {
    this.parent.children.splice(this.parent.children.indexOf(this), 1);
    this.parent = null;
  }

  setAttribute(name, value) {
    this.attributes[name] = value;
  }

  addEventListener(type, listener) {
    this.listeners[type] = listener;
  }

  focus() {}

  click() {
    return this.listeners.click();
  }

  attachShadow() {
    this.shadowRoot = new FakeElement("#shadow-root");
    return this.shadowRoot;
  }

  querySelector(selectors) {
    return this.descendants().find((element) => matches(element, selectors)) || null;
  }

  querySelectorAll(selectors) {
    return this.descendants().filter((element) => matches(element, selectors));
  }

  descendants() {
    return this.children.flatMap((child) => [child, ...child.descendants()]);
  }
}

/** Supports tags, #id, .class, :not(#id), and direct children ("a > b"). */
function matches(element, selectors) {
  return selectors.split(",").some((selector) => {
    const [own, parent] = selector.split(">").map((part) => part.trim()).reverse();
    return (
      matchesSimple(element, own) &&
      (!parent || Boolean(element.parent && matchesSimple(element.parent, parent)))
    );
  });
}

function matchesSimple(element, selector) {
  const excluded = /:not\(#(.+)\)/.exec(selector)?.[1];
  const [, tag, kind, name] = /^([\w-]*)([#.]?)([\w-]*)/.exec(selector);
  return (
    (!excluded || element.id !== excluded) &&
    (!tag || element.localName === tag) &&
    (kind !== "#" || element.id === name) &&
    (kind !== "." || element.className === name)
  );
}

export function createElement(tagName, properties = {}, ...children) {
  const element = Object.assign(new FakeElement(tagName), properties);
  element.append(...children);
  return element;
}

/** What an authenticator answers to navigator.credentials.get(). */
export function createAssertion() {
  const bytes = (...values) => Uint8Array.from(values).buffer;
  return {
    id: "credential-id",
    rawId: bytes(1, 2, 3),
    type: "public-key",
    authenticatorAttachment: "platform",
    response: {
      clientDataJSON: bytes(4),
      authenticatorData: bytes(5),
      signature: bytes(6),
      userHandle: null,
    },
  };
}

export function authorizationUrl(path = "/auth/authorize") {
  const params = new URLSearchParams({
    response_type: "code",
    redirect_uri: "https://ha.example/?auth_callback=1&source=mobile",
    client_id: "https://ha.example/",
    state: "encoded-state+/=",
    code_challenge: PKCE_CHALLENGE,
    code_challenge_method: "S256",
  });
  return `https://ha.example${path}?${params}`;
}

/** Answers of a Home Assistant that supports everything; tests replace single ones. */
export function createServer(answers = {}) {
  const calls = [];
  const routes = {
    "GET /.well-known/oauth-authorization-server": () =>
      jsonResponse({ code_challenge_methods_supported: ["S256"] }),
    "POST /api/passkey_fido2_auth/login/options": () =>
      jsonResponse({ challenge_id: "challenge-1", publicKey: { challenge: "AQID" } }),
    "POST /auth/login_flow": () => jsonResponse({ flow_id: "flow-1" }),
    "POST /auth/login_flow/flow-1": () =>
      jsonResponse({ type: "create_entry", result: "auth-code" }),
    "DELETE /auth/login_flow/flow-1": () => jsonResponse({}),
    ...answers,
  };
  async function fetch(url, init = {}) {
    const name = `${init.method || "GET"} ${url}`;
    calls.push({ name, body: init.body && JSON.parse(init.body) });
    if (!routes[name]) throw new Error(`Unexpected request: ${name}`);
    return routes[name](init);
  }
  return {
    calls,
    fetch,
    count: (name) => calls.filter((call) => call.name === name).length,
    bodyOf: (name) => calls.find((call) => call.name === name)?.body,
  };
}

/** Create the globals of a page and run scripts in it. */
export function createPage({
  url = "https://ha.example/",
  server = createServer(),
  languages = ["en"],
  userAgent = "Mozilla/5.0 (X11; Linux x86_64)",
  unreachableHosts = [],
  elements = [],
  globals = {},
} = {}) {
  const { hash, host, hostname, href, origin, pathname, protocol, search } = new URL(url);
  const listeners = {};
  const root = createElement("html", { lang: "" });
  const body = createElement("body", {}, ...elements);
  root.append(body);

  const document = {
    body,
    documentElement: root,
    currentScript: { src: `${ASSETS_URL}/script.js` },
    createElement: (tagName) => createElement(tagName),
    getElementById: (id) => root.querySelector(`#${id}`),
    querySelector: (selector) => root.querySelector(selector),
    querySelectorAll: () => [],
    hidden: false,
    addEventListener: (type, listener) => {
      (listeners[type] ||= []).push(listener);
    },
    removeEventListener: (type, listener) => {
      listeners[type] = listeners[type].filter((item) => item !== listener);
    },
  };
  const location = {
    ...{ hash, host, hostname, href, origin, pathname, protocol, search },
    assigned: null,
    assign(target) {
      this.assigned = target;
    },
    replaced: null,
    replace(target) {
      this.replaced = target;
    },
  };
  /** Loads at once, unless the page cannot reach the host. */
  class FakeImage {
    listeners = {};

    addEventListener(type, listener) {
      this.listeners[type] = listener;
    }

    set src(address) {
      const reachable = !unreachableHosts.includes(new URL(address).hostname);
      queueMicrotask(this.listeners[reachable ? "load" : "error"]);
    }
  }
  const navigator = {
    languages,
    userAgent,
    credentials: { get: async () => createAssertion(), create: async () => null },
  };
  const window = {
    document,
    location,
    isSecureContext: true,
    PublicKeyCredential: class {},
    closed: false,
    close() {
      this.closed = true;
    },
    opened: [],
    open(...target) {
      this.opened.push(target);
    },
  };
  const context = vm.createContext({
    window,
    document,
    navigator,
    fetch: server.fetch,
    AbortController,
    ArrayBuffer,
    DOMException,
    Image: FakeImage,
    Uint8Array,
    MutationObserver: class {
      observe() {}
    },
    URL,
    URLSearchParams,
    atob,
    btoa,
    clearTimeout,
    // Nobody wants to wait for the pauses between two requests.
    setTimeout: (callback) => setTimeout(callback, 1),
    ...globals,
  });
  return {
    ...{ document, listeners, location, navigator, server, window },
    run(...names) {
      for (const name of names) vm.runInContext(readScript(name), context);
    },
    evaluate: (source) => vm.runInContext(source, context),
    dispatch(type) {
      for (const listener of listeners[type] || []) listener();
    },
  };
}
