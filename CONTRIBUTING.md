# Contributing to GrowthOS

Read the [code of conduct](CODE_OF_CONDUCT.md) and [security policy](SECURITY.md).
Discuss new features or dependencies in an issue first. Use a focused branch
and explain the user problem, evidence, risks and verification in your PR.

Use Linux, Python 3.12, uv and the OpenSSL CLI. From a trusted checkout run

```sh
uv sync --locked
uv run --offline --locked pytest -q
uv run --offline --locked ruff check src tests scripts
uv run --offline --locked python scripts/licenses.py
uv build
```

Add a regression test for a fix. For rules include clean and broken synthetic
fixtures, evidence references and expected verification steps. Run
`uv run --offline --locked pytest -qs tests/test_synthetic.py` for the scorecard.
Keep CI offline during tests. Mock external services and preserve crawler safety,
robots handling, opt-in AI and citation checks.

Never submit live reports, credentials or personal data. For approved dependency
changes pin exact versions, update uv.lock and the [runtime inventory](docs/validation/README.md),
and document license evidence in the decision log. Update public docs and
CHANGELOG.md when behavior changes. Maintainers review before Founder approval.
