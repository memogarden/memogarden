"use strict";

// MEMOSPIKE phase-0 spike service worker — protocol §3.4.
// On message: perform the fetch AS INSTRUCTED, postMessage back
// {id, ok, status, error, body}. No other network activity: this worker
// never fetches anything on its own initiative (no precache, no routes).

self.addEventListener("install", (event) => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("message", (event) => {
  const msg = event.data || {};

  const reply = (payload) => {
    if (event.source) {
      event.source.postMessage(Object.assign({ id: msg.id }, payload));
    }
  };

  const url = msg.url;
  if (!url) {
    reply({ ok: false, status: null, error: "no-url-in-message" });
    return;
  }

  const init = { method: msg.method || "GET", cache: "no-store" };
  if (msg.headers) {
    init.headers = msg.headers;
  }
  if (msg.body && (init.method === "POST" || init.method === "PUT")) {
    init.body = msg.body;
  }

  fetch(url, init)
    .then(async (res) => {
      let text = "";
      try {
        text = await res.text();
      } catch (_) {
        // body read failure is non-fatal for the observation
      }
      reply({ ok: res.ok, status: res.status, body: text.slice(0, 400) });
    })
    .catch((err) => {
      reply({ ok: false, status: null, error: err.name + ": " + err.message });
    });
});
