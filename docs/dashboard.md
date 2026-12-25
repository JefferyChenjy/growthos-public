# Local dashboard

DRAFT v0.2.0 · 2026-12-25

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
Select **Run audit** once and wait for the report. The request stays open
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
for severity, category, what the rule checks and why it matters. To collect
Google measurements use the [connector CLI](google.md).

## Security and privacy

- The server listens only on 127.0.0.1. Anyone with local access can read
  reports and submit audits. Avoid shared machines, tunnels and port forwarding.
- The server checks Host, rejects foreign POST origins and requires a random
  form token that changes on restart. Reload old tabs after restarting.
  Report text is escaped and the browser policy blocks scripts and framing.
- The dashboard uses the CLI URL normalizer and crawler safety checks.
  It always respects robots.txt. Audit public pages only.
- Configuration loads at startup. Restart after editing growthos.toml.
  Enabling AI can incur fees and sends site samples, business details and
  findings to the configured provider. See the [README](../README.md) for
  the exact payload. Keep credentials out of URLs and site content.
- Protect the configured data directory and downloads. Reports may contain
  contact details, page text, URLs and private analytics.
