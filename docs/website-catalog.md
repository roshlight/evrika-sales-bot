# Public website tariff snapshot

Captured **2026-11-25 14:58:12 UTC** from `https://www.edpalm-school.online/`.
Raw HTML: 15,965,858 bytes. The SHA-256 of the decoded UTF-8 snapshot is stored
on every record. Only public homepage HTML was fetched; no customer data,
Telegram, paid LLM, credentials, checkout or private source was accessed by this importer.

Snapshot SHA-256: `abb195061beaf3e36e5768e214d30233de27e821d0b0d1de627e29ffc06d8f24`.

`knowledge/product_catalog.json` contains **43 grade/variant records**:
37 directly usable public price observations and 6 source records whose duplicate
cards disagree. The source catalog preserves those six records as null plus evidence;
the runtime retriever applies the temporary duplicate rule described below.
`approval_status=approved` satisfies the existing retriever interface, while
`approval_scope=user_authorized_public_website` states exactly what was authorized.
It does **not** mean that the school individually approved a quote or an offer.
All `academic_year` values are `null`: these tariff cards do not specify one.
The capture date must not be used to invent a school year or a validity period.

## Structural evidence

The importer uses stdlib `HTMLParser`, not flattened page order. For each
`role=tabpanel`, its `aria-labelledby` resolves an actual `role=tab` with a
numeric class label. The tab's `aria-controls` must identify a descendant panel
container. Tariffs are only taken from `role=listitem` cards inside that panel.
Each record retains tab ID, grade label, panel ID, card ID, title/price/description
quotes and observed educational-service quotes. Script/style/SVG text is excluded.

These are the actual two sets of panel IDs in the capture:

| Class | First layout panel | Second layout panel |
|---|---|---|
| 1 | comp-mrp96msr | comp-msm153895 |
| 2 | comp-mrt0xfkl | comp-msm1539k |
| 3 | comp-mrt0ytff | comp-msm153an |
| 4 | comp-mrt0z2r9 | comp-msm153bp |
| 5 | comp-mrt0zap7 | comp-msm153cy |
| 6 | comp-mrt10p9s | comp-msm153e0 |
| 7 | comp-mrt114hc | comp-msm153f2 |
| 8 | comp-mrt11de7 | comp-msm153gb |
| 9 | comp-mrt12ih4 | comp-msm153hc |
| 10 | comp-mrt190k6 | comp-msm153jm |
| 11 | comp-mrt18ra8 | comp-msm153if |

The rendered DOM places the class-11 panel before class 10 in both sets.
Inferring grades from page text order would therefore give wrong results.
Both layouts are inspected even when tabs have `aria-hidden=true`; that flag
means an inactive tab and does not make its prices irrelevant.

## Price mapping

All amounts below are **USD per year**, not rubles or monthly fees. May/August
are the stated access variants, not inferred payment schedules.

| Class | Базовый through May / August | Классный | Персональный |
|---|---|---|---|
| 1 | 150 / 200 | 920 | 3500 |
| 2 | 220 / 260 | 920 | 3500 |
| 3 | 220 / 260 | **from 920** | **from 3500** |
| 4 | 220 / 260 | 920 | 3500 |
| 5 | 260 / 300 | 1100 | 3500 |
| 6 | 260 / 300 | 1100 | **3500†** |
| 7 | 260 / 300 | 1100 | 3500 |
| 8 | 320 / 360 | 1200 | **3500†** |
| 10 | 320 / 360 | 1200 | 3500 |

| Class | Базовый без ГИА | Базовый с ГИА | Классный с ГИА | Персональный с ГИА |
|---|---|---|---|---|
| 9 | 360 | **1600†** | **1900†** | 3500 |
| 11 | not observed | **1600†** | **1900†** | 3500 |

The six source-catalog records still have `price=null`, `price_qualifier=null`,
`price_status=conflicting_public_cards`; both observed amounts remain in
`evidence`. **Temporary runtime rule (†):** for duplicate cards of the same exact
tariff variant, the retriever selects the highest numeric observed price. It returns
`price_status=temporary_duplicate_max`, duplicate provenance/count and a warning
that the price comes from a public snapshot and is not an individually confirmed
offer. Groups containing no numeric observation remain unknown. This rule was
requested for the known duplicated website cards until the source is corrected;
it is not a general policy for resolving arbitrary or official-condition conflicts.

For class 3 Классный, one layout says exact 920 and another says **от 920**.
The numeric amount is consistent; `price_qualifier=from` conservatively preserves
the restriction, and `qualifier_disagreement=true` records the difference.
Both class-3 Персональный cards say **от 3500**. The importer normalizes
`$3 500`, nonbreaking spaces and zero-width/NUL text artifacts.

## Descriptions and services

Consistent card descriptions and a limited set of educational services are
retained. Examples include access to the platform, preparation exercises,
curriculum and digital library for Базовый; live mentoring, organizational
curator, assignment checking and additional classes for Классный; personal
education manager and individual program for Персональный.

Services are the **intersection** of the duplicate cards, not an unverified
union. The catalog is deliberately a verified subset, not an exhaustive promise
of the package contents. An inherited “everything from another tariff” claim is
not expanded, and career guidance explicitly limited to classes 8–11 is not
attached to younger classes.

Additional inconsistencies:

- Классный for classes 2, 3 and 8 has the school/mentors description in one
  layout and the personal-route/manager description in the other. Its
  `description=null`, `description_status=conflicting_public_cards`; consistent
  services and price remain usable.
- Классный class 5 has the class-service list in
  `comp-mrt0zaq7__item-j9ples3e`, but personal-manager services in
  `comp-msm153d44__item-j9plerjk`. Its common service subset is empty;
  `services_status=intersection_only_due_to_conflict` makes this explicit.
  Both observed service lists are preserved in evidence.
- The class-4 Базовый button links to a slug containing class 3, and the
  class-10 Классный details button points to `/bazoviy`. Therefore links were
  not used to infer grades or published as verified checkout links. Only the
  audited homepage URL is exposed as the source.

Marketing/legal claims about acceptance, guaranteed certificates, exam venues,
recognition, licenses, worldwide university access, camera-free examinations,
enrollment eligibility and performance are not imported as operational facts.
Descriptions saying “with enrollment” remain public descriptions of a service,
not a promise to enroll a particular child. Deadline and admission rules require
separate verification. This import does not establish any exam delivery mode.

## Retrieval contract and limits

Named Russian tariff queries now narrow results even with a grade filter. Explicit
broad list-price intent together with a grade disables only lexical narrowing across
catalog terms, while grade, tariff family, service, GIA, access month and academic
year filters remain in force. Duplicate prices are resolved per exact variant as
described above.
Explicit numeric classes, May/August and with/without-ГИА variants also narrow
the search. Public content is searched without provenance IDs/timestamps so a
metadata match cannot make an unknown product appear known. Generic price
queries remain possible. Explicit school-year filters and years in query text
do not match the unknown school year in this snapshot.

`verified_fact_found` means that at least one usable product fact was found;
a consistent description/service can satisfy it even when price is unknown.
`verified_price_found` separately indicates a usable nonconflicting public
price. A public record with neither price nor usable description/services is
not returned as a verified fact. `test_only` and draft records stay excluded
unless the existing explicit test-fixture option is enabled (drafts stay excluded).

**Runtime integration:** tool responses expose only usable public fields and
source URLs; audit quotes, contradictory observed amounts, DOM IDs and hashes
stay outside model context. At the user's request, monetary and URL suppression
of final model answers has been removed. Known prices remain available, and
duplicate-card maxima are provided with a caveat; groups with no numeric observation
remain unknown. The model is instructed to respect the duplicate-source warning and
describe it as a public snapshot, not an individually confirmed quote. Runtime does not
replace a price answer with a generic verification message.

**Remaining limit:** runtime does not validate the model's monetary claims or
URLs. Factual accuracy, currency, annual period and “from” qualifiers depend on
model adherence to retrieved evidence and require dialogue evaluation. Privacy
and internal-detail filters remain separate. The latest real synthetic grade-9
campaign timed out after 60.03 seconds without a final answer; it did not confirm
successful live-model tariff behavior.

## Reproduction

Fetch a new public snapshot (no extra dependencies):

```powershell
.venv/Scripts/python.exe scripts/import_school_catalog.py --authorize-public-website
```

That flag is only appropriate with the user's authorization to use public
website tariffs. Without it records are drafts, not retrievable facts.

Reproduce this exact capture from the local HTML retained outside the repository:

```powershell
.venv/Scripts/python.exe scripts/import_school_catalog.py --html C:/Users/amira/AppData/Local/Temp/opencode/edpalm-site.html --retrieved-at 2026-11-25T14:58:12.156412+00:00 --authorize-public-website
.venv/Scripts/python.exe -m pytest tests/test_school_catalog.py tests/test_knowledge_and_memory.py -q
.venv/Scripts/python.exe -m pytest -q
```

The parser fails closed on missing tab relationships, ambiguous card structure
or unfamiliar price syntax. Output is assembled before replacing the catalog.
Local HTML requires its actual timezone-aware capture timestamp. This is an
explicit snapshot importer, not an automatic freshness service.

The former production-catalog-empty assertion in `test_catalog_isolation` was
changed only to assert no facts for an unknown product. Its fixture/draft
isolation assertions remain intact. New tests cover DOM ordering, variant
merging, conflicts, qualifiers, source provenance, Russian search, unknown
years and fixture isolation; they perform no network calls.

Initial targeted test result: **79 passed**; initial full suite: **140 passed in 26.21s**.
Additional audited-mapping checks were then added (see final run below).
System `python -m pytest` failed
because that interpreter has no pytest; use the existing project `.venv`.

Final regenerated catalog + full-suite run: **153 passed in 9.57s** using
`.venv/Scripts/python.exe -m pytest -q`. No network calls were used by the tests.
Rebuilding from the retained HTML and comparing the full parsed JSON produced
an identical catalog. Scoped files have no trailing-whitespace defects.

Integration update: `.gitignore` now permits the authorized public
`knowledge/product_catalog.json` for project delivery. Private source and session
ignore rules remain in place. No commit or external publication was performed.
Earlier runtime revisions tested price suppression; those semantics were later
removed and their tests replaced with projection and answer-pass-through checks.
Latest independent whole-project verification, including timeout recovery:
**217 passed in 9.61s**, offline with synthetic LLM/Telegram clients.
