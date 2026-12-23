# AliExpress Early Bird Finder

Shared-login Chrome extension and central product feed for AliExpress Early Bird deals.

## Components
- `server/` — Node.js API with shared email/password login, JWT sessions, product feed and collector ingestion.
- `extension/` — Chrome Manifest V3 popup.
- `collector/` — Playwright-based best-effort collector for configured AliExpress search/category URLs.
- `supabase/schema.sql` — database schema for the API.

## Deployment status
Source code only. This repository is not a live service until the API and collector are deployed, environment variables are configured, and the extension is tested and published through the Chrome Web Store.

## API
- `GET /api/health`
- `POST /api/login`
- `GET /api/products` (Bearer token)
- `POST /api/admin/products` (collector token)
- `GET /api/admin/stats` (Bearer token)

## Important
AliExpress page markup and access controls may change. Validate collection against permitted access methods and AliExpress terms. Never put Supabase service-role credentials in the extension.