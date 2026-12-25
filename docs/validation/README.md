# Validation

The original two direct runs failed at DNS resolution before robots.txt.
Those attempts establish nothing about site health. Site identifiers and
per-run files have been removed for privacy. D-020 records a separate review.

Use the [offline tests](../../CONTRIBUTING.md) for repeatable checks.
For authorized public pages only, run
`uv run --locked python scripts/record_live_run.py https://example.org --network consumer`.
Keep the generated record private. Verify evidence against the source,
selector, response status and hash. Document partial coverage and false
positives without sharing URLs, contacts or report contents.

[License review](licenses.md) covers the [runtime SBOM](sbom.json).
Regenerate it with `uv export --locked --no-dev --format cyclonedx1.5 > docs/validation/sbom.json`.

On Linux with Python 3.12 the alternate soupsieve 2.10 wheel is absent.
Its downloaded bytes matched the SHA-256 in uv.lock and its METADATA
declared MIT on 2026-12-23. Repeat this check if the artifact changes.
