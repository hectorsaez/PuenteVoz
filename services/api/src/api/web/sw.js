// Service worker mínimo: guarda solo la carcasa de la app. Nunca intercepta /api/*, el audio ni las respuestas.
const CACHE = "puentevoz-v26";
const CARCASA = ["./", "index.html", "estilo.css?v=26", "app.js?v=26", "manifest.webmanifest", "icono-192.png", "icono-512.png"];
self.addEventListener("install", e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(CARCASA))));
self.addEventListener("activate", e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))));
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.includes("/api/")) return;
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
