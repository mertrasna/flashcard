# Installable app (PWA)

Vokabelbuch can be added to a phone's home screen and opens full-screen like
a normal app. It's free: no app store, no ads.

## Files

- `frontend/public/manifest.webmanifest` - name, colours, icons
- `frontend/public/icon-*.png`, `apple-touch-icon.png` - home-screen icons,
  made from the book logo (`maskable` has extra margin for Android's shapes)
- `frontend/public/sw.js` - service worker. Caches the app shell only (HTML,
  JS/CSS in `/assets/`, fonts, icons). It never touches `/api`, so cards,
  progress and login always come from the server.
- `frontend/index.html` - manifest link and iOS meta tags
- `backend/app/main.py` - serves `sw.js` and the manifest with the right type
  and `Cache-Control: no-cache`, so phones see a new deploy on the next visit

The service worker only registers in production builds (not `npm run dev`)
and not inside a native wrapper such as Capacitor.

## Adding it to your phone

**iPhone (Safari):** open app.mertrasna.com, tap Share, then
"Add to Home Screen", then Add.

**Android (Chrome):** open app.mertrasna.com, tap the three-dot menu, then
"Add to Home screen" (or "Install app"), then Install.
