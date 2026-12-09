/* РЎС‚РѕР» Рё Р»РѕР¶РєР° вЂ” service worker.
   РЎС‚СЂР°С‚РµРіРёРё:
   - РѕР±РѕР»РѕС‡РєР° (index.html, manifest, blog-data.json) вЂ” stale-while-revalidate;
   - СЃС‚Р°С‚РёС‡РµСЃРєРёРµ СЃС‚СЂР°РЅРёС†С‹, РѕС‚РєСЂС‹С‚С‹Рµ С…РѕС‚СЏ Р±С‹ СЂР°Р· (recipe/*.html, rubrika/*.html,
     podborka/*.html, recipes.html, about.html) вЂ” РєР»Р°РґСѓС‚СЃСЏ РІ РєСЌС€ РЅР° Р»РµС‚Сѓ,
     РїРѕСЃР»РµРґСѓСЋС‰РёРµ РѕС‚РєСЂС‹С‚РёСЏ СЂР°Р±РѕС‚Р°СЋС‚ РѕС„Р»Р°Р№РЅ;
   - СЃРµС‚СЊ РЅРµРґРѕСЃС‚СѓРїРЅР° Рё СЃС‚СЂР°РЅРёС†С‹ РЅРµС‚ РІ РєСЌС€Рµ вЂ” РїРѕРЅСЏС‚РЅР°СЏ РѕС„Р»Р°Р№РЅ-Р·Р°РіР»СѓС€РєР° (200),
     Р° РЅРµ РіРѕР»С‹Р№ 503.
   РџРѕРґ file:// РЅРµ СЂРµРіРёСЃС‚СЂРёСЂСѓРµС‚СЃСЏ, СЂР°Р±РѕС‚Р°РµС‚ РЅР° localhost Рё С…РѕСЃС‚РёРЅРіРµ. */
const VERSION = "stol-i-lozhka-v49";
const SHELL = [
  "./",
  "./index.html",
  "./manifest.json",
  "./blog-data.json"
];

/* РџСѓС‚Рё СЃС‚Р°С‚РёС‡РµСЃРєРёС… СЃС‚СЂР°РЅРёС†, РєРѕС‚РѕСЂС‹Рµ РєСЌС€РёСЂСѓРµРј РїСЂРё РїРµСЂРІРѕРј РІРёР·РёС‚Рµ. */
const STATIC_RE = /\/(recipe|rubrika|podborka)\/[^/]+\.html$|\/(recipes|about)\.html$/;

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(VERSION)
      .then((cache) => Promise.all(SHELL.map((u) => cache.add(u).catch(() => null))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

function offlinePage(url) {
  const path = (() => {
    try { return decodeURIComponent(new URL(url).pathname); } catch (e) { return url; }
  })();
  const html = `<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>РЎС‚СЂР°РЅРёС†Р° РµС‰С‘ РЅРµ СЃРѕС…СЂР°РЅРµРЅР° вЂ” РЎС‚РѕР» Рё Р»РѕР¶РєР°</title>
<style>
  :root{color-scheme:light dark;--bg:#faf5ec;--ink:#3d3124;--muted:#8a6d3f;--accent:#b3541e;--line:#e4dac0}
  @media (prefers-color-scheme:dark){:root{--bg:#151210;--ink:#f0e7da;--muted:#b6a68f;--accent:#e0854f;--line:#3a3029}}
  body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--ink);
       font-family:"Segoe UI",system-ui,sans-serif;line-height:1.55;padding:1.5rem}
  .box{max-width:520px;text-align:center}
  h1{font-family:Georgia,serif;font-size:1.55rem;margin:0 0 .6rem}
  p{margin:.5rem 0;color:var(--muted)}
  code{background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:.1rem .4rem;font-size:.85rem}
  a.btn{display:inline-block;margin-top:1rem;background:var(--accent);color:#fff;text-decoration:none;
        padding:.55rem 1rem;border-radius:10px}
</style>
</head>
<body>
  <div class="box">
    <h1>Р­С‚Р° СЃС‚СЂР°РЅРёС†Р° РµС‰С‘ РЅРµ СЃРѕС…СЂР°РЅРµРЅР°</h1>
    <p>РРЅС‚РµСЂРЅРµС‚Р° СЃРµР№С‡Р°СЃ РЅРµС‚, Р° РѕС‚РєСЂС‹С‚СЊ <code>${path.replace(/[<>&]/g, "")}</code> РѕС„Р»Р°Р№РЅ РЅРµ РїРѕР»СѓС‡РёС‚СЃСЏ: СЃС‚СЂР°РЅРёС†Р° РЅРµ РѕС‚РєСЂС‹РІР°Р»Р°СЃСЊ СЂР°РЅСЊС€Рµ.</p>
    <p>Р РµС†РµРїС‚С‹, РєРѕС‚РѕСЂС‹Рµ РІС‹ СѓР¶Рµ СЃРјРѕС‚СЂРµР»Рё, РґРѕСЃС‚СѓРїРЅС‹ Р±РµР· СЃРµС‚Рё.</p>
    <a class="btn" href="./index.html">РќР° РіР»Р°РІРЅСѓСЋ</a>
  </div>
</body>
</html>`;
  return new Response(html, {
    status: 200,
    headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" }
  });
}

function offlineText() {
  return new Response("РћС„Р»Р°Р№РЅ: СЌС‚РѕР№ СЃС‚СЂР°РЅРёС†С‹ РЅРµС‚ РІ РєСЌС€Рµ.", {
    status: 200,
    headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" }
  });
}

async function staleWhileRevalidate(request) {
  const cache = await caches.open(VERSION);
  const cached = await cache.match(request, { ignoreSearch: true });
  const network = fetch(request)
    .then((response) => {
      if (response && response.ok && response.type === "basic") {
        cache.put(request, response.clone());
      }
      return response;
    })
    .catch(() => null);
  if (cached) return cached;
  const fresh = await network;
  if (fresh) return fresh;
  const url = new URL(request.url);
  const isPage = request.mode === "navigate" ||
                 (request.headers.get("accept") || "").indexOf("text/html") !== -1;
  return isPage ? offlinePage(url.href) : offlineText();
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  event.respondWith(staleWhileRevalidate(req));
});

self.addEventListener("message", (event) => {
  const data = event.data || {};
  if (data.type === "cache-recipe" && data.url) {
    event.waitUntil(
      caches.open(VERSION)
        .then((c) => c.addAll([data.url, "./index.html", "./blog-data.json"]).catch(() => null))
    );
  }
});

