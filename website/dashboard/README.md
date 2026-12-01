# Scan reports dashboard

Open `http://localhost:3000/dashboard/reports.html` with the backend running,
or choose **View results** from Home after submitting a scan. The page uses
the existing session cookie and `/api/samples` endpoints. `sample_id` and
history `page` query parameters preserve selection and pagination on refresh.
History is newest first, 20 scans per page; the first scan is selected when no
ID is supplied. Existing guest/account visibility rules still apply.

All pages share `website/retro.css` and `website/retro-loading.js` for the
gold-and-charcoal retro theme and stepped loading reveal. Home and sign-in
layouts live in `website/retro-pages.css`. The reveal is cosmetic: requests
start immediately, Skip animation reveals everything, and reduced-motion
preferences disable it. Reports replays it for a new selection, never for
background polling updates.

The original group handoff is commit `c4fe3f518abd0b4cb4914782b2cf36d1558fe871`;
the retro implementation originated in `ac7c8ff`. The current `retro.css`,
`retro-pages.css`, `retro-loading.js`, `dashboard.css`, `home.css`, and
`reports.css` match the handoff's Git blobs exactly. They retain the original
patterns, typography, gold/charcoal palette, spacing, borders, coin graphics,
230 ms reveal stagger and 600 ms stepped top-to-bottom paint. Home preserves
the original 0.7 second coin spin and 2.5 second landing transition; background
polling reuses coin elements so it does not restart their animation. The
original reduced-motion CSS disables both reveal and coin movement. None of
these effects delays requests or changes stored progress.

The five current stages are Signature & Reputation, Static Analysis, Windows
Sandbox, Unified ML Analysis, and Threat Intelligence Report. The gauge uses
one combined static-and-dynamic classifier result and requires successful
static evidence, usable sandbox evidence, and complete model inputs. A score
is not detection accuracy. Missing, failed, or empty evidence does not become
zero risk. Earlier separate classifier output is preserved only in an
explicit historical disclosure. Failed and unavailable stages remain visible
when a job has overall status `completed`.

Both raw sandbox reports (`telemetry` plus `process_count`, etc.) and normalized
reports (top-level events plus `processes_created`, etc.) are supported.
Summary counts take precedence over event-array lengths. Remote-thread zeros
are not charted, since the current adapter can use zero for uncaptured events.
Event tables display returned details, which may be a subset of the totals;
large tables load another 100 rows when requested. No event timeline is shown
because the current parser does not supply event timestamps.

Active scans refresh every 1.5 seconds on Home and every two seconds in Reports.
Polling stops for terminal jobs and pauses on request failures with a reconnect
button; Reports also pauses when its tab is hidden. History refresh is manual.
Stage states and reasons come from persisted results. Missing historical stage
records say Not recorded. An unavailable stage produces partial analysis,
never an invented successful result.

## Signature review

Reports also displays the current review status for remembered file hashes,
separately from the original scan-time signature result. An unconfirmed finding
is a warning, not a known-malware match. Failed candidate persistence appears as
a job error while completed analysis remains visible.

Designated reviewers get a **Signature review** sidebar link to
`signatures.html`. The page supports status filtering, paginated findings and
evidence, confirmation/rejection/revocation/reopening with required explanations,
and an audit history. Selection survives refresh through `candidate_id`.
Evidence is rendered as text and warns that sandbox run attribution is unverified.
It uses the shared retro theme, responsive layout, and cosmetic stepped reveal.

See [backend setup and capture rules](../../backend/docs/signature-learning.md)
to configure reviewer accounts. Review permission does not grant access to other
users' normal scan-history pages.

## Verification

Continuation verification on 2026-11-15 passed all 21 dashboard/data checks
with headless Chrome, including unchanged persisted progress during the reveal,
coin element reuse and the original landing transition, reduced motion,
five-stage labels, private account rendering, and the isolated backend upload.
Desktop/mobile Home and Reports captures were visually inspected. The log and
captures are outside Git at
`%LOCALAPPDATA%\CoinFlipDefense\frontend-resume-20261115\`.
These local checks do not establish that the current pending frontend has been
deployed or that sandbox execution is ready.

From the repository root:

```powershell
npm.cmd --prefix backend ci
node --test backend/test/dashboardData.test.js
```

Browser tests use Playwright as a development-only dependency. Install its
Chromium browser once, then run the isolated fixture-backed tests:

```powershell
cd backend
npx.cmd playwright install chromium
npm.cmd run test:dashboard
```

Alternatively, use an installed Chrome executable without downloading Chromium:

```powershell
$env:DASHBOARD_BROWSER_PATH = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
npm.cmd --prefix backend run test:dashboard
```

The last command is run from the repository root. Set
`DASHBOARD_SCREENSHOT_DIR` to a temporary directory to capture desktop/mobile
screenshots. UI tests start their own HTTP server and intercept API requests
with clearly marked synthetic fixtures. An additional integration test starts
the real backend with a temporary SQLite database and the mock static analyzer,
uploads an inert fixture from Home, and verifies stored results through the API.
It uses `.venv/Scripts/python.exe` on Windows or `python3` elsewhere; override
this with `DASHBOARD_PYTHON_PATH` if needed. Temporary data is removed afterward.
Tests do not submit files to a sandbox, modify the live database, or verify real
detonation. A successful live sandbox run is still needed to verify that flow.
All dynamic report values are rendered as text, including submitted URLs.
