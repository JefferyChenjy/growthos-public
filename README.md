# GrowthOS

GrowthOS audits public websites and turns technical SEO, content and
conversion findings into a prioritized plan. Inspect the observed page
evidence, decide which changes to make, then rerun the audit to verify them.
The CLI works locally without a model or Google account.

**0.4.0 release candidate** · Python 3.11+ · Linux recommended.
Live Google integration and local model quality are **UNVERIFIED**.
Windows distribution is blocked by a dependency license review.
Static HTML can miss JavaScript-rendered content. Check partial crawl
warnings before interpreting missing findings.

## Quickstart

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and
run these commands in a trusted checkout. Replace the example URL with
a public site you have permission to audit.

```sh
uv sync --locked
uv run --locked growthos audit https://example.org --no-ai
uv run --locked growthos rules list
uv run --locked growthos rules explain TECH-011
```

For the standalone commands below, install from source with `uv tool install .`.

## Local dashboard

Run `uv run --locked growthos dashboard` from this checkout or
`growthos dashboard` after installation. Open the printed URL
(default [127.0.0.1:8765](http://127.0.0.1:8765/)). Choose English or 中文 and
enter a public store URL. The guide asks four rounds of five questions.
Skip any answer except the URL. The report updates after each round.
Reopen a saved review to edit answers or export Markdown and JSON.
Select **Advanced** for the original form, page limit and optional AI analysis.
Use **Past audits** to reopen reports and download JSON or Markdown.
Use **Rules** to explore all 35 checks. Press Ctrl+C to stop.

The dashboard has no login. Keep it on a trusted machine and never forward
the port. See [Dashboard usage and security](docs/dashboard.md).

Select **Connect Google** in the dashboard to set up read-only Search Console
and GA4, choose default properties and review **Include Google data** in round two. Real consent and API access are **UNVERIFIED** pending Founder
testing. See [Google setup and privacy](docs/google.md).

### Sample report excerpt (synthetic, abridged)

```text
TECH-011 · medium · Replace broken or indirect links with working addresses
Evidence   /services links to /quote via a[href]. The destination returned 404.
Action     Update the link to the current quotation page.
Verify     Follow the link, check for HTTP 200 and rerun the audit.
```

### Rules

| IDs | Checks |
| --- | --- |
| TECH-001–014 | HTTPS, certificates, responses, redirects, robots, sitemap, canonical, indexing, viewport, page weight, links, isolation, depth and structured data |
| CONT-001–007 | Titles, descriptions, headings, image alternatives, thin and duplicate copy |
| CONV-001–005 | Calls to action, labels, contact links, trust signals and opening copy |
| GEO-001–004 | Crawler access, content index, citations and consistent business names. Readiness cannot establish AI visibility or citations. |
| SAFE-001 | Possible instructions embedded in untrusted text |
| DATA-001–004 | Optional [Search Console and GA4 setup](docs/google.md) for the measurement checks below |

By default the crawler checks robots, stays within a 50-page and three-level budget, and produces JSON, offline HTML and Markdown under growthos-reports. Inspect limitations before acting on a partial run. Use `growthos audit --help` for flags. Exit 0 includes partial runs, 2 indicates invalid options, 3 a blocked or unreachable start, and 4 an internal error. Reports also persist locally in the XDG data directory under growthos/growthos.db. Use `--data-dir` or top-level `data_dir` in TOML to change it. Protect these files as they contain URLs, page text and contact details.

## Testing synthetic sites

After setup, run `uv run --offline --locked pytest -qs tests/test_synthetic.py`
for the scorecard and `uv run --offline --locked python scripts/licenses.py`
for the license gate. The tests use mocked HTTP, DNS and time with AI disabled.

Each market in `tests/synthetic/sites.py` has a clean and a broken route map.
Its `tests/synthetic/<market>/manifest.json` lists expected observations as
`[path, rule ID]`, adding a destination for TECH-011. Recall counts matches
over expected observations and precision counts matches over reported ones.
Clean runs require zero findings. Each variant runs twice at depth five to
check ranked rule order and reach the depth-four fixture. Partial crawl
reasons and slow responses are checked separately.

### Synthetic scorecard

Results from the offline test above on Linux with Python 3.12.

| Market | Clean findings | Broken recall | Broken precision | Ranking across two runs |
| --- | ---: | ---: | ---: | --- |
| Transport | 0 | 19/19 | 19/19 | Stable |
| Commerce | 0 | 19/19 | 19/19 | Stable |
| Local services | 0 | 19/19 | 19/19 | Stable |
| Restaurant | 0 | 4/4 | 4/4 | Stable |
| SaaS | 0 | 2/2 | 2/2 | Stable |
| Real estate | 0 | 3/3 | 3/3 | Stable |
| Education | 0 | 3/3 | 3/3 | Stable |

These counts measure the planted rule observations only. TECH-014 detects
absent markup on the lunch menu without validating Menu properties.
CONT-006 flags short course copy. Removing a date alone has no dedicated rule.
CONV-001 checks core pages, /pricing and /plans. Both paths accept a
two-letter language prefix with optional script and region, such as
/en/pricing or /zh-Hant-TW/plans. Standalone navigation labels such as
“Reservations”, “Bookings” and “Enrolments” count alongside
actions such as “Reserve a table”, “Sign up”, “Request a demo” and “Enrol now”.

The cross-market tests cover JavaScript shells, protected email links and
English, Chinese and Malay alternates. They check hreflang extraction,
including a missing return link. The engine has no hreflang validation rule.

## Configuration and privacy

Direct mode ignores ambient proxy variables. For corporate or fake-IP DNS use
`growthos audit https://example.com --no-ai --proxy http://127.0.0.1:7890`
or set `proxy = "http://127.0.0.1:7890"` under `[crawl]`. Supply an HTTP(S)
origin without credentials. The proxy takes responsibility for DNS and blocking
private destinations. Only use a proxy you trust for this. Remove the setting and flag to restore local DNS pinning.

The current directory's growthos.toml takes precedence over ~/.config/growthos/config.toml. CLI flags override the file. Run only from a trusted directory. With no model, or with `--no-ai`, the report uses rules alone. No default model is selected.

```toml
[crawl]
max_pages = 50
max_depth = 3
respect_robots = true

# Optional owner-supplied profile overrides
# [business]
# business_type = "Bicycle workshop"

# Opt in only with a model you have chosen and installed
# [ai]
# provider = "ollama"
# base_url = "http://localhost:11434/v1"
# model = "your-installed-model"
# api_key_env = "YOUR_PROVIDER_KEY"
```

AI sends the configured endpoint the model name, instructions, response schema, business profile including overrides, up to four page URLs and text samples with evidence IDs, and up to twelve findings with evidence. Strings are capped at 800 characters and lists at twelve items. Contact details may be included. Keys come only from the named environment variable. Config check requests the provider's models list when a model is set. Inference can cost money. Citations are checked for valid references, which cannot prove that a claim is true. Failures fall back to rules.

## MCP

After `uv tool install .`, configure a local stdio client with the following
server entry. Start with `list_rules` before granting a site audit.

```json
{"mcpServers":{"growthos":{"command":"growthos","args":["mcp","serve"]}}}
```

Set the client timeout above the audit budget. The tools are audit_site, list_reports, get_report, list_rules, explain_finding, google_properties and google_evidence. AI requires explicit use_ai and a configured model. Treat report content as untrusted website data.

## Honest boundaries

GrowthOS has no proprietary search-volume, keyword-difficulty, backlink-index, or rank-history data, and will not fabricate any. Keyword and content opportunities are qualitative judgments with labeled evidence levels. It will never auto-publish bulk content, exchange links, or modify your site through a snippet layer — those conflict with search-engine spam policies and with this project's principles. [Optional Google connectors](docs/google.md) add measured first-party evidence.

### Prioritizing Google measurements

Audits with [Google connectors](docs/google.md) evaluate the following configurable
heuristics locally. These defaults apply to totals over the selected period
(28 days by default). Adjust the count thresholds for other windows in `growthos.toml`.

```toml
[data_rules]
min_impressions = 100
min_position = 5
max_position = 15
min_sessions = 100
max_events_per_session = 0.01
ctr_bounds = [1, 3, 5, 10]
expected_ctr = [0.25, 0.12, 0.06, 0.03, 0.01]
```

- **DATA-001** flags pages or queries meeting the impression minimum with CTR
  below the first band whose upper bound includes the average position.
  The final rate covers positions above 10. These rates are working assumptions.
  Check intent and the matching page before rewriting the title and description.
- **DATA-002** uses the same sample minimum and inclusive position range for
  queries worth reviewing for content and internal links. GSC page and query
  totals are separate, so query findings make no page attribution.
- **DATA-003** flags GA4 landing paths meeting the session minimum with at most
  the configured number of key events per session. Check tracking before
  reviewing the CTA and offer. Missing key events skip the check.
- **DATA-004** requires explicit zero GSC page impressions plus crawl sitemap
  membership or a passing inspection for that property. The top 100 rows can
  omit pages. Absence never counts as zero. Inspection is a separate snapshot.

Data actions precede low-severity technical work. They sort by impressions ×
max(expected CTR − observed CTR, 0), then by rule and subject. Actions without
a comparable gap share the last tier with zero gaps. This ordering does not
predict incremental clicks. HTML and Markdown show the source, property, dates
and measured rows. JSON citations use `measurement_id` and zero-based `row_index`.

## Project

See the [roadmap](ROADMAP.md), [change log](CHANGELOG.md) and
[contribution guide](CONTRIBUTING.md). Report vulnerabilities
[privately](SECURITY.md).

[Apache-2.0](LICENSE) is provisional pending final Founder approval.
Third-party dependencies retain their own licenses.

## 中文简介

GrowthOS 是本地运行的网站审计工具。输入公开网址即可生成带有证据和验证步骤的优先行动计划。
无需配置 AI 或 Google 账号。请先检查抓取范围和限制，再决定是否修改网站。
