# Production bundle and accessibility report

Measured on 2026-12-12 with `npm run build` (TypeScript and Vite production mode).
Sizes are decimal kB reported by Vite; gzip estimates compressed transfer size.

| JavaScript chunk | Built size | Gzip size |
| --- | ---: | ---: |
| Main (`index-D6lttxyX.js`) | 303.01 kB | 100.88 kB |
| Weekly charts (`WeekCharts-cPC_AJO8.js`) | 398.64 kB | 108.69 kB |
| Native platform (`native-Bh5zF_A3.js`) | 11.91 kB | 5.08 kB |
| Elder (`Elder-B6gMBEk2.js`) | 11.78 kB | 5.08 kB |
| Caregiver (`Caregiver-CTIavxx2.js`) | 11.29 kB | 4.30 kB |
| Setup (`Setup-CuLs5D7s.js`) | 11.28 kB | 4.56 kB |

The largest chunk, weekly charts, remains lazy-loaded. The main bundle is not the total application download: route chunks and CSS load separately. Main CSS is 27.51 kB (6.75 kB gzip). Axe is a development-only dependency and is not imported into application code.

## Automated validation

- Production build: passed.
- Vitest: 7 tests passed.
- Playwright Chromium: 40 tests passed, including 22 axe cases.
- Axe checks every registered route, all six caregiver tabs, conversation fallback, elder and family setup screens, unreachable server, expired pairing, session expiry, reminder permission warnings, microphone denial, unavailable speech recognition, and crash recovery.
- All axe rules remain enabled, including color contrast; serious and critical violations fail the tests. No page regions are excluded. Scans wait for entrance animations to settle.
- Contrast fixes change colors and disabled-link opacity only; layout dimensions and positioning are unchanged.

These browser checks use mocked APIs and speech providers. Native permission dialogs and TalkBack behavior still require device testing; axe cannot establish complete accessibility compliance.
