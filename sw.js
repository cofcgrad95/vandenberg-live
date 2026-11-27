/* VAFB Live app-shell service worker.
   Caches only same-origin static files. Never caches launch JSON
   or third-party Launch Library / SpaceX API responses. */
var CACHE_NAME = "vandenberg-live-shell-v1";
var SHELL_URLS = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./icons/apple-touch-icon.png",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./icons/icon-192-maskable.png",
  "./icons/icon-512-maskable.png"
];

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(CACHE_NAME).then(function (cache) {
      return cache.addAll(SHELL_URLS);
    }).then(function () {
      return self.skipWaiting();
    })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (key) {
        if (key !== CACHE_NAME) return caches.delete(key);
      }));
    }).then(function () {
      return self.clients.claim();
    })
  );
});

self.addEventListener("fetch", function (event) {
  var request = event.request;
  if (request.method !== "GET") return;

  var url;
  try {
    url = new URL(request.url);
  } catch (err) {
    return;
  }

  // Never intercept cross-origin traffic (Launch Library 2, SpaceX pages).
  if (url.origin !== self.location.origin) return;

  // Never cache live launch data — always go to the network.
  if (url.pathname.indexOf("/data/") !== -1 || /launches\.json$/i.test(url.pathname)) {
    event.respondWith(
      fetch(request).catch(function () {
        return new Response(JSON.stringify({ error: "offline" }), {
          status: 503,
          headers: { "Content-Type": "application/json" }
        });
      })
    );
    return;
  }

  event.respondWith(networkFirstShell(request));
});

function networkFirstShell(request) {
  return fetch(request).then(function (response) {
    if (response && response.ok) {
      var copy = response.clone();
      caches.open(CACHE_NAME).then(function (cache) {
        cache.put(request, copy);
      }).catch(function () {});
    }
    return response;
  }).catch(function () {
    return caches.match(request, { ignoreSearch: true }).then(function (cached) {
      if (cached) return cached;
      if (request.mode === "navigate") {
        return caches.match("./index.html");
      }
      return Promise.reject(new Error("offline and uncached"));
    });
  });
}
