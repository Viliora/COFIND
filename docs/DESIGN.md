---
name: Cofind
description: Editorial coffee shop discovery for Pontianak — photography-led, evidence-first.
colors:
  primary: "#5c3d2e"
  primary-hover: "#4a3024"
  secondary: "#1f6b5c"
  background: "#faf6f0"
  surface: "#ffffff"
  ink: "#1c1917"
  muted: "#78716c"
  rule: "#e7e0d4"
typography:
  display:
    fontFamily: "Libre Baskerville, Georgia, serif"
    fontWeight: 700
  body:
    fontFamily: "Source Sans 3, system-ui, sans-serif"
    fontSize: "1rem"
    lineHeight: 1.55
rounded:
  control: "0.375rem"
  panel: "0.5rem"
spacing:
  sm: "0.5rem"
  md: "1rem"
  lg: "1.5rem"
  xl: "2rem"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "#faf6f0"
    rounded: "{rounded.control}"
    padding: "0.75rem 1.25rem"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
  input-default:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    height: "2.75rem"
---

## Overview

Cofind reads as a local editorial guide—not a generic SaaS marketplace. Warm paper surfaces, coffee-roast primary, river-teal secondary, serif display for headlines, sans body for Indonesian UI copy. Photography and review quotes carry trust; aspect data stays dense but calm.

## Colors

- **Primary (roast):** actions, selected pills, brand emphasis.
- **Secondary (river):** links, map accents, informational highlights.
- **Background / surface:** page on warm paper; cards on white/raised.
- **Ink / muted / rule:** text hierarchy and dividers—prefer rules over nested boxes.

## Typography

- **Display:** Libre Baskerville — shop names, hero, section titles.
- **Body:** Source Sans 3 — UI, reviews, metadata (16px min on inputs).
- Scale: display → title → section → body → caption; numeric tabular for ratings.

## Layout

- Max content width `72rem`, centered; mobile-first gutters 12–24px.
- Prefer open sections separated by spacing and hairlines, not card stacks.
- Horizontal carousels: symmetric inset padding so cards are not edge-flush.

## Elevation & Depth

- Shadows: small offset + soft blur (`shadow-cofind-*`), not colored glows.
- No gradient text; no glass decoration.

## Shapes

- Controls: `radius-control` (~6px).
- Panels/modals: `radius-panel` (~8px).
- Avoid pill-everywhere; use pills only for filters/chips.

## Components

- **Button:** primary | secondary | ghost | danger | link; min height 44px.
- **Input / Textarea:** bordered surface, focus ring token.
- **Badge:** neutral | primary | secondary | positive | negative.
- **Card:** single border layer (no card-in-card).
- **ModalShell:** dialog overlay, escape to close.

## Do's and Don'ts

**Do:** show review evidence, aspect labels in sentence case, real photos, WCAG AA contrast on solid fills.

**Don't:** indigo/violet SaaS gradients, emoji as icons, uppercase eyebrow labels, `transition-all`, invented metrics.

## Shipped routes (visual v2 — unified anti-slop pass)

- **No emoji-as-icons** in UI chrome; vote/review/facility tabs use inline SVG via `src/components/icons/voteAspectIcons.jsx`.
- **Collection pages** share `CollectionPageLayout.jsx` (Favorite, Want to Visit).
- **Admin** inline CTAs use `primary` tokens (semantic red/emerald kept for destructive/approve).

## Shipped routes (detail)

| Route | Scope |
|-------|--------|
| `/` (ShopList) | Shell, hero (bottom scrim), stats, pills, carousels, map, recommendation UX — full-width catalog (no reviews aside) |
| `/shop/:id` | Detail chrome, hours, reviews, vote, forms (token-aligned) |
| Recommendation modal | Header, sources, CTAs (no indigo wash) |
| `/login` | Editorial split layout, solid form panel, `w-full` viewport |
| `/favorite`, `/want-to-visit`, `/about` | Full-width layout; no “Ulasan terbaru” aside |
| `/profile`, `/profile/:userId` | Cofind surface panel, primary cover band, `font-display` headings |
| `/admin` | Sidebar/topbar, tables, modals, dashboard charts — `cofind-*` shell (CRUD logic unchanged) |

**HeroSwiper:** lower ~55% gradient scrim (`cofind-ink`); badges on solid `cofind-surface`; pagination active uses `primary`; nav on circular ink backing.

## QA checklist (manual, browser smoke 2026-03-25)

| Feature | Result | Notes |
|---------|--------|--------|
| Search | Pass | Navbar `KOKOTUKU` → suggestion → `/shop/ChIJBYqZVwBZHS4Rk3hdsQzoQSo` |
| Filter | Partial | Pills + map + 50 shops load; pill→OK/rekomendasi butuh login (belum diuji logged-in) |
| Favorite | Not run | Butuh akun — tombol `Tambah favorit` ada di detail |
| Review | Partial | Guest: CTA `Masuk untuk Review`; form butuh login |
| Recommendation | Not run | Butuh login + OK + SSE |
| Map | Pass | 50 marker, zoom, `Dapatkan lokasi saya` di `/` |
| Auth | Partial | `/login` form + link beranda OK; logout belum diuji |
| Responsive | Not run | Uji manual 375/768/1280 |

Log detect URL: `frontend-cofind/.impeccable-audit-url-2026-03-25.txt`

## Impeccable URL detect (2026-03-25)

| URL | Failures |
|-----|----------|
| `/` | 3 (+1 advisory placeholder keyword) |
| `/login` | 2 (+2 advisory placeholders) |
| `/shop/ChIJG-xwV2ZZHS4R0WyGi5bbvoM` | 21 |

Sisa dominan: placeholder `#9ca3af`, teks 9–11px di Overall Experience, line-length pros/cons, nested-cards di detail.

## Automated gates (2026-11-19)

- `npm run build` — pass
- `npm test` (vitest) — pass (3)
- `impeccable detect frontend-cofind/src` — pass (0 regex hits)
- `npm run lint` — **0 errors** (6 hook warnings pre-existing)
- `impeccable detect frontend-cofind/src` (regex) — **0** anti-patterns

## Manual git commit (UI only — pisahkan dari perubahan backend/tests)

Working tree saat ini **campur** backend/tests; stage hanya path di bawah per commit:

1. `feat(ui): cofind design tokens and primitives` — `DESIGN.md`, `frontend-cofind/index.html`, `src/styles/tokens.css`, `src/main.jsx`, `src/index.css`, `tailwind.config.js`, `src/components/ui/**`, `src/utils/cn.js`, `src/constants/reviewPills.js`, `src/config/facilityTabsConfig.js`
2. `feat(ui): global chrome and homepage shell` — `Navbar.jsx`, `Footer.jsx`, `App.jsx`, `HeroSwiper.jsx`, bagian hero/stats di `ShopList.jsx` (atau seluruh file jika lebih praktis)
3. `feat(ui): shop list discovery` — `ShopList.jsx`, `CoffeeShopCard.jsx`, pill/map/aside/progress components
4. `feat(ui): shop detail polish` — `ShopDetail.jsx`, `Review*`, `ShopProsCons`, `ShopOverallExperience`, hours/meta
5. `feat(ui): recommendation modal` — `RecommendationModal.jsx`, `RecommendationReviewSourcePills.jsx`, `RecommendationProgressOverlay.jsx`
6. `feat(ui): login redesign` — `Login.jsx`
7. `chore(ui): token pass on admin and collections` — `Admin.jsx`, `Favorite.jsx`, `WantToVisit.jsx`, lint-only touches (`AuthContext`, `AdminDashboardCharts`, dll.)
