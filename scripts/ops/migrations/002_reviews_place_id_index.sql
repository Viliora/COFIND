-- Mempercepat filter scope ANN: WHERE r.place_id IN (...)
CREATE INDEX IF NOT EXISTS idx_reviews_place_id ON public.reviews (place_id);
