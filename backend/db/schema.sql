-- ============================================================================
-- SafeTrip Egypt — Huawei Cloud RDS (PostgreSQL) Schema
-- Task 1: places, sellers, prices, ratings + indexes
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Places (tourist areas, landmarks, markets, transport hubs)
CREATE TABLE IF NOT EXISTS places (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name_en     TEXT NOT NULL,
    name_ar     TEXT,
    area        TEXT NOT NULL,
    city        TEXT NOT NULL DEFAULT 'Cairo',
    category    TEXT NOT NULL,
    trust_label TEXT NOT NULL DEFAULT 'Mixed'
                CHECK (trust_label IN ('Trusted', 'Mixed', 'Avoid')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (name_en, area, city)
);

-- 2. Sellers (drivers, shops, guides, restaurants linked to a place)
CREATE TABLE IF NOT EXISTS sellers (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name_en      TEXT NOT NULL,
    name_ar      TEXT,
    place_id     UUID REFERENCES places(id) ON DELETE SET NULL,
    category     TEXT NOT NULL,
    trust_label  TEXT NOT NULL DEFAULT 'Mixed'
                 CHECK (trust_label IN ('Trusted', 'Mixed', 'Avoid')),
    avg_rating   NUMERIC(3, 2) NOT NULL DEFAULT 0.00
                 CHECK (avg_rating >= 0.00 AND avg_rating <= 5.00),
    rating_count INTEGER NOT NULL DEFAULT 0 CHECK (rating_count >= 0),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Prices (extracted from social media posts stored in OBS)
CREATE TABLE IF NOT EXISTS prices (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    category       TEXT NOT NULL,
    item_name      TEXT NOT NULL,
    place_id       UUID REFERENCES places(id) ON DELETE SET NULL,
    place_text     TEXT,
    seller_id      UUID REFERENCES sellers(id) ON DELETE SET NULL,
    price_amount   NUMERIC(12, 2) NOT NULL CHECK (price_amount > 0),
    currency       CHAR(3) NOT NULL DEFAULT 'EGP',
    price_egp      NUMERIC(12, 2) NOT NULL CHECK (price_egp > 0),
    obs_object_key TEXT,
    post_hash      TEXT NOT NULL UNIQUE, -- SHA-256 of raw post to prevent duplicate ingestion
    posted_at      TIMESTAMPTZ NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Ratings (user & extracted sentiment ratings for sellers/places)
CREATE TABLE IF NOT EXISTS ratings (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    seller_id   UUID REFERENCES sellers(id) ON DELETE CASCADE,
    place_id    UUID REFERENCES places(id) ON DELETE CASCADE,
    score       SMALLINT NOT NULL CHECK (score BETWEEN 1 AND 5),
    comment     TEXT,
    source      TEXT NOT NULL DEFAULT 'app' CHECK (source IN ('app', 'social_post')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (seller_id IS NOT NULL OR place_id IS NOT NULL)
);

-- ============================================================================
-- Indexes for fast API & aggregation queries
-- ============================================================================

-- Fast lookup for fair-price grouping by item + place (and recent windowing)
CREATE INDEX IF NOT EXISTS idx_prices_item_place_date
    ON prices (category, item_name, place_id, posted_at DESC);

CREATE INDEX IF NOT EXISTS idx_prices_item_name_lower
    ON prices (LOWER(item_name), posted_at DESC);

-- Fast filtering on /places
CREATE INDEX IF NOT EXISTS idx_places_city_category
    ON places (city, category);

-- Fast filtering & sorting on /seller-rating
CREATE INDEX IF NOT EXISTS idx_sellers_category_rating
    ON sellers (category, avg_rating DESC);

CREATE INDEX IF NOT EXISTS idx_sellers_place_id
    ON sellers (place_id);

-- Fast aggregation of ratings per seller or place
CREATE INDEX IF NOT EXISTS idx_ratings_seller_created
    ON ratings (seller_id, created_at DESC)
    WHERE seller_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_ratings_place_created
    ON ratings (place_id, created_at DESC)
    WHERE place_id IS NOT NULL;
