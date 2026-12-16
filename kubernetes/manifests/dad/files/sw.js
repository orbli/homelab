// Deliberately caches nothing: every load goes to the network, so a new
// index.html shows up on the next open. It exists only because some Android
// browsers still want a registered service worker before offering "install".
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', () => {});
