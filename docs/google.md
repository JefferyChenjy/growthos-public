# Read Google evidence locally · DRAFT v0.3.0 · 2026-12-26

Skip these steps for ordinary audits. Use a trusted computer with POSIX file
permissions. Live setup is **UNVERIFIED**. During a future authorized trial,
record elapsed setup time, the last successful step and any consent or
permissions obstacle locally. Do not record keys or callback URLs.

## Dashboard

Open [Connect Google](dashboard.md#connect-google) in the local dashboard
for guided setup. Real Google consent and API calls are **UNVERIFIED**
until the Founder tests with an authorized account. The wizard and CLI
share the two read-only scopes and token file. The wizard stores the desktop
client in a separate `client.json` beside the token, both mode 0600 in a
0700 directory. Defaults live with the token. Disconnect deletes the token
for both interfaces. Delete `client.json` to forget the saved client and
revoke the grant in Google Account to end provider access. Service accounts
are CLI-only in this setup. Unset the service variable before starting
the dashboard to use interactive login.

## CLI

1. Sign in to [Google Cloud](https://console.cloud.google.com/) and create
   or select a project. Under APIs & Services → Library, enable Google Search
   Console API, Google Analytics Admin API and Google Analytics Data API.
   Stay within free quotas. No paid service is needed.
2. In Google Auth Platform configure Branding (app name and support email)
   and Audience. For external testing add yourself as a test user. In Data
   Access choose only `https://www.googleapis.com/auth/webmasters.readonly`
   and `https://www.googleapis.com/auth/analytics.readonly`.
3. Under Clients create a **Desktop app**. Download its JSON outside the
   repository and reports. Keep it private. Run the commands below on the
   same computer as your browser. Open the printed link within three minutes
   and choose an account that can view the properties. Review both scopes.
   Testing-mode consent can expire. Repeat login if necessary.

```sh
chmod 600 ~/private/client.json
growthos google-login ~/private/client.json
growthos google-properties gsc
growthos google-properties ga4
```

Alternatively, after step 1 create a service account under IAM & Admin,
grant no project roles, and download its JSON key if your organization
permits it. Ask the property owner to add its email in Search Console
Settings → Users and permissions and Analytics Admin → Property access
management (Viewer). Start with restricted access. Some inspections may
be unavailable. Skip login and set this environment variable in the shell
or trusted MCP server environment before listing properties.

```sh
chmod 600 ~/private/service-account.json
export GROWTHOS_GOOGLE_SERVICE_ACCOUNT="$HOME/private/service-account.json"
```

The variable takes precedence. Unset it to resume user login. The local
refresh token and client details live in `~/.config/growthos/google/token.json`
(or under XDG_CONFIG_HOME), mode 0600 inside a private directory. Access
tokens stay in memory. To disconnect, revoke access in Google Account and
delete that file, or revoke the service key and remove property access.

## Audit

Replace the example identifiers with the matching entries from the lists.
Either property flag works alone. The operator chooses the association
between site and property. Dates are inclusive in each provider's reporting
timezone. Defaults cover 28 days ending three days before today (UTC).

```sh
growthos audit https://example.org --no-ai \
  --gsc-property sc-domain:example.org --ga4-property properties/123 \
  --start-date 2026-10-01 --end-date 2026-10-28
```

Google receives authorization requests, property identifiers, dates,
dimensions and metric names. Search Console also receives up to five
distinct top page URLs for inspection. Search queries and pages are separate
top lists by clicks. Sitemaps and inspections describe current status.
GA4 returns separate channel and landing page lists by sessions with total
users and key events (formerly conversions). Each analytics list requests
up to 100 rows. Do not sum overlapping users or infer totals from top rows.
Missing data stays absent. Check report limitations for failed reads.

Reports and local storage can contain sensitive search terms and URLs.
No telemetry or connector rows go to the audit AI. Only connect trusted
MCP clients, which can read reports and request accessible properties via
`google_properties(source)` and `google_evidence(source, property, start_date,
end_date)`. Use gsc or ga4 as source. Dates are optional.
