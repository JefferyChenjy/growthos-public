# GrowthOS 0.1.0 release notes

GrowthOS 0.1.0 is the initial public release: a local-first, evidence-driven
growth audit engine. Point it at a URL and it crawls politely (robots-aware,
50-page / depth-3 default budget), runs its rule catalog across technical,
content and conversion checks, and produces a prioritized action plan as
JSON, offline HTML and Markdown. Optional read-only Google Search Console and
GA4 connectors add measured first-party evidence; an MCP server exposes the
same audit to AI clients. Rules-only mode is the default — no model, account
or paid API is required.

## Verified for this release

- Test suite passes on Linux with Python 3.12; Ruff clean.
- Synthetic test sites across seven markets (transport, e-commerce, local
  services, restaurant, SaaS, real estate, education): clean variants report
  zero findings; broken variants detect all planted defects with no false
  positives, and action ranking is stable across runs.
- Runtime dependency licenses pass the project license gate
  ([details](validation/licenses.md)).

## Known limitations

- Live Google Search Console / GA4 authorization and API compatibility are
  not yet verified against a real property; connector behavior is covered by
  synthetic fixtures.
- Local small-model analysis quality is unverified; AI analysis is opt-in
  and no default model is selected.
- Windows distribution is blocked by a dependency license review
  (pywin32 LGPL).
- Synthetic-site scores prove detection of known planted defects, not
  accuracy on arbitrary real sites.
- No PyPI package yet; install from source (see README).

## Reporting issues

Bugs and feature requests: https://github.com/JefferyChenjy/growthos-public/issues
Security reports: see [SECURITY.md](../SECURITY.md).
