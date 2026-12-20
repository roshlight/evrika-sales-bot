# Commercial catalog source and implementation report

**Evidence date: 2026-11-29.** The local supplied snapshot is dated 2026-11-29. On this date, ordinary HTTP text fetches were also made of the three URLs documented below. Their public content was returned successfully; this is a one-time page observation, not school approval or an endorsement that a customer is eligible for a displayed amount.

## Supplied evidence

`EdPalm_RAG_Lab/EdPalm_RAG_Lab/edpalm_rag_v1/edpalm_rag_v1/commercial.md` states that the companion `commercial_data.json` contains eight page observations and zero active publishable offers. All eight records are `observation_only` / `quote_eligible=false`; they have unresolved year, duration, full service scope, currency/contract, price eligibility, or validity. The two international `$` observations do not establish ISO currency. Runtime price publication is disabled and there are no approved price-source IDs. The entries must not be repeated as offers.

Source URLs recorded in that dataset include:

- Russian graduation cards: https://hss.center/graduates (source ID PW04).
- International product cards: https://www.edpalm-school.online/product-page/классный-2-класс (PW10), https://www.edpalm-school.online/product-page/классный-8-класс (PW11), and https://www.edpalm-school.online/product-page/базовый-с-гиа-9-класс (PW12).
- Qualified public statements are recorded against https://hss.center/ (LW11), https://www.edpalm-school.online/vipusknik (LW19), https://hss.center/longrids/matkapital-oplata (LW06), and https://hss.center/legal/dogovor-platnyh-uslug.pdf (LW05). The supplied record itself says these do not constitute individual prices, payment schedules, or applicable financing terms.

The two fetched international product pages displayed respectively `$920.00` and `$1,200.00`, exposed year choices `2026/2027` and `2027/2028`, and showed a purchase flow with required student details. These observations do not settle the selected year, currency ISO code, all contract/service scope, or individual eligibility, so they do not create offers. The fetched Russian homepage showed tariff selection by class, two-year discount advertising, 0% installment/no-overpayment language, family/group discounts, and matcapital messaging; it did not disclose a complete applicable offer/payment schedule in the returned text. The supplied data records the specific eight observations and detailed provenance; this additional fetch does not amend that diagnostic catalog. See also `commercial.md` sections 1, 7–9 and 12.

## Implementation contract

- `app/commercial/catalog.py` validates catalog structure (including Draft 2020-12 schema if `jsonschema` is installed), insists on the eight non-quotable observations, and only selects active, explicitly authorized, verified, fresh offers with exact known request scope and complete essential applicability fields. It returns a minimized projection and checks monetary claims only against the selected set. No raw observations enter that projection.
- No current offer, promotion, payment plan, or matcapital policy is present. Thus today's selection result is empty and price claim validation fails closed.
- `scripts/update_commercial_catalog.py` is a manual operator-only install tool. A full candidate JSON and nonempty review note are required. It validates the existing snapshot before changing anything, validates candidate first, stages a timestamped prior snapshot and append-only JSONL change entry, then replaces the catalog atomically. It does not fetch, schedule, auto-publish, or contact customers.
- Do not enable daily publishing until the initial school-approved, complete catalog and source owner/freshness threshold are verified. Last known values do not become fresh by re-fetching or re-installing.

## Unresolved before any quote

Approved current price source and owner; applicable school year and full tariff composition; international currency code; duration/access dates; attestation and GIA scope; provider/contract identity; promotion and discount stacking; payment-plan provider and full schedule; matcapital agreement/price matrix; expiry and revalidation threshold. These conditions block publication, not consultation about product features.
