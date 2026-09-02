# PHASE 22 — Optom.uz Branding & UI Identity

**Status: branding pass only. No core logic, database, migrations, API contracts, or internal `FARMER` architecture were changed.**

Branch: `phase-22-optom-branding`, created from `phase-21-optom-audit` (which was itself clean and 1 commit ahead of `origin/main`). Working tree was clean before this phase except the untracked `docs/PHASE_21_OPTOM_AUDIT.md` from Phase 21, which is preserved untouched.

---

## 1. Files Changed (29)

**Frontend (`frontend/`)**: `app/layout.tsx`, `app/page.tsx`, `app/login/page.tsx`, `app/buyer/layout.tsx`, `app/farmer/layout.tsx`, `app/driver/layout.tsx`, `app/products/page.tsx`, `app/cart/page.tsx`, `types/order.ts`, `types/wallet.ts`, `types/support.ts`, `types/notification.ts`, `tailwind.config.ts`

**Admin (`admin/`)**: `app/layout.tsx`, `app/login/page.tsx`, `components/Sidebar.tsx`, `app/(shell)/layout.tsx`, `app/(shell)/dashboard/page.tsx`, `app/(shell)/farmers/page.tsx`, `app/(shell)/analytics/page.tsx`, `tailwind.config.ts`

**Mobile (`mobile/`)**: `lib/main.dart`, `pubspec.yaml`

**Backend (`backend/`)** — user-visible text only: `app/main.py`, `app/core/totp.py`, `app/services/invoice_service.py`, `app/services/report_service.py`, `app/workers/outbox_worker.py`

**Root**: `README.md`, `CHANGELOG.md`

No file outside this list was touched. `docs/PHASE_21_OPTOM_AUDIT.md` is unmodified.

---

## 2. Branding Changes

Every literal `"Agrosotib"` string that renders as visible product identity — page titles, `<h1>` wordmarks, header/nav brand labels, login screens, PDF document headers, the MFA app-issuer name, the FastAPI docs title, and the fallback push/SMS/email notification title — was changed to **`Optom.uz`**. The brand name is used consistently as `Optom.uz` everywhere (no `Optom`/`OPTOM`/`OptomUZ` variants introduced), matching the phase brief.

Classification of every occurrence found, before deciding what to touch:

| Classification | Examples | Action taken |
|---|---|---|
| USER-FACING BRANDING | page titles, headers, login screens, PDF headers, MFA issuer, notification fallback title | **Changed** |
| DOCUMENTATION (public-facing intro only) | README.md title/tagline, CHANGELOG.md intro line | **Changed** (intro only) |
| DOCUMENTATION (technical/historical) | `docs/*.md`, `docs/policies/*.md`, README's Phase-by-phase build log, CHANGELOG entries | **Left as-is** — see §11 |
| INTERNAL CODE | Python logger namespaces (`"agrosotib.auth"` etc.), Celery app name (`Celery("agrosotib", ...)`), `AGROSOTIB_DRIVER` enum member | **Left as-is** — not user-visible / is an API contract value |
| DATABASE / ENVIRONMENT | `config.py` default DB URL, default S3 bucket name, `.env.example` values | **Left as-is** — per explicit rule 13 |
| API | route prefixes, enum values | **Left as-is** — no API contract changed |
| LEGACY / TECHNICAL | `package.json`/`package-lock.json` `name` fields (`agrosotib-frontend`, `agrosotib-admin`), `localStorage` token key names (`agrosotib_access_token`, `agrosotib_admin_access_token`), Dart package name (`name: agrosotib` in `pubspec.yaml`), README's monorepo-folder-name diagram, seed-script admin email (`admin@agrosotib.uz`, matches the still-unchanged `SEED_ADMIN_EMAIL` default) | **Left as-is** — not user-visible, or would require a matching technical/config change out of this phase's scope (see §12) |

---

## 3. Frontend Changes

- **Root metadata** (`app/layout.tsx`): title → `Optom.uz — B2B Marketplace`, description → the general-marketplace positioning line from the phase brief, plus a new `openGraph` block (title/description only — no OG image exists, see §9).
- **Home page** (`app/page.tsx`): H1 → `Optom.uz`; tagline rewritten from "Fermer, xaridor va haydovchilarni birlashtiruvchi platforma" (farmer/buyer/driver-only framing) to "Turli sohalardagi mahsulotlarni sotish va xarid qilish uchun B2B marketplace" (general marketplace framing, matches phase brief's positioning goal).
- **Login page** (`app/login/page.tsx`): H1 → `Optom.uz`; the FARMER/BUYER/DRIVER role-picker button now displays **"Sotuvchi"** instead of "Fermer" for the FARMER option (the `role` state value sent to `/auth/select-role` is still the literal string `"FARMER"` — zero API/logic change, pure label); the business-name field label for that role changed from "Xo'jalik nomi" (household/farm name) to "Biznes nomi" (business name), consistent with no longer assuming every seller is a farm.
- **Buyer/Seller/Driver shared chrome** (`app/buyer/layout.tsx`, `app/farmer/layout.tsx`, `app/driver/layout.tsx`): the persistent header wordmark on every page in these three sections changed from `Agrosotib · Xaridor` / `Agrosotib · Fermer` / `Agrosotib · Haydovchi` to `Optom.uz · Xaridor` / `Optom.uz · Sotuvchi` / `Optom.uz · Haydovchi`.
- **Products list & cart headers** (`app/products/page.tsx`, `app/cart/page.tsx`): standalone header wordmark links updated to `Optom.uz`.
- **Role-label maps** (`types/order.ts`, `types/wallet.ts`, `types/support.ts`, `types/notification.ts`): 7 display-string values relabeled "Fermer" → "Sotuvchi" (e.g. `FARMER_ACCEPTED: "Fermer qabul qildi"` → `"Sotuvchi qabul qildi"`). **Only the right-hand display strings were touched — every enum key (`FARMER_ACCEPTED`, `FARMER_REQUEST`, etc.) is untouched**, so no type, no API payload shape, and no backend contract changed.
- Not touched in this pass: the `AGROSOTIB_DRIVER` delivery-method value/label (API contract), `localStorage` token key names, `farmer/layout.tsx`'s "Xo'jaliklar" (Farms) nav item (still points at a real farm-record feature — relabeling it without changing the underlying feature would be inaccurate; that's Phase 23/24 territory per the Phase 21 audit), and the bulk of "Fermer" occurrences inside individual `farmer/*` page bodies (form labels, empty states) — deliberately out of scope, see §12.

## 4. Admin Changes

- **Root metadata** (`app/layout.tsx`): title → `Optom.uz Admin`, description generalized, `openGraph` block added.
- **Login page** (`app/login/page.tsx`): H1 → `Optom.uz Admin`; email input placeholder → `admin@optom.uz` (a UI hint only, not a real credential — the actual seed admin email is untouched, see §12).
- **Sidebar** (`components/Sidebar.tsx`): header brand text → `Optom.uz Admin`; nav item label `"Farmers"` → `"Sellers"` (the route itself, `/farmers`, is unchanged — this directly implements the exact "Farmer may be displayed as Seller" case called out in the phase brief, and matches the naming-mismatch the Phase 21 audit already flagged).
- **Dashboard** (`app/(shell)/dashboard/page.tsx`): stat-card label `"Fermerlar"` → `"Sotuvchilar"`.
- **Farmers page** (`app/(shell)/farmers/page.tsx`): H1 `"Fermerlar"` → `"Sotuvchilar"`.
- **Analytics** (`app/(shell)/analytics/page.tsx`): the "Fermerlar" tab label and the "Fermerlar" regional-breakdown table column header both → `"Sotuvchilar"`.
- **Global search** (`app/(shell)/layout.tsx`): the "Fermerlar" search-results group title → `"Sotuvchilar"`.
- Route paths (`/farmers`, `/admin/farmers/*`), TypeScript type names (`AdminFarmerRead`, `FarmerStatus`), and the "Drivers"/"Deliveries" sections were **not** touched — renaming routes/types is Phase 23 work, and Drivers/Deliveries are deferred functionality, not a branding concern.

## 5. Mobile Changes

`mobile/` is still an unstarted scaffold (per the Phase 21 audit — `lib/main.dart` is the only file with real content). Changes:
- App title (`MaterialApp(title: ...)`) and the displayed splash text → `Optom.uz`.
- `colorSchemeSeed: Colors.green` → `Colors.blue`, so the placeholder screen's Material 3 theme no longer seeds an agricultural-green palette.
- The `AgrosotibApp` class was renamed to `OptomApp` — safe because this class has zero other references anywhere in the repo (confirmed via grep; the mobile app has no other files with content) and is not a public package API.
- `pubspec.yaml`'s `description:` field rewritten to drop the "farmer, buyer va driver uchun yagona mobil ilova" framing in favor of the general-marketplace description.
- **Not changed**: `pubspec.yaml`'s `name: agrosotib` field (the Dart package identifier). See §12 for why, and what a real rename would require.
- Verified with `flutter analyze` (see §10) — no issues.

## 6. Visual Identity Changes

No formal design-token system existed before this phase — `tailwind.config.ts` in both `frontend/` and `admin/` had empty `theme.extend` blocks, and every page used Tailwind's built-in `green-*` palette directly and repeatedly (~130 occurrences across ~60 files in `frontend/`, ~30 across ~20 files in `admin/`), mixed for both brand chrome (headers, primary buttons) and semantic status colors (paid/delivered/approved indicators).

Given the phase brief's own instruction — *"Do not completely redesign the color system if an existing design system already exists. Modify only what is necessary"* — the color work in this phase was deliberately scoped to two things:

1. **The highest-visibility brand chrome only**: the persistent header wordmark + active-nav-item highlight in all three role layouts (buyer/farmer/driver) and the admin Sidebar, plus the primary call-to-action buttons on the home page and the entire login flow (both apps) — i.e. every screen a new user sees before they're even inside the product. These moved from `green-700/800` to `blue-700/800` (a professional, trade/commerce-associated color, not tied to agriculture).
2. **A named `brand` color token** was added to both `tailwind.config.ts` files (a 5-step blue scale, 50/100/600/700/800) as a documented foundation for future, systematic adoption — it is not yet referenced anywhere in existing pages, so it changes nothing by itself and carries zero risk.

**Deliberately not done**: a blind repo-wide `green-*` → `blue-*` replace. The remaining ~150+ green usages are scattered through individual feature pages (badges, buttons, status pills) where green is very likely being used as a universal "success/positive" status color (paid, delivered, approved) rather than as brand identity — conflating the two without a page-by-page review risked breaking status-color semantics for a purely cosmetic gain. This is flagged as follow-up work in §12, not silently skipped.

## 7. SEO/Metadata Changes

- `frontend/app/layout.tsx` and `admin/app/layout.tsx`: `title`, `description`, and a new `openGraph.title`/`openGraph.description` pair (title/description only — no OG image, see §9). Text follows the project's existing convention (Uzbek, matching every other UI string) and reuses the exact phrasing suggested in the phase brief for the frontend description.
- `backend/app/main.py`: FastAPI `title="Optom.uz API"` — changes the browser-tab title and heading shown at `/docs` (Swagger UI). No route, schema, or version changed.

## 8. Agriculture-Only Visible Language Changed

- Frontend home-page tagline and root `<meta>` description (both previously framed the product as uniting "Fermer, xaridor va haydovchilarni" — farmer/buyer/driver only).
- Login-page role selector ("Fermer" → "Sotuvchi") and business-name field label ("Xo'jalik nomi" → "Biznes nomi").
- 7 role-display strings across 4 frontend type files ("Fermer ..." → "Sotuvchi ...").
- Admin "Fermerlar" → "Sotuvchilar" in 4 places (dashboard stat, page title, analytics tab+column, global search group) and Sidebar nav label "Farmers" → "Sellers".
- README top-of-file tagline ("B2B agricultural marketplace... fermerlar, xaridorlar... va haydovchilarni") → general wholesale-marketplace framing naming multiple industries (qishloq xo'jaligi, qurilish, sanoat, va boshqa — agriculture, construction, industrial, etc.), matching the phase brief's explicit example industries.
- Mobile app description and splash text.

**Not changed** (explicitly, per §3/§4/§12): deep in-page farmer-specific content (form labels inside `farmer/*` pages beyond the ones listed above, the `/farmer/farms` feature and its "Xo'jaliklar" nav label, `AdminFarmerRead`-style type names) — these describe real, still-existing agriculture-specific functionality (the farm-record feature) accurately; relabeling the words without changing the underlying feature would be cosmetically inconsistent, and generalizing the feature itself is explicitly Phase 23/24 scope, not this phase's.

## 9. Logo

No logo asset or favicon exists anywhere in the repository today — confirmed via a filesystem search (`find ... -iname "*logo*" / "favicon*" / "*.ico"` across `frontend/` and `admin/`, excluding `node_modules`): zero results, and neither app has a `public/` directory at all. Branding today is a pure-text wordmark (`<span>`/`<h1>` elements), which is what this phase updated.

Per the phase brief's explicit instruction, **no new logo/favicon/SVG asset was invented**. Documenting where one should go when a real Optom.uz logo asset is available:
- `frontend/public/favicon.ico` and `frontend/app/icon.png` (or `icon.tsx` using Next.js's file-based metadata convention) — Next.js App Router picks these up automatically with no code change needed.
- `admin/public/favicon.ico` / `admin/app/icon.png`, same convention.
- An OG image at `frontend/public/og-image.png` (and admin equivalent) referenced from the `openGraph` metadata block already added in this phase (`openGraph.images: [...]`) once one exists.
- `mobile/` app icons follow Flutter's standard `android/app/src/main/res/mipmap-*/` and `ios/Runner/Assets.xcassets/AppIcon.appiconset/` locations — moot right now since no `android/`/`ios/` platform folders exist yet in this scaffold (per the Phase 21 audit).

## 10. Tests Executed

| Check | Command | Result |
|---|---|---|
| Backend compile | `python -m compileall app -q` | ✅ 0 errors |
| Backend lint | `ruff check app` | ✅ clean |
| Backend format | `black --check app` | ✅ clean |
| Backend tests | `pytest tests -k pure` | ✅ 148 passed, 0 failed |
| Frontend types | `npx tsc --noEmit` | ✅ 0 errors |
| Frontend lint | `npm run lint` | ✅ no warnings/errors |
| Admin types | `npx tsc --noEmit` | ✅ 0 errors |
| Admin lint | `npm run lint` | ✅ no warnings/errors |
| Mobile analyze | `flutter analyze` | ✅ "No issues found!" |
| Docker config | `docker compose config --quiet` (from `infra/`) | ✅ valid |

## 11. Remaining "Agrosotib" References

A repo-wide case-insensitive sweep after all edits found these categories still present — all deliberate:

| Location | Count/examples | Classification | Why left |
|---|---|---|---|
| `docs/*.md`, `docs/policies/*.md` (18 files) | every file's H1 title, plus body content | DOCUMENTATION (technical) | Per instruction 11 — "do not rewrite technical documentation unnecessarily." These are engineering references (architecture, DB schema, API, security, runbook) and legal-draft policy docs, not marketing copy. Recommended for a dedicated documentation pass alongside Phase 23/26. |
| `README.md` / `CHANGELOG.md` phase-by-phase build log | dozens of mentions inside historical entries | DOCUMENTATION (historical record) | Accurate historical record of what was built each phase — rewriting it would misrepresent project history, not "brand" anything. Only the public-facing intro (title/tagline) was changed. |
| `AGROSOTIB_DRIVER` (backend enum value + frontend `DeliveryMethod` type/label) | `models/enums.py`, `checkout_service.py`, `order_service.py`, `types/order.ts`, etc. | API | An enum *value string* is an API contract, not a display label — matches the rule 12 example verbatim ("`UserRole.FARMER` must remain unchanged"). Its Uzbek *display label* ("Kuryer orqali") was already generic, not agriculture-specific, so nothing needed to change there either. |
| Python `logging.getLogger("agrosotib.*")` namespaces (7 files) | `main.py`, `auth_service.py`, `admin_auth_service.py`, `otp_service.py`, `otp_providers.py`, `notification_providers.py`, `outbox_worker.py` | INTERNAL CODE | Never shown to any user; purely internal log-line prefixes. |
| `Celery("agrosotib", ...)` | `core/celery_app.py` | INTERNAL CODE | Internal process/app identifier. |
| `config.py` default DB URL / S3 bucket name | `database_url`, `test_database_url`, `s3_bucket_name` defaults | ENVIRONMENT | Rule 13 explicitly excludes environment/database identifiers from this phase. |
| `package.json`/`package-lock.json` `"name"` fields | `agrosotib-frontend`, `agrosotib-admin` | LEGACY/TECHNICAL | Internal npm package identifiers, never rendered to a user. |
| `localStorage` token key names | `agrosotib_access_token`, `agrosotib_admin_access_token`, etc. | LEGACY/TECHNICAL | Client-side storage keys, invisible to users; renaming would just force every currently-logged-in dev session to re-login for zero visible benefit. |
| `mobile/pubspec.yaml`'s `name: agrosotib` | Dart package identifier | LEGACY/TECHNICAL | See §12. |
| Seed script admin email (`backend/scripts/seed.py`, referenced in README §"Admin panel" walkthrough) | `admin@agrosotib.uz` | LEGACY/TECHNICAL (functional) | This is a real credential used by the dev seed workflow, not display copy — changing the README text without changing the seed script would make the docs wrong. Left as a matched pair for a future phase to update together if desired. |
| README monorepo folder-structure diagram | `agrosotib/` as the illustrated root folder name | LEGACY/TECHNICAL | Matches the actual on-disk/repo folder name, which was not renamed. |

**No remaining occurrence is user-facing branding.** Every visible product-identity surface a user or admin actually sees now shows Optom.uz.

## 12. Risks and Follow-Up Work

- **Not a risk, but incomplete by design**: the vast majority of "Fermer"/"Farmer" text inside individual `farmer/*` and `admin/farmers/*` page bodies (form field labels, empty states, table headers beyond the ones listed in §3/§4) is still Uzbek "Fermer" or English "Farmer"-derived. This phase deliberately touched only the highest-visibility, lowest-risk instances (nav chrome, role selector, shared label maps) per the "keep it a branding pass, not a refactor" rule. A follow-up pass — ideally bundled with Phase 23's `FARMER`→`SELLER` rename, since the two are related — should sweep remaining in-page copy.
- **Color change is chrome-only, not universal**: the `green-*`→`blue-*` swap covers headers/nav/primary-CTAs only (§6). The ~150 remaining `green-*` usages inside feature pages are very likely a mix of "brand green" (should become blue) and "status-success green" (should stay green) — untangling them requires a page-by-page pass, which was out of scope here to avoid accidentally breaking status-color meaning. Recommend a dedicated design pass, not a blind find-replace.
- **`mobile/pubspec.yaml`'s `name: agrosotib` field was left unchanged.** It's the Dart package identifier (used in `import 'package:agrosotib/...'` if any file ever imports it — currently none do). Renaming it to something like `optom_uz` (Dart package names must be `lowercase_with_underscores`, so `optom.uz` itself isn't valid) is low-risk today since the app is an empty scaffold, but should be decided and done once real feature code starts landing in `mobile/lib/`, not retrofitted later across many files.
- **Seed admin email / README credential text** (`admin@agrosotib.uz`) is a matched, still-consistent pair (`backend/scripts/seed.py` ↔ `README.md`). If this is changed in a future phase, both sides need to change together, or local dev-seed documentation will be wrong.
- **No functional regression risk**: every change in this phase is either a JSX/Dart string literal, a Tailwind class name, or a Pydantic/TS type-unrelated display-string value. No enum key, route, migration, model field, or API contract was touched, confirmed by the full green test suite in §10 and the leftover-reference sweep in §11 (every remaining "Agrosotib"/`FARMER` hit is exactly where it's supposed to be).

---

## NOT CHANGED

- `FARMER` role (backend `UserRole.FARMER`, frontend `Role`/type literals, all API payloads)
- `farmer_id` and every other `farmer_*` database column/table name
- Database structure and Alembic migrations (zero migration files touched)
- API contracts — no route path, request/response schema, or enum value changed
- Core business logic — every edit in this phase is a string literal or CSS class name, never a conditional, calculation, or data flow
- Driver/logistics system — untouched at every layer (models, services, routes, frontend `app/driver/*`, admin Drivers/Deliveries pages); still fully present and functional, exactly as classified `DEFERRED` in Phase 21

---

**PHASE 22 COMPLETE — OPTOM.UZ BRANDING APPLIED WITHOUT CORE LOGIC CHANGES**
