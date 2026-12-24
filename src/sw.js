"use strict";
// Rede primeiro: com conexão, o conteúdo é sempre o atual. O cache serve só sem conexão.
const VERSION = "__VERSION__";
const SCOPE = self.registration.scope;
const PREFIX = "ia-news:" + SCOPE + ":";
const SHELL = PREFIX + "shell-" + VERSION;
const DATA = PREFIX + "data";
const HASHED = /\/data\/([\w-]+)\.[0-9a-f]{10}\.json$/;   // nome muda quando o conteúdo muda

const fresh = url => fetch(url, {cache: "no-cache"});

async function keep(cacheName, url, response) {
  const cache = await caches.open(cacheName);
  const m = new URL(url).pathname.match(HASHED);
  if (m) for (const old of await cache.keys()) {
    const o = new URL(old.url).pathname.match(HASHED);
    if (o && o[1] === m[1] && old.url !== url) await cache.delete(old);
  }
  await cache.put(url, response);
}

self.addEventListener("install", event => {
  event.waitUntil((async () => {
    for (const [name, list] of [[SHELL, __SHELL__], [DATA, __DATA__]]) {
      for (const path of list) {
        const url = new URL(path, SCOPE).href;
        const response = await fetch(url, {cache: "reload"});
        if (!response.ok) throw new Error(url);
        await keep(name, url, response);
      }
    }
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    for (const name of await caches.keys())
      if (name.startsWith(PREFIX) && name !== SHELL && name !== DATA) await caches.delete(name);
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", event => {
  const request = event.request;
  const url = request.url.split(/[?#]/)[0];
  if (request.method !== "GET" || !url.startsWith(SCOPE)) return;
  const path = url.slice(SCOPE.length);
  const store = path.startsWith("data/") ? DATA : SHELL;
  const stored = async () => (await caches.open(store)).match(url);
  event.respondWith((async () => {
    if (HASHED.test(new URL(url).pathname)) {
      const hit = await stored();
      if (hit) return hit;
    }
    try {
      const response = await fresh(url);
      if (response.ok) event.waitUntil(keep(store, url, response.clone()));
      else if (response.status >= 500) return (await stored()) || response;
      return response;
    } catch (error) {
      const hit = (await stored()) || (request.mode === "navigate" && await (await caches.open(SHELL)).match(SCOPE));
      if (hit) return hit;
      throw error;
    }
  })());
});
