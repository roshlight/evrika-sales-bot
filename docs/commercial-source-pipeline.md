# Commercial source pipeline

The GET-only pipeline captures public pages without executing JavaScript, logging
in, submitting forms, or purchasing anything. `PW_HSS_MAIN` is the Russian
homepage; `PW_HSS_PAY_CATALOG` is `https://pay.hss.center/catalog.php`. The latter
is JSON with explicit RUB `yearPrices`. `config.js` is never fetched or stored.

`public_prices` is an intermediate confidence level: an exact public display
price cross-verified against both sources, with a mandatory contract caveat.
It does not establish the complete service contract, discounts, payment schedule,
or a customer's final payable amount. Full contractual `offers` remain separate.

## Refresh and review

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/sync_commercial_catalog.py
```

Routine refresh renews existing approved IDs only when market, currency, grade,
academic year, tariff, amount, condition key, caveats and duration still match.
It updates `verified_at`, `revalidate_after` (seven days), and capture/hash
provenance. Both source references, including the payment catalog's hash and JSON
locator, remain in each public record. Missing, changed, conflicting or newly
discovered records become `needs_review`, `quote_eligible=false`. Matching full
offers from the approved public route can renew their price evidence; public
observations cannot create complete contractual offers.

Initial approval of known cross-verified public prices is an explicit operation:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/sync_commercial_catalog.py --approve-public-prices
```

This enables `public_price_publication_enabled`, approves the two source IDs,
and sets `freshness_max_age_hours=168` in the candidate. Unknown tariff names,
single-source prices, unknown years and conflicts remain non-quotable even in
this mode. `Летний`, `Тест-драйв`, and `Юридическая консультация` stay observations.
The homepage's graduate `Базовый` variant is explicitly compared with `Базовый
без ГИА`; `Персональный с ГИА` is never silently equated with `Персональный`.

Artifacts in `reports/commercial/`: exact content-addressed HTML/JSON captures,
source manifest, parsed cards, terms evidence, candidate, semantic diff, and a
51-combination audit table covering both academic years. The same audit is
written to `reports/commercial_source_audit.md`. Observation records retain
explicit payment-catalog years; missing homepage years remain unknown.

Failed sources retain bounded retry diagnostics and return a nonzero exit code.
The fetcher tries each URL up to three times, then one serial retry pass for
failed URLs. It rejects responses over 25 MB. Failed required price sources
cannot renew public records. Inspect all errors before publication.

## Atomic publication

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/update_commercial_catalog.py `
  --candidate reports/commercial/candidate_catalog.json --dry-run

$candidate = 'reports/commercial/candidate_catalog.json'
$hash = (Get-FileHash $candidate -Algorithm SHA256).Hash.ToLowerInvariant()
.\.venv\Scripts\python.exe -X utf8 scripts/update_commercial_catalog.py `
  --candidate $candidate --expected-sha256 $hash `
  --history-dir reports/commercial/publication_history `
  --note 'Reviewed cross-source RU public prices; contractual conditions remain manager-confirmed'
```

The installer validates both catalogs, rejects synthetic fixtures, preserves
exact prior bytes and append-only journals, locks publication and atomically
replaces the target. `--history-dir` is optional; without it history goes to
`knowledge/commercial/commercial_catalog_history/`. Existing histories are never
removed. A prepared-only journal after a crash must be reconciled with the
actual catalog hash before retrying.

## Daily operation and tests

A Windows Task Scheduler daily trigger can run the ordinary sync command with
the repository as working directory. Prevent overlapping runs and cap execution
at 30 minutes. Scheduling is documented, not installed. Routine scheduling must
omit `--approve-public-prices`; installation remains a separate explicit step.
Do not put secrets, sessions or client data in task arguments or logs.

```powershell
.\.venv\Scripts\python.exe -m pip install jsonschema
.\.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_commercial_source_pipeline.py
```

The strict fixture check uses JSON Schema Draft 2020-12. The isolated synthetic
fixture uses the requested December 1 timestamps, seven-day revalidation and
December 31 expiry. It cannot be published by the installer.
