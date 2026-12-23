# AliExpress Early Bird Finder

No-login Chrome extension and central product feed for AliExpress Early Bird deals.

## Components
- server/: Node.js public read-only product API and protected collector ingestion.
- extension/: Chrome Manifest V3 popup; no user login required.
- collector/: Playwright best-effort collector for configured AliExpress search/category URLs.
- .github/workflows/collector.yml: scheduled collector using GitHub Actions.
- supabase/schema.sql: database schema.

## Free deployment
- Supabase Free database.
- Render Free API service (may sleep when idle; first request can be slow).
- GitHub Actions scheduled collector, subject to GitHub limits and policies.
- No paid Render worker or add-on is required.

## Render environment variables
Required:
- SUPABASE_URL: project URL.
- SUPABASE_SERVICE_ROLE_KEY: private Supabase service-role secret; keep only in Render, never in extension or repository.
- COLLECTOR_TOKEN: long random secret shared with GitHub Actions.

GET /api/products is public and read-only. Only the collector can write products through POST /api/admin/products using the collector token. There is no end-user login.

## GitHub Actions secrets
- API_BASE_URL: https://early-bird-finder.onrender.com
- COLLECTOR_TOKEN: same value as Render.
- SOURCE_URLS: comma-separated AliExpress search/category URLs.

Run the collector workflow manually to validate it. AliExpress markup or access controls may block automated collection; verify real matches before relying on the feed.

## Extension
Load the extension/ folder in Chrome at chrome://extensions with Developer mode → Load unpacked.
