# Local dashboard

DRAFT v0.4.0 · 2026-12-26

## Start and stop

From a trusted checkout, run `uv sync --locked` and then
`uv run --locked growthos dashboard`. With GrowthOS installed, run
`growthos dashboard`. Open the printed address in a browser on the same
machine. The default is http://127.0.0.1:8765/. If that port is busy,
try `growthos dashboard --port 9000` or use `--port 0` for a free port.
Leave the terminal open. Press Ctrl+C to stop the server.

## Guided review

Choose **中文** or **English**. The conversation appears on the left and
the report on the right. On small screens use **View report** to jump below
the questions. The guide works without scripts, Google or AI.

1. **Your business** asks for a public URL and four optional choices.
   Use **Fill in an example** to prefill a sample URL and product type. No crawl starts until you choose
   **Check my site**. Use only public pages without private URLs, credentials
   or query strings. The configured crawl limits apply and robots.txt is
   respected. Check the business profile and site health against the page
   evidence. The guide leaves business overrides from the config out of this crawl.
2. **Customer sources** asks where visitors arrive from. To add read-only
   measurements, open **Connect Google**, save matching properties and
   reload this round before answering. Check **Include Google data**.
   The guide displays the first row of each available traffic dataset,
   labeled with its date range and measurement ID plus zero-based row index.
   A missing dataset cannot establish zero traffic.
3. **Buying journey** compares perceived obstacles with conversion findings.
   Choices about trust, contact and checkout help select relevant checks.
   These signals cannot establish why a visitor left.
4. **Your priorities** orders up to three existing actions. Critical issues
   come first. Goal, time and budget constraints, editing skills and chosen
   areas of focus break ties before the original audit rank. Expand evidence,
   follow the steps and verify changes yourself. The optional AI follow-up
   sends only a mapping of evidence IDs to rule IDs with a fixed prompt
   to the configured provider. It may incur fees. Only a supplied ID can
   select an action for a fixed verification question. No model prose is
   displayed. Advanced mode retains its separate AI analysis option.

A locked block awaits its round. Analyzing pages refresh automatically.
Done means that the block has evidence. Insufficient data means the guide
cannot substantiate a result. Open **Full audit** to review crawl limits,
partial results and the original action ranking. The guide and its summaries
are bilingual. Source text, original audit details and connector setup keep
their original language.

**Resume a review** lists the latest 50 saved sessions in the local SQLite
database. Each submission saves the round. An interrupted round can be
retried. Editing reopens later rounds with previous answers available for
confirmation. Editing the first round reruns the crawl. Reconfirm optional
Google and AI use when repeating their rounds. Markdown and JSON include
the underlying audit and may contain sensitive URLs or analytics. Keep
them private.

**中文快速开始** 在主页选择中文，填写公开商店网址，其他问题均可跳过。
第一轮提交后开始抓取。第二轮可选择连接 Google，第三轮检查购买流程，
第四轮根据目标和资源排列行动。展开证据核实结论。返回主页可继续分析，
也可导出 Markdown 或 JSON。数据不足不代表没有流量或转化。

The ten-minute unaided completion target is **UNVERIFIED**. Test with a
first-time merchant, time the path from opening the guide to reviewing
the plan, and record any step that required assistance.

## Advanced mode

**Advanced** shows a pale green form above the history table. Enter a public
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
