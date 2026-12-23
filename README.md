# AliExpress Early Bird Finder

Shared-login Chrome extension and central product feed for AliExpress Early Bird deals.

## Components
- `server/` — Node.js API with shared email/password login, JWT sessions, product feed and collector ingestion.
- `extension/` — Chrome Manifest V3 popup.
- `collector/` — Playwright-based best-effort collector for configured AliExpress search/category URLs.
- `.github/workflows/collector.yml` — scheduled collector using GitHub Actions (no paid Render worker).
- `supabase/schema.sql` — database schema for the API.

## Zero-cost deployment layout
- Supabase Free: database.
- Render Free: API web service (may sleep when idle; first request can be slow).
- GitHub Actions: scheduled collector workflow. Public-repository standard runner use is free under GitHub's current policy, subject to GitHub limits and policy changes.
- Chrome Web Store: separate one-time developer registration fee may apply; this is not hosting.

Do not deploy a paid background worker. The Render blueprint intentionally contains only the free API service.

## Render API environment variables
Set these in the Render API service dashboard:
- `SUPABASE_URL`: your Supabase project URL.
- `SUPABASE_SERVICE_ROLE_KEY`: Supabase service-role secret (keep private; never put it in the extension or GitHub repo).
- `SHARED_LOGIN_EMAIL`: the shared login email.
- `SHARED_LOGIN_PASSWORD_HASH`: bcrypt hash of the shared password.
- `JWT_SECRET`: long random secret.
- `COLLECTOR_TOKEN`: long random secret, same value used in GitHub Actions.
- `ALLOWED_ORIGIN`: `*` for initial extension testing.

The API health endpoint is `/api/health`.

## GitHub Actions secrets
After the Render API is deployed, add repository Actions secrets:
- `API_BASE_URL`: full Render API base URL, without a trailing slash.
- `COLLECTOR_TOKEN`: same token configured on Render.
- `SOURCE_URLS`: comma-separated AliExpress search/category page URLs to scan.

Run the workflow manually once from Actions to validate it. It also runs on a half-hour schedule. Collection is best-effort: AliExpress may change page markup, block automated access, or require permitted access methods. Confirm compliance with AliExpress terms and validate actual matches before relying on the feed.

## Extension
After Render provides the API URL, replace `https://YOUR-API-HOST` in `extension/config.js` with that URL, then load the `extension/` folder using Chrome's `chrome://extensions` → Developer mode → Load unpacked. Add the final API host to `host_permissions` in `extension/manifest.json`.

## API
- `GET /api/health`
- `POST /api/login`
- `GET /api/products` (Bearer token)
- `POST /api/admin/products` (collector token)
- `GET /api/admin/stats` (Bearer token)

## Deployment status
Source code and free-tier collector workflow are committed. The service is not live until the Render service is created, private environment variables are entered, the extension API URL is updated, and a real collection run is validated. Never put Supabase service-role credentials in the extension or public repository.
