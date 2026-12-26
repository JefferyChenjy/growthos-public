# Local dashboard

DRAFT v0.3.1 · 2026-12-26

## Start and stop

From a trusted checkout, run `uv sync --locked` and then
`uv run --locked growthos dashboard`. With GrowthOS installed, run
`growthos dashboard`. Open the printed address in a browser on the same
machine. The default is http://127.0.0.1:8765/. If that port is busy,
try `growthos dashboard --port 9000` or use `--port 0` for a free port.
Leave the terminal open. Press Ctrl+C to stop the server.

## Screen guide

**Audits** shows a pale green form above the history table. Enter a public
website and choose 1–500 pages. The initial limit comes from the crawl
configuration (50 by default). AI starts unchecked on every new form.
Select **Run audit**. With saved Google properties, review the selection and confirm the audit. The request stays open
while the engine runs. Each dashboard accepts one audit at a time, including
the save step. Overlapping submissions receive a busy message. A blocked or unreachable start returns an error.

**Past audits** shows readable summaries from the latest 50 saved audits, newest first, with date, pages crawled,
finding count and complete or partial status. Select the site to reopen a
report. CLI and MCP reports appear when they use the same data directory.
The dashboard saves to SQLite and generates downloads on demand.

**Report** has JSON and Markdown links above the site review. Check partial
reasons and **Method and limits** before acting. In **Action plan**, expand
**View evidence** to inspect sources and observations. Findings appear by
category, highest severity first. GEO readiness does not establish citation
or visibility.

**Rules** shows 31 site checks and four Google data checks. Expand a title
for severity, category, what the rule checks and why it matters.

## Connect Google

Real Google consent and API reads are **UNVERIFIED** pending Founder testing.
Select **Connect Google**, follow the Cloud Console steps and save the
Desktop client ID and secret. Select **Continue to Google**, choose your
account and approve both read-only permissions within three minutes.
The local callback returns to the property lists. Check the account in
Google’s chooser. These permissions omit email, so the dashboard shows
local connection status and refresh expiry when supplied. If reads fail,
check API access and use **Reconnect**.

Choose either or both properties and select **Save defaults**. For GA4,
enter the corresponding website so GrowthOS can match the exact host.
The property ID alone gives no website. Search Console domain properties
cover the domain and its subdomains. URL properties match the URL prefix.
**Include Google data** starts checked only when all chosen properties match.
Check the names before overriding a mismatch. Google data checks run on
returned measurements. Review report limitations for unavailable data.

**Disconnect** removes the local token and selections. Reconnecting also
resets selections. Saved reports remain. See [Google setup](google.md)
for credential storage, revocation and what Google receives.

## Security and privacy

- The server listens only on 127.0.0.1. Anyone with local access can read
  reports and submit audits. Avoid shared machines, tunnels and port forwarding.
- The server checks Host, rejects foreign POST origins and requires a random
  form token that changes on restart. Missing or `null` Origin is allowed
  with a valid token. A trailing slash on the local origin is accepted.
  For an invalid or expired token, open the printed URL in a new tab and
  submit a fresh form. For Host or Origin mismatch, check the HTTP scheme,
  numeric address and port. The terminal logs only the rejection reason.
  Report text is escaped and the browser policy blocks scripts and framing.
- The dashboard uses the CLI URL normalizer and crawler safety checks.
  It always respects robots.txt. Audit public pages only.
- Configuration loads at startup. Restart after editing growthos.toml.
  Enabling AI can incur fees and sends site samples, business details and
  findings to the configured provider. See the [README](../README.md) for
  the exact payload. Keep credentials out of URLs and site content.
- Protect the configured data directory and downloads. Reports may contain
  contact details, page text, URLs and private analytics.
