"""
SafeTrip Egypt — Task 4: FastAPI Backend with DCS Redis Caching
Endpoints:
- GET  /price-check
- GET  /seller-rating
- GET  /places
- POST /agent
- GET  /emergency
"""

from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any

import psycopg
import redis
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from .agent import run_agent, run_vision_companion
from .pricing import assess_quoted_price, compute_fair_range

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("safetrip.api")

CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "300"))
TOURISM_POLICE_NUMBER = os.getenv("TOURISM_POLICE_NUMBER", "126")

app = FastAPI(title="SafeTrip Egypt API", version="1.0.0")


def get_db_conn() -> psycopg.Connection:
    """Create a PostgreSQL connection from DATABASE_URL env var."""
    return psycopg.connect(os.environ["DATABASE_URL"])


def get_redis_client() -> redis.Redis | None:
    """Return a DCS Redis client if REDIS_URL is configured; fail open if unavailable."""
    url = os.getenv("REDIS_URL")
    if not url:
        return None
    return redis.Redis.from_url(url, decode_responses=True, socket_timeout=2.0)


def _cache_get(key: str) -> dict[str, Any] | None:
    r = get_redis_client()
    if not r:
        return None
    try:
        raw = r.get(key)
        return json.loads(raw) if raw else None
    except Exception as exc:
        logger.warning("Redis GET failed (%s): %s", key, exc)
        return None


def _cache_set(key: str, payload: dict[str, Any], ttl: int = CACHE_TTL_SECONDS) -> None:
    r = get_redis_client()
    if not r:
        return
    try:
        r.setex(key, ttl, json.dumps(payload, ensure_ascii=False))
    except Exception as exc:
        logger.warning("Redis SETEX failed (%s): %s", key, exc)


def lookup_price_check(item: str, place: str | None = None, quoted_egp: float | None = None) -> dict[str, Any]:
    cache_key = f"price:{item.lower().strip()}:{(place or '').lower().strip()}"
    cached = _cache_get(cache_key)

    if cached:
        fair_range_data = cached
    else:
        sql = """
            SELECT p.price_egp
            FROM prices p
            LEFT JOIN places pl ON pl.id = p.place_id
            WHERE LOWER(p.item_name) LIKE LOWER(%s)
              AND (%s IS NULL OR LOWER(COALESCE(pl.area, p.place_text, '')) LIKE LOWER(%s))
            ORDER BY p.posted_at DESC
            LIMIT 200
        """
        place_like = f"%{place}%" if place else None
        with get_db_conn() as conn, conn.cursor() as cur:
            cur.execute(sql, (f"%{item}%", place, place_like))
            rows = [float(r[0]) for r in cur.fetchall()]

        if not rows:
            raise HTTPException(status_code=404, detail="No price samples found for this item/place.")

        pr = compute_fair_range(item_name=item, place=place or "Egypt", raw_prices_egp=rows)
        fair_range_data = {
            "item": pr.item_name,
            "place": pr.place,
            "low_egp": pr.low,
            "typical_egp": pr.typical,
            "high_egp": pr.high,
            "sample_count": pr.sample_count,
        }
        _cache_set(cache_key, fair_range_data)

    if quoted_egp is None:
        return fair_range_data

    from .pricing import PriceRange

    pr_obj = PriceRange(
        item_name=fair_range_data["item"],
        place=fair_range_data["place"],
        low=fair_range_data["low_egp"],
        typical=fair_range_data["typical_egp"],
        high=fair_range_data["high_egp"],
        sample_count=fair_range_data["sample_count"],
    )
    assessment = assess_quoted_price(pr_obj, quoted_egp)
    return {
        **fair_range_data,
        "quoted_egp": assessment.quoted_egp,
        "verdict": assessment.verdict,
        "scam_risk": assessment.scam_risk,
        "recommended_offer_egp": assessment.recommended_offer_egp,
    }


def lookup_sellers(category: str | None = None, query: str | None = None) -> dict[str, Any]:
    cache_key = f"sellers:{(category or 'all').lower()}:{(query or '').lower()}"
    if cached := _cache_get(cache_key):
        return cached

    sql = """
        SELECT s.id::text, s.name_en, s.name_ar, s.category, s.trust_label, s.avg_rating::float, s.rating_count,
               COALESCE(pl.area, '') AS area
        FROM sellers s
        LEFT JOIN places pl ON pl.id = s.place_id
        WHERE (%s IS NULL OR s.category = %s)
          AND (%s IS NULL OR LOWER(s.name_en) LIKE LOWER(%s))
        ORDER BY s.avg_rating DESC
        LIMIT 50
    """
    q_like = f"%{query}%" if query else None
    with get_db_conn() as conn, conn.cursor() as cur:
        cur.execute(sql, (category, category, query, q_like))
        items = [
            {
                "id": r[0], "name_en": r[1], "name_ar": r[2], "category": r[3],
                "trust_label": r[4], "avg_rating": r[5], "rating_count": r[6], "area": r[7],
            }
            for r in cur.fetchall()
        ]
    payload = {"sellers": items}
    _cache_set(cache_key, payload)
    return payload


def lookup_places(city: str | None = None, category: str | None = None) -> dict[str, Any]:
    cache_key = f"places:{(city or 'all').lower()}:{(category or 'all').lower()}"
    if cached := _cache_get(cache_key):
        return cached

    sql = """
        SELECT id::text, name_en, name_ar, area, city, category, trust_label
        FROM places
        WHERE (%s IS NULL OR LOWER(city) = LOWER(%s))
          AND (%s IS NULL OR category = %s)
        ORDER BY name_en ASC
        LIMIT 100
    """
    with get_db_conn() as conn, conn.cursor() as cur:
        cur.execute(sql, (city, city, category, category))
        items = [
            {
                "id": r[0], "name_en": r[1], "name_ar": r[2],
                "area": r[3], "city": r[4], "category": r[5], "trust_label": r[6],
            }
            for r in cur.fetchall()
        ]
    payload = {"places": items}
    _cache_set(cache_key, payload)
    return payload


def get_emergency_payload() -> dict[str, Any]:
    return {
        "service": "Egypt Tourism Police",
        "number": TOURISM_POLICE_NUMBER,
        "note": "Demo configuration — verify local emergency number before travel.",
    }


@app.get("/price-check")
def price_check(
    item: str = Query(..., min_length=2),
    place: str | None = Query(default=None),
    quoted_egp: float | None = Query(default=None, gt=0),
) -> dict[str, Any]:
    return lookup_price_check(item=item, place=place, quoted_egp=quoted_egp)


@app.get("/seller-rating")
def seller_rating(
    category: str | None = Query(default=None),
    query: str | None = Query(default=None),
) -> dict[str, Any]:
    return lookup_sellers(category=category, query=query)


@app.get("/places")
def places(
    city: str | None = Query(default=None),
    category: str | None = Query(default=None),
) -> dict[str, Any]:
    return lookup_places(city=city, category=category)


@app.get("/emergency")
def emergency() -> dict[str, Any]:
    return get_emergency_payload()


class AgentRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=600)


@app.post("/agent")
def agent_endpoint(req: AgentRequest) -> dict[str, Any]:
    handlers = {
        "check_price": lambda **kw: lookup_price_check(**kw),
        "get_seller_rating": lambda **kw: lookup_sellers(**kw),
        "get_places": lambda **kw: lookup_places(**kw),
        "get_emergency_info": lambda **kw: get_emergency_payload(),
    }
    return run_agent(req.message, handlers)


@app.post("/agent/photo-story")
async def agent_photo_story(
    photo: UploadFile = File(...),
    language: str = Form("en"),
) -> dict[str, str]:
    raw = await photo.read()
    if not raw or len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Upload an image under 5 MB.")
    b64 = base64.b64encode(raw).decode("ascii")
    return run_vision_companion(b64, mime_type=photo.content_type or "image/jpeg", language=language)
