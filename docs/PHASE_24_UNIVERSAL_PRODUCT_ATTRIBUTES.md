# PHASE 24 — Universal Product Attributes

**Status: complete. One nullable JSONB column, wired end to end. No industry-specific tables, no attribute-definition engine, no data lost.**

Branch: `phase-24-universal-products`, created from `phase-23-farmer-to-seller` (Phase 23 changes confirmed present — `git log` shows `0df1f7c feat: migrate farmer role to seller` as the branch point).

---

## 1. Current Product Architecture

Audited before any change (models, schemas, repository, service, API, frontend, admin, mobile, tests, migrations):

- **Model** (`backend/app/models/product.py`): a single `Product` table, already generic on the fields that matter for the phase brief's example (steel pipe, electronics, clothing) — `name`, `price`, `currency`, `unit` (enum), `available_quantity`, `minimum_order_quantity`, `category_id` (real, self-referencing `ProductCategory` table, not a fixed enum), `images`, `price_tiers`, `status`/`moderation_status`. Three fields are agriculture-specific and already nullable: `harvest_date`, `quality_grade` (enum), `origin_region`. Ownership is `farmer_id`/`seller_id` (both live, kept in sync — Phase 23).
- **Schemas** (`backend/app/schemas/product.py`): `ProductCreate`, `ProductUpdate`, `FarmerProductRead` (seller's own view), `ProductDetailRead`/`ProductListItem` (public marketplace), `AdminProductRead` (moderation queue). No existing flexible-data field.
- **Repository** (`app/repositories/product_repository.py`): plain `select(Product)` queries throughout — no explicit column list, so any new mapped column is automatically included without a repository change.
- **Service** (`app/services/product_service.py`): `create()` builds one `Product(...)` — the only construction site; `update()` applies each field with an `if payload.X is not None: product.X = payload.X` pattern, consistent across every existing field.
- **Search** (`app/services/product_search_service.py`): `_to_list_item`/`_to_detail` manually build the two public response schemas from the ORM row (not auto-mapped) — the only two call sites that needed a line added.
- **API** (`app/api/v1/farmer_products.py`, `products.py`, `admin_products.py`): standard CRUD, `response_model=` driven — for `FarmerProductRead` (which extends `ORMBase`, `from_attributes=True`) a schema field addition alone is enough; the two manually-built schemas needed their construction sites touched.
- **Frontend**: `types/product.ts` (`ProductDetail`, `FarmerProduct` interfaces), the seller's add/edit product forms (`app/farmer/products/new`, `.../[id]/edit`), the public detail page (`app/products/[slug]`). No existing dynamic-fields UI.
- **Admin**: `types/catalog.ts` (`AdminProductRead`), `app/(shell)/products/page.tsx` (moderation queue, one shared list+detail schema, no dedicated field-editing UI beyond moderation status).
- **Mobile**: confirmed still an empty Flutter scaffold (`mobile/lib/main.dart` is 38 lines, unchanged since Phase 22/23) — no product model or API integration exists to extend.
- **Migrations**: 24 files, linear chain, head at `f0b2d4a6c8e0` (Phase 23's last migration) going in.

Nothing here needed duplication — the audit confirmed the model, category system, and CRUD plumbing were already generic; the one real gap was exactly what the phase brief named: no flexible spec/attribute field.

## 2. Why Attributes Were Needed

`Product` had no home for category-specific specs — a phone's RAM/storage, a shirt's material/size/color, a construction material's grade/weight. The three existing "extra" fields (`harvest_date`, `quality_grade`, `origin_region`) are typed, fixed, and specific to agriculture/perishables — using them for electronics or clothing would be wrong, and adding a new typed column per industry (`ram`, `storage`, `material`, `color`, `grade`, `weight`, ...) is exactly the per-industry-table problem the phase brief explicitly rules out. A single nullable JSONB column gives every category a place to put its own specs without touching the schema again.

## 3. Database Changes

One new, additive migration: `a2c4e6b8d0f2_add_product_attributes_jsonb.py`, chained off Phase 23's head (`f0b2d4a6c8e0`).

```python
def upgrade() -> None:
    op.add_column("products", sa.Column("attributes", postgresql.JSONB(), nullable=True))

def downgrade() -> None:
    op.drop_column("products", "attributes")
```

- **Nullable, no default.** Every pre-Phase-24 product gets `attributes = NULL`, not `{}` — NULL honestly means "never set," and the application layer treats NULL and an empty object identically (nothing to display), so there was no reason to fabricate a value for existing rows.
- **No existing column, index, or constraint touched.** `price_positive`, `available_quantity_non_negative`, `ix_products_search_vector`, etc. — all untouched.
- **JSONB, matching the project's own established pattern** (`Notification.data`, `PaymentWebhook.payload`, and ~10 other JSONB columns already in the schema, all via `postgresql.JSONB()` — same import, same usage).
- **No old migration edited.** `git diff` against every file under `alembic/versions/` predating this phase returns nothing.

### Live migration test (not just reviewed on paper)

Run against a real Postgres 16 + PostGIS instance via Docker:
1. Built the schema up to Phase 23's head (`f0b2d4a6c8e0`), seeded a representative existing product (a seller, a "Samsung Galaxy A56" product, a completed order, an order item, and a review) — the exact pre-Phase-24 shape, no `attributes` column yet.
2. Captured before-state: 1 product, 1 order, 1 review; `products.attributes` didn't exist as a column.
3. Ran the real, unmodified `a2c4e6b8d0f2` migration.
4. Verified: same row counts (zero rows lost), same product id/name/`farmer_id`/`seller_id` (ownership unchanged), `attributes` column present as `jsonb`, value `NULL` for the existing row, the full join (product → order item → order → review) still resolves correctly.
5. Wrote a real value to the column via SQL (`{"brand": "Samsung", "ram": "8 GB"}`), confirmed it round-trips.
6. Ran `alembic downgrade` — column dropped cleanly, the product row itself (and its order/review) completely untouched, same row count.
7. Re-ran `alembic upgrade head` — confirmed the round-trip: freshly `NULL` again (proving the downgrade genuinely reverted, not just hid the column), then verified the **real, unmodified** application ORM (`app.models.Product`) both reads and writes the column correctly against the migrated database.

## 4. API Changes

- **`ProductCreate`/`ProductUpdate`** (`schemas/product.py`): both gained `attributes: dict[str, Any] | None = None`. Using `dict[str, Any]` rather than a looser type means Pydantic itself rejects a non-object payload (a string, number, boolean, or list) at the validation layer — no custom validator needed, satisfying "attributes must be a JSON-compatible object" with zero extra code.
- **`ProductService.create()`**: the one `Product(...)` construction site now passes `attributes=payload.attributes`.
- **`ProductService.update()`**: one new line, same pattern as every other optional field — `if payload.attributes is not None: product.attributes = payload.attributes`. This means (consistent with how `harvest_date`/`quality_grade`/`origin_region` already behave) sending `attributes` replaces it wholesale; omitting the field leaves it unchanged; there is no partial-merge-into-existing-keys behavior, deliberately, to keep this simple.
- **Read schemas**: `FarmerProductRead` (seller's own view — auto-mapped, no code change beyond the schema field), `ProductDetailRead` (public detail page — one line added at its manual construction site in `product_search_service.py`), `AdminProductRead` (admin moderation view/detail — one line added at its construction site in `admin_products.py`).
- **`ProductListItem`** (public search/browse cards) — **deliberately not given an `attributes` field**. This schema is explicitly documented in its own docstring as "the product card shape... so the card doesn't need a follow-up detail fetch"; attributes are variable-size per product and not needed until a buyer opens the detail page. This directly follows the phase brief's own allowance: *"Do not unnecessarily increase payload size if the list endpoint is intentionally lightweight."*
- **No API route was added, removed, or renamed.** Existing `POST/PUT /farmer/products`, `GET /farmer/products/{id}`, `GET /products/{slug}`, `GET /admin/products`, `GET /admin/products/{id}` all just gained one more field in their existing request/response bodies — fully backward compatible (a client that doesn't send `attributes` gets `null` back, exactly as before this phase).
- **Search/filter**: audited per the brief's explicit instruction — `ProductSearchFilters` was **not** extended with attribute-based filtering this phase. Attributes are stored, validated, returned, and editable, which is all this phase asks for; JSONB filtering is flagged as a future option (§11), no Elasticsearch/OpenSearch considered or needed.

## 5. Frontend Changes

- **`types/product.ts`**: `ProductDetail` and `FarmerProduct` gained `attributes: Record<string, string> | null`. `ProductListItem` was left alone, matching the backend's list-endpoint decision.
- **New component**: `frontend/components/ProductAttributesEditor.tsx` — a small, dependency-free, controlled component (dynamic key/value rows, add/remove, converts to/from a plain object). Two helper functions (`attributesToRows`, `rowsToAttributes`) live alongside it so both the create and edit pages share the exact same conversion logic. No form-builder, no per-category schema, no validation framework — matches the brief's explicit "keep UI simple" instruction.
- **`app/farmer/products/new/page.tsx`**: added the editor to the create form; submits `attributes: rowsToAttributes(attributeRows)` (which is `null` if every row is empty/blank, never an empty object sent needlessly).
- **`app/farmer/products/[id]/edit/page.tsx`**: same editor, pre-populated from the loaded product via `attributesToRows(product.attributes)`; submits the same way on save.
- **`app/products/[slug]/page.tsx`** (public detail page): a new "Xususiyatlar" (Specifications) section, a simple two-column table, rendered **only when `product.attributes` has at least one key** — no empty section ever shown, per the brief's explicit instruction.

## 6. Admin Changes

- **`types/catalog.ts`**: `AdminProductRead` gained `attributes: Record<string, string> | null`.
- **`app/(shell)/products/page.tsx`** (the moderation queue — the only admin product view/edit surface that exists): attributes are now shown as a small, muted one-line summary under the product name (`"brand: Samsung, ram: 8 GB"` style) when present. No new column, no modal, no redesign — admin can *see* attributes, matching the brief's requirement, without inventing a product-field-editing UI that doesn't currently exist (admin's only product mutation today is the moderation-status PATCH; there is no general "admin edits a seller's product fields" endpoint to extend).

## 7. Mobile Changes

None, and none invented. `mobile/lib/` remains the untouched Phase-1 placeholder scaffold — no product model, no API client, no product screens exist to add `attributes` support to. Per the phase brief's explicit instruction ("if mobile is not yet fully connected to the product API, document the remaining work instead of inventing a new architecture"): when the mobile product feature is eventually built, it should mirror the web `ProductDetail`/`FarmerProduct` shape (including the now-present `attributes: Map<String, String>?`) and reuse the same simple key/value specifications UI pattern established here, parsed defensively (a `Map<String, dynamic>?` cast, tolerant of a missing or `null` field) since the backend can return `null` for any product.

## 8. Backward Compatibility

- **Database**: additive column, nullable, no default forcing a value — verified live (§3).
- **API**: `attributes` is optional on every request schema and nullable on every response schema. A client built before this phase that never sends `attributes` continues to work exactly as before; a client that ignores the new `attributes` field in responses is unaffected.
- **Existing products**: verified via the live migration test — same id, same ownership, same every-other-field, `attributes = NULL`.
- **Existing agriculture fields**: `harvest_date`, `quality_grade`, `origin_region` are completely untouched — still their own typed columns, still nullable, still fully functional for produce listings. Nothing was moved into `attributes`; this phase is additive, not a migration of existing typed fields into the generic bucket.

## 9. Tests

16 new tests across two files (backend), zero regressions in the existing suite (verified against a live Postgres instance — see below).

- **`backend/tests/test_product_attributes_schema_pure.py`** (8 tests, no DB — deliberately named with `_pure` so they run in this project's fast, DB-free CI lane, `pytest -k pure`, the same convention already used elsewhere in the suite): `attributes` defaults to `None`; accepts a flat object; **rejects** a bare string, a number, a boolean, and a list (parametrized — the phase brief's explicit "invalid primitive/list payloads should be rejected" case) for both `ProductCreate` and `ProductUpdate`.
- **`backend/tests/test_phase24_product_attributes.py`** (8 tests, DB required): CREATE with/without attributes; UPDATE replaces attributes and leaves them untouched when not included in the update payload; GET returns them correctly at the service layer; an existing-style product (created with no `attributes` argument at all) continues to load/update/serialize correctly (backward compatibility); and three full HTTP-level tests — a SELLER creating a product with attributes, reading it back, and updating it over the real API, an invalid (list) payload rejected with `422` over HTTP, and the public `GET /products/{slug}` detail endpoint returning attributes to an anonymous caller.

**Verified against a live Postgres 16 instance** (Docker): `test_phase24_product_attributes.py` + `test_product_attributes_schema_pure.py` + the full pre-existing `test_farmer_products.py` + `test_product_api.py` suites — **41 passed**, 0 failed (the 1 "error" is a pre-existing, unrelated session-teardown bug already flagged during Phase 23, not a real failure — see below). Running the **entire** DB-backed suite (1033 tests): **984 passed** (up from Phase 23's 968 — the +16 are exactly this phase's new tests, all passing), the same **49 pre-existing, unrelated failures** as Phase 23's baseline (driver dispatch, OTP, PostGIS, payouts, reconciliation, refund, reports, support, category moderation, etc. — already flagged as a separate follow-up task, not touched here), and the same 1 teardown error. **Zero new failures, zero regressions.**

## 10. Remaining Agriculture-Specific Fields

Per the phase brief's explicit instruction, `harvest_date`, `quality_grade`, and `origin_region` were **not** touched — still nullable, still fully functional, kept for produce listings. A repo-wide classification of "farmer/farm/agriculture/harvest/quality_grade/origin_region" within the product system:

| Reference | Classification | Notes |
|---|---|---|
| `harvest_date`, `quality_grade`, `origin_region` columns + their schema/service fields | **Intentional agriculture domain** | Correctly typed, nullable, agriculture-specific; not moved into `attributes`, not removed |
| `harvest_within_days` search filter | **Intentional agriculture domain** | "freshness" filter, meaningless outside perishables — left alone |
| `Product.farmer_id`/`.farmer`, `Farm`/`farm_id` | **Legacy compatibility / intentional domain** (Phase 23 scope, unchanged) | Ownership FK (kept live, Phase 23) and the genuine physical-farm entity (correctly distinct from the seller identity per Phase 23's own FARM-vs-SELLER split) |
| `ProductCategory` | **Already generic** | Real, admin-managed, self-referencing table — not agriculture-specific at all, was already ready for any industry before this phase |
| `attributes` (new) | **Universal** | The one field explicitly designed to carry every *other* category's specs |

The objective the brief states — *"Agriculture is one product category/domain, not the entire marketplace"* — holds: a construction-materials seller can now list a product with `attributes: {"grade": "M500", "weight": "50 kg"}` and simply leave `harvest_date`/`quality_grade`/`origin_region` at `null`, exactly as any non-agriculture product already could for every other field on `Product`.

## 11. Future Improvements

- **JSONB attribute filtering** — deferred per the brief. If/when needed: a GIN index on `attributes` (`CREATE INDEX ... USING gin (attributes)`) and a small `ProductSearchFilters` extension (e.g. `attributes: dict[str, str] | None` translated to `Product.attributes.contains(...)` queries) would be enough — still no Elasticsearch, still no attribute-definition table.
- **Per-category suggested attribute keys** — currently the seller types free-form keys ("Brand", "RAM", ...). A lightweight enhancement (not an attribute-definition engine) could suggest common keys per category client-side, purely as UX polish, with zero backend/schema change.
- **Mobile** — build the product creation/detail screens when mobile development actually starts, reusing the same `attributes: Map<String, String>?` shape and simple key/value editor pattern documented in §7.
- **Admin product editing** — if a future phase adds general seller-product-field editing to the admin panel (beyond today's moderation-status-only capability), `attributes` should be included in that editor the same way it was added to the seller's own edit form.

---

## Final Safety Check

- `git status`/`git diff` reviewed: only the 15 files listed below changed; no existing migration file modified; no destructive SQL; no secrets.
- **DATA PRESERVED**: confirmed live via the migration test (§3) — zero rows lost, zero rows altered beyond the new (NULL) column.
- **Files changed** (15): `backend/alembic/versions/a2c4e6b8d0f2_add_product_attributes_jsonb.py` (new), `backend/app/models/product.py`, `backend/app/schemas/product.py`, `backend/app/services/product_service.py`, `backend/app/services/product_search_service.py`, `backend/app/api/v1/admin_products.py`, `backend/tests/test_phase24_product_attributes.py` (new), `backend/tests/test_product_attributes_schema_pure.py` (new), `frontend/types/product.ts`, `frontend/components/ProductAttributesEditor.tsx` (new), `frontend/app/farmer/products/new/page.tsx`, `frontend/app/farmer/products/[id]/edit/page.tsx`, `frontend/app/products/[slug]/page.tsx`, `admin/types/catalog.ts`, `admin/app/(shell)/products/page.tsx`.
- **No unnecessary dependencies added** — `postgresql.JSONB` and `dict[str, Any]` are both already in use elsewhere in the project; the one new frontend component has zero external imports.

**PHASE 24 COMPLETE — UNIVERSAL PRODUCT ATTRIBUTES IMPLEMENTED SAFELY**
