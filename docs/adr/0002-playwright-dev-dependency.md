# ADR 0002: Playwright as a dev-only dependency for browser acceptance

Status: accepted (B1).

## Decision
`package.json` pins `playwright@1.65.2` as a devDependency. It is used only by `tests/browser/e2e.mjs`, which the acceptance runner calls.
It drives the already cached Chromium build (`~/Library/Caches/ms-playwright`) for real-browser checks: keyboard and touch input, Web Audio playback, A/B phase, loop and the status pages. It also records the interaction video.

## Why
The acceptance contract requires an actual end-to-end browser check with real playback and a recording. Playwright was already in the local npm cache, and `npm install --offline` installed it with no network fetch.

## Not used for
The runtime app. Users need neither Node nor Playwright to run the demo.

## Limits
Headless Chromium plays audio through a null sink, so the checks verify the AudioContext clock and the decoded sample energy, not what a listener hears. The video has no audio track. axe-core is not installed, so automated a11y checks are limited to named controls, live regions, focus visibility and keyboard flow.
