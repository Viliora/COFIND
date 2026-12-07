-- Cofind: schema consistency + RLS policies (Flask JWT auth; Supabase Auth not used)
-- Applied via Supabase MCP / manual run on production.

BEGIN;

-- 1) users flags: bigint 0/1 -> boolean
ALTER TABLE users
  ALTER COLUMN is_admin DROP DEFAULT,
  ALTER COLUMN is_active DROP DEFAULT;

ALTER TABLE users
  ALTER COLUMN is_admin TYPE boolean
    USING (COALESCE(is_admin, 0)::bigint <> 0),
  ALTER COLUMN is_active TYPE boolean
    USING (COALESCE(is_active, 0)::bigint <> 0);

ALTER TABLE users
  ALTER COLUMN is_admin SET DEFAULT false,
  ALTER COLUMN is_active SET DEFAULT true;

-- 2) Align integer FK columns to bigint (match users.id / reviews.id)
ALTER TABLE review_embeddings DROP CONSTRAINT IF EXISTS review_embeddings_review_id_fkey;
ALTER TABLE review_embeddings ALTER COLUMN review_id TYPE bigint;
ALTER TABLE review_embeddings
  ADD CONSTRAINT review_embeddings_review_id_fkey
  FOREIGN KEY (review_id) REFERENCES reviews(id) ON DELETE CASCADE;

ALTER TABLE shop_votes DROP CONSTRAINT IF EXISTS shop_votes_user_id_fkey;
ALTER TABLE shop_votes ALTER COLUMN user_id TYPE bigint;
ALTER TABLE shop_votes
  ADD CONSTRAINT shop_votes_user_id_fkey
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;

ALTER TABLE shop_pros_cons_votes DROP CONSTRAINT IF EXISTS shop_pros_cons_votes_user_id_fkey;
ALTER TABLE shop_pros_cons_votes ALTER COLUMN user_id TYPE bigint;
ALTER TABLE shop_pros_cons_votes
  ADD CONSTRAINT shop_pros_cons_votes_user_id_fkey
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;

ALTER TABLE recommendation_feedback DROP CONSTRAINT IF EXISTS recommendation_feedback_user_id_fkey;
ALTER TABLE recommendation_feedback ALTER COLUMN user_id TYPE bigint;
ALTER TABLE recommendation_feedback
  ADD CONSTRAINT recommendation_feedback_user_id_fkey
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;

ALTER TABLE recommendation_pipeline_runs DROP CONSTRAINT IF EXISTS recommendation_pipeline_runs_user_id_fkey;
ALTER TABLE recommendation_pipeline_runs ALTER COLUMN user_id TYPE bigint;
ALTER TABLE recommendation_pipeline_runs
  ADD CONSTRAINT recommendation_pipeline_runs_user_id_fkey
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL;

-- 3) place_id referential integrity (coffee_shops.place_id is UNIQUE)
ALTER TABLE reviews
  ADD CONSTRAINT reviews_place_id_fkey
  FOREIGN KEY (place_id) REFERENCES coffee_shops(place_id) ON DELETE CASCADE;

ALTER TABLE shop_votes
  ADD CONSTRAINT shop_votes_place_id_fkey
  FOREIGN KEY (place_id) REFERENCES coffee_shops(place_id) ON DELETE CASCADE;

ALTER TABLE shop_pros_cons
  ADD CONSTRAINT shop_pros_cons_place_id_fkey
  FOREIGN KEY (place_id) REFERENCES coffee_shops(place_id) ON DELETE CASCADE;

ALTER TABLE shop_pros_cons_meta
  ADD CONSTRAINT shop_pros_cons_meta_place_id_fkey
  FOREIGN KEY (place_id) REFERENCES coffee_shops(place_id) ON DELETE CASCADE;

ALTER TABLE recommendation_feedback
  ADD CONSTRAINT recommendation_feedback_place_id_fkey
  FOREIGN KEY (place_id) REFERENCES coffee_shops(place_id) ON DELETE CASCADE;

-- 4) user_profiles: redundant surrogate id (PK is user_id)
ALTER TABLE user_profiles DROP COLUMN IF EXISTS id;

-- 5) preference_suggestions: merge legacy columns then drop
UPDATE preference_suggestions
SET label = COALESCE(NULLIF(TRIM(label), ''), NULLIF(TRIM(preference_text), ''))
WHERE preference_text IS NOT NULL;

UPDATE preference_suggestions
SET description = COALESCE(description, reason_text)
WHERE reason_text IS NOT NULL AND TRIM(reason_text) <> '';

ALTER TABLE preference_suggestions DROP COLUMN IF EXISTS preference_text;
ALTER TABLE preference_suggestions DROP COLUMN IF EXISTS reason_text;

-- 6) RLS already enabled on all public tables. Policies below are for
--    anon/authenticated via PostgREST only. Flask uses DATABASE_URL (bypasses RLS).
--    Sensitive tables (users, sessions, favorites, embeddings, …): no policy =>
--    deny for anon/authenticated. Per-user RLS needs Supabase Auth + auth.uid();
--    Cofind uses Flask JWT + public.users.id instead.

DROP POLICY IF EXISTS catalog_select_coffee_shops ON coffee_shops;
DROP POLICY IF EXISTS catalog_select_reviews ON reviews;
DROP POLICY IF EXISTS catalog_select_review_photos ON review_photos;
DROP POLICY IF EXISTS catalog_select_shop_pros_cons ON shop_pros_cons;
DROP POLICY IF EXISTS catalog_select_shop_pros_cons_meta ON shop_pros_cons_meta;
DROP POLICY IF EXISTS catalog_select_shop_votes ON shop_votes;

CREATE POLICY catalog_select_coffee_shops ON coffee_shops
  FOR SELECT TO anon, authenticated USING (true);

CREATE POLICY catalog_select_reviews ON reviews
  FOR SELECT TO anon, authenticated USING (true);

CREATE POLICY catalog_select_review_photos ON review_photos
  FOR SELECT TO anon, authenticated USING (true);

CREATE POLICY catalog_select_shop_pros_cons ON shop_pros_cons
  FOR SELECT TO anon, authenticated USING (true);

CREATE POLICY catalog_select_shop_pros_cons_meta ON shop_pros_cons_meta
  FOR SELECT TO anon, authenticated USING (true);

CREATE POLICY catalog_select_shop_votes ON shop_votes
  FOR SELECT TO anon, authenticated USING (true);

-- Lock down SECURITY DEFINER RPC if present
REVOKE ALL ON FUNCTION public.rls_auto_enable() FROM PUBLIC;
REVOKE ALL ON FUNCTION public.rls_auto_enable() FROM anon, authenticated;

COMMIT;
