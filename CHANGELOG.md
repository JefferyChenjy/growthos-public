# Changelog

## 0.4.1 (unreleased)

- Polite crawler pacing with 429/503 backoff and Retry-After support;
  rate-limited or timed-out destinations are no longer reported as
  broken links.
- Merchant-readable Markdown export: decoded text and summarized,
  deduplicated evidence instead of raw observation dumps.

## 0.4.0 (unreleased)

- Added an English and Chinese guided merchant review with four rounds,
  a live evidence report, editable local sessions and Markdown/JSON export.
- Added optional Google measurements and a constrained AI follow-up.
  Merchant priorities reorder up to three existing actions.
- Kept the original audit form and history under Advanced.


## 0.3.1 (unreleased)

- Fixed dashboard submissions when browsers send a null Origin or append
  a slash to the local origin. Missing and null origins still require a
  valid CSRF token. Other origins remain blocked.
- Distinguish Host, Origin, missing or stale form tokens and service account
  restrictions in dashboard errors. Log only fixed rejection reasons.

## 0.3.0 (unreleased)

- Added local Google setup, read-only OAuth, default Search Console and GA4
  properties, audit confirmation and disconnect in the dashboard.
- Real consent and Google API access remain UNVERIFIED pending Founder testing.

## 0.2.0 (unreleased)

- Added `growthos dashboard` for running audits, browsing local history,
  reviewing evidence, downloading JSON and Markdown, and exploring 35 rules.
- Grouped report findings by category and ordered them by severity.

## 0.1.0 (unreleased)

- Audit public pages with a bounded crawler, robots handling and optional trusted proxy.
- Review technical SEO, content, conversion and AI crawler readiness checks with
  evidence and prioritized actions in JSON, offline HTML and Markdown.
- Save reports locally in SQLite and access audits and rules via CLI or MCP stdio.
- Optionally add cited model analysis or read-only Search Console and GA4 measurements.
- Reproduce rule checks across seven synthetic markets.

Live Google and local model validation remain open. Windows distribution is blocked.
