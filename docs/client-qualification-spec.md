# Qualification and handoff specification

## Qualification state

Qualification is chat-scoped JSON stored in `chat_state.qualification_json`; children and their service requests remain normalized in `children` and `service_requests` (there is no customer table). Merge only explicitly learned facts through `update_customer_context.qualification_updates`, using short string values; preserve unknowns by omitting them rather than guessing.

Recommended fields: `customer_type` (new/renewal), per-child label and current/target grade, goal, service type, academic year, country/timezone, decision timeline, decision participants, constraints, and unresolved questions. Child-specific facts belong in `children_updates` rather than a shared qualification value where possible.

The checklist and conversation sequence derive from sheets 20, 21, 22, 27, 28 and 35. Topic guidance and variants derive from sheets 25, 32 and 33. Content is historical guidance (`current_product_terms_verified=false`), not current commercial terms.

## Product comparison

Compare «Базовый», «Классный» and «Персональный» only against verified needs and approved current catalog records. The skills define qualitative fit only. Do not encode prices, claim unsupported features, or treat a matrix entry as evidence that a product currently exists. Search `search_school_knowledge` before stating current prices or terms.

## Handoff

Ask permission when needed; readiness to buy is not consent. Request handoff only with explicit client consent and a necessary human action. Provide a minimal summary, mark unknown facts unknown, and exclude passwords, one-time codes, payment-card data, identity documents, and unnecessary sensitive details. Do not claim transfer until transport confirms it; after confirmed transfer, pause automatic replies until authorized resumption. Complaints/failures and promised responses take priority over sales; respect refusal.

## Skill selection

`select_base_stage_skill` uses saved `lead_temperature`, `customer_type`, and state completeness; it does not classify customer text with keyword branches. FTS topic candidates are hints only, and the LLM selects topics through `load_sales_skill`. Topic loads include the requested customer-type variants only; stage cards remain compact.
