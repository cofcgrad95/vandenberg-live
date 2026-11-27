# VAFB Live (iPhone Home Screen web app)

Live SpaceX launch dashboard for Vandenberg Space Force Base (SLC-4E), with a toggle for all SpaceX sites.

- **Live site:** https://cofcgrad95.github.io/vandenberg-live/
- **Repo:** https://github.com/cofcgrad95/vandenberg-live

All asset paths are relative so the app works under the `/vandenberg-live/` GitHub Pages subpath.

## Data sources

- **Schedules, pads, landing targets, and official SpaceX mission page links** come from [The Space Devs Launch Library 2](https://ll.thespacedevs.com/2.2.0/). A snapshot is written to `data/launches.json` at build/refresh time and updated hourly by GitHub Actions so the iPhone app loads instantly (no CORS issues).
- The in-app **Refresh** button first tries a live Launch Library 2 fetch from the browser (the API allows CORS). If that feed is rate-limited or blocked, the app falls back to the snapshot and says so. Times are never invented.
- **Official SpaceX mission pages and webcasts** are linked when Launch Library cites a `spacex.com` URL, for example [USSF-380](https://www.spacex.com/launches/ussf380). The official launches list is at [spacex.com/launches](https://www.spacex.com/launches/). SpaceX’s site itself is not used as a browser API (it blocks CORS and is a JavaScript app).
- The unofficial `api.spacexdata.com` v4/v5 endpoints are not used; they stopped carrying current schedules years ago.

A launch is labeled **SpaceX-listed** only when Launch Library cites an official SpaceX mission page and a precise window. **Tentative** covers TBC/TBD/NET dates and anything without an official page. Launches can still slip or scrub. Month, quarter, and year NET placeholders are shown as “NET December 2026”, never as a fake clock time.

Times are America/Los_Angeles with a PST or PDT label. Lighting (day / twilight / night) is computed for the pad at window open. A **Rosamond / Moorpark** toggle (default Rosamond, saved in `localStorage`) updates the viewing-direction and distance note to Vandenberg SLC-4E. Visibility is never promised.

- Default: https://cofcgrad95.github.io/vandenberg-live/
- Moorpark link: https://cofcgrad95.github.io/vandenberg-live/?loc=moorpark
- Rosamond link: https://cofcgrad95.github.io/vandenberg-live/?loc=rosamond

Great-circle figures used in the notes (from the town to SLC-4E at 34.632°N, 120.611°W): Rosamond (34.864°N, 118.163°W) about 140 miles looking west (bearing 264°); Moorpark (34.286°N, 118.882°W) about 101 miles looking west / northwest (bearing 284°). A `?loc=` URL sets and saves that viewing location.

## Add to an iPhone Home Screen

1. Open https://cofcgrad95.github.io/vandenberg-live/ in **Safari** (not Chrome).
2. Tap the Share button, then **Add to Home Screen**.
3. The icon should read **VAFB Live**.
4. Open it from the Home Screen so it runs standalone (no Safari chrome).

The service worker caches only the app shell (HTML, manifest, icons). It never caches `data/launches.json` or Launch Library responses.
