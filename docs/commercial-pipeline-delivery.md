# Commercial pipeline audit P0/P1 delivery — 2026-12-01

Implemented and published within the assigned parser/sync/installer, catalog,
fixture, pipeline-test and report files. No app code, Telegram, environment
secrets, customer histories or financial records were modified by this work unit.
No Git commit was made.

The final GET-only refresh at `2026-12-01T19:12:33Z` fetched all eight sources
successfully: 85 international cards, 255 Russian observations across five
pages, and 63 terms records. The homepage contains 51 unique Russian
grade/tariff combinations. Each is compared independently with payment catalog
`yearPrices` for 2026/2027 and 2027/2028 in both audit reports.

The installed catalog contains 102 public rows: 82 cross-verified, quotable
public prices and 20 blocked rows for conflicts or missing years. Unknown
payment-catalog products remain observations. Complete contractual offers,
promotions, payment plans and matcapital policies remain empty. Public quotes
carry the manager-confirmed contract caveat; Заочный also carries the mandatory
Moscow-registration condition and annual period. Its 4500 RUB price is confirmed
only for 2026/2027. No config.js or DaData token was fetched or persisted.

Grade 5 verified amounts: Базовый 19500, Базовый весь год 22500, Классный 80000,
Персональный 250000 in both years; Заочный 4500 in 2026/2027. Grade 9/10/11
discrepancies and year restrictions are explicitly retained, without selecting
the higher amount or confusing the Personal + GIA scope with Personal.

The stored synthetic fixture and generator now conform to the embedded strict
offer schema, including duration, GIA, price, conflict, validity and verification
objects. Verified timestamp: `2026-12-01T15:00:00Z`; revalidation:
`2026-12-08T15:00:00Z`; expiry: `2026-12-31T15:00:00Z`; max age: 168 hours.
The installer continues to reject synthetic fixture publication.

Routine sync renews unchanged approved IDs using both source captures and
blocks changed, missing, conflicting or unknown rows. First-time public price
approval requires the explicit `--approve-public-prices` flag. Sync writes a
candidate; publication remains an explicit atomic installer operation.

Actual commands and results:

```powershell
.\.venv\Scripts\python.exe -m pip install jsonschema
# Installed jsonschema 4.26.0 into the existing .venv for strict schema checking.

.\.venv\Scripts\python.exe -X utf8 scripts/sync_commercial_catalog.py --approve-public-prices
# Final run: exit 0; eight sources; errors=[]; captured 2026-12-01T19:12:33Z.
# Two earlier runs exited 1 for supplementary-page TLS EOF failures.
# Bounded serial retry pass added; final capture succeeded.

.\.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_commercial_source_pipeline.py
# 17 passed in 24.50s on the final run, including strict JSON Schema validation, source loss,
# changed/conflicting prices, changed conditions, new tariffs, daily run_sync,
# and publication lock/hash/rename preservation.

.\.venv\Scripts\python.exe -X utf8 scripts/update_commercial_catalog.py `
  --candidate reports/commercial/candidate_catalog.json --dry-run
# Exit 0; strict validation and diff successful.

.\.venv\Scripts\python.exe -X utf8 scripts/update_commercial_catalog.py `
  --candidate reports/commercial/candidate_catalog.json `
  --expected-sha256 a93e0cd7edc7435d4af26f152031b95c5cd9cbb17656c67d2e423af1f7c556d4 `
  --history-dir reports/commercial/publication_history `
  --note 'Authorized audit P0/P1: 51 RU combinations checked; 82 year-specific public prices cross-verified, 20 blocked; seven-day revalidation; final contract conditions require manager confirmation'
# Exit 0; installed hash matches the exact reviewed candidate.
```

Publication SHA-256:
`a93e0cd7edc7435d4af26f152031b95c5cd9cbb17656c67d2e423af1f7c556d4`.
Prior bytes and append-only journals are preserved under
`reports/commercial/publication_history/`. Existing history directories were
left intact. The optional `--history-dir` keeps this work unit's artifacts inside
its assigned scope.

Final verification: installed catalog bytes exactly equal the reviewed candidate;
both audit reports are identical. `git diff --check` passed (only Windows line
ending notices). A scan of all 29 report/capture/history files found no config.js
file or configured DaData/API secret patterns. The fixture was regenerated using
its original isolated evidence set, avoiding copying live public observations
into synthetic test data.

Daily scheduling is documented in `docs/commercial-source-pipeline.md`; no OS
task was installed. This delivery verifies the source pipeline and catalog, not
the separately owned runtime projection or Telegram behavior. Full contractual
scope, individual prices and financial arrangements still require confirmation.
