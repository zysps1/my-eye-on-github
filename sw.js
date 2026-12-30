/* My Eye on GitHub — Service Worker（必须放在站点根目录）
   作用域是整个站点：页面在 web/、数据在 data/，两边都要能离线。
   策略：同源请求一律「网络优先，失败回退缓存」。
   在线时永远拿到最新数据和页面；离线（地铁、飞行模式、GitHub 抽风）时用上次缓存的版本。 */
const VERSION = 'v1';
const CACHE = `eye-on-github-${VERSION}`;

// 应用外壳 + 数据文件：安装时预缓存，保证离线也能打开
const SHELL = [
  './',
  './index.html',
  './web/index.html',
  './web/style.css',
  './web/app.js',
  './web/manifest.webmanifest',
  './web/icons/icon-192.png',
  './web/icons/icon-512.png',
  './web/icons/icon-maskable-512.png',
  './web/icons/apple-touch-icon.png',
  './web/icons/favicon-32.png',
  './data/latest.js',
  './data/history.js',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(SHELL))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;   // 外链图片、仓库链接不拦截

  event.respondWith(
    fetch(req)
      .then((res) => {
        if (res && res.status === 200 && res.type === 'basic') {
          const copy = res.clone();
          caches.open(CACHE).then((cache) => cache.put(req, copy));
        }
        return res;
      })
      .catch(() => caches.match(req).then((cached) => {
        if (cached) return cached;
        // 页面导航离线时回退到应用外壳
        if (req.mode === 'navigate') return caches.match('./web/index.html');
        return new Response('离线且没有缓存', { status: 504, statusText: 'Offline' });
      }))
  );
});
