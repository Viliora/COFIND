# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

**Primary:** Residents and visitors in Pontianak, Indonesia, choosing a coffee shop for a specific purpose (work, study, meetings, family, casual hangout, or trying local coffee). Most browse on mobile browsers; many decide quickly with limited patience for generic listings.

**Secondary:** Signed-in members who write reviews, save favorites, and maintain a want-to-visit list. Administrators who curate catalog health, monitor usage, and operate the recommendation pipeline.

**Guest:** Can browse catalog, map, and shop information without an account; recommendation, review submission, and personal lists require authentication.

## Product Purpose

Cofind helps people discover coffee shops in Pontianak using authentic experience signals—not ranking alone. It combines catalog and map exploration with preference-based recommendations grounded in real reviews (Google Places and community UGC), aspect-level sentiment, facilities, activities, and location.

Success means a user finds a shop that fits their context, understands why it was recommended (with review evidence), and can act (visit, save, review) without friction.

## Positioning

**Review-grounded hybrid retrieval + evidence-bounded explanations:** Recommendations fuse structured preferences (pills) or short free text with BM25 + dense retrieval, reranking, and LLM summaries constrained to quotable review text—not a generic “top rated” list or opaque AI pick.

Cofind is local to Pontianak and built around community reviews, votes, and photos as first-class trust signals.

## Operating Context

- **Discovery:** Homepage catalog, horizontal carousels, map markers, search/navbar lookup, facility and activity pills.
- **Decision:** Shop detail (hours, facilities, reviews, media), recommendation modal with streaming progress and cited quotes.
- **Account:** Login (Supabase auth), profile, favorites, want-to-visit, review and vote flows.
- **Operations:** Separate admin shell for catalog and pipeline oversight (non-consumer chrome).
- **Backend:** Flask API (`app.py`) on port 5000 in dev; frontend Vite on 5173; production typically Vercel (frontend) + hosted API/DB.

## Capabilities and Constraints

**Confirmed capabilities**

- Coffee shop catalog sourced from Google Places data with Pontianak scope; `place_id` as stable identity.
- Interactive map (Leaflet), geolocation prompt, shop detail routes.
- Structured preference pills plus mutually exclusive free-text query (max 100 characters) for recommendations.
- Streaming recommendation UX; feedback (helpful / not helpful) stored for analysis.
- Reviews, ratings, photos, votes, favorites, want-to-visit for authenticated users.
- Dark mode toggle (class-based) on consumer chrome.
- Indonesian UI copy as primary language on consumer surfaces.

**Technical constraints (preserve unless explicitly changed)**

- React 18 + Vite + Tailwind + React Router in `frontend-cofind/`.
- Flask backend and existing API contracts; Supabase for auth and data.
- No fabricated metrics, testimonials, or review quotes in product-facing copy.
- Recommendation pipeline phases and evidence grounding as documented in `docs/BAB-4-hasil-dan-implementasi.md` and related architecture docs.

**Open / undecided**

- Whether production frontend deploy always tracks latest `main` (operator workflow).
- Full parity of redesigned UI tokens in code vs `DESIGN.md` blueprint (implementation drift to resolve in design work).

## Brand Commitments

- **Name:** Cofind (consumer brand on web).
- **Geography:** Pontianak-first; do not imply nationwide coverage.
- **Voice:** Helpful, local, grounded in real visitor experience; avoid hype and generic marketplace tone (see `frontend-cofind/src/pages/About.jsx`).
- **Identity constraint (user-stated, non-visual):** Premium, modern, community-driven coffee discovery—not a generic SaaS dashboard; functionality of the shipped app remains source of truth during visual redesign.
- **Assets:** Logo `frontend-cofind/src/assets/cofind.svg`; team photos and copy on `/about` are factual for this project.

## Evidence on Hand

| Asset | Location |
|-------|----------|
| Product / thesis implementation narrative | `docs/BAB-4-hasil-dan-implementasi.md`, `docs/recommendation-pipeline.md` (and related `docs/`) |
| Live UI routes and flows | `frontend-cofind/src/App.jsx` |
| Marketing / purpose copy | `frontend-cofind/src/pages/About.jsx` |
| Design direction record (visual; separate from this file) | `DESIGN.md` (editorial warm discovery; do not fabricate content not in repo) |
| Eval / retrieval fixtures | `data/eval/`, `scripts/eval/` |

**Absent (must not invent):** Paid tiers, enterprise customers, press quotes, or usage statistics not backed by repo or operator data.

## Product Principles

1. **Evidence over stars:** Prefer review quotes and aspects that match the user’s stated need over raw rating sort.
2. **Local truth:** Optimize for Pontianak shops and real UGC; no placeholder shops in production UI.
3. **Progressive depth:** Guests explore freely; signed-in users get contribution tools (reviews, votes, favorites).
4. **Preserve behavior:** Visual redesign must not break API contracts, auth, retrieval, map, or UGC flows.
5. **Calm density:** Show rich information (facilities, hours, reviews) in scannable form without fake urgency.

## Accessibility & Inclusion

- Target WCAG 2.2 Level AA contrast and focus visibility on solid UI fills (aligned with `DESIGN.md` QA intent).
- Minimum comfortable touch targets and readable body type on mobile (16px inputs where iOS zoom is a concern).
- Indonesian as primary UI language; keep labels sentence case where product copy already does.