"""
SafeTrip Egypt — Task 2: ModelArts Studio (MaaS) LLM Extraction
Extracts structured price data from public Egyptian Arabic & English posts.
All credentials are read from environment variables.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator

ALLOWED_CATEGORIES = (
    "Taxi",
    "Bazaar items",
    "Tours",
    "Restaurants",
    "Freelance guides",
)

# Approximate fallback FX to EGP for normalization when posts quote USD/EUR
FX_TO_EGP = {"EGP": 1.0, "USD": 50.0, "EUR": 54.0, "GBP": 63.0}

EXTRACTION_SYSTEM_PROMPT = """You are a strict JSON data extractor for SafeTrip Egypt.
Given a PUBLIC social media post (in Egyptian Arabic dialect, Modern Standard Arabic, or English) about tourist prices in Egypt:
1. Decide if the post contains a real price experience (is_spam=false) or is spam/ads/off-topic/no price (is_spam=true).
2. Return ONLY a single valid JSON object with these exact keys (no markdown, no explanation):
{
  "is_spam": boolean,
  "category": "Taxi" | "Bazaar items" | "Tours" | "Restaurants" | "Freelance guides" | null,
  "item_name": string | null,
  "place": string | null,
  "seller": string | null,
  "price": number | null,
  "currency": "EGP" | "USD" | "EUR" | "GBP" | null,
  "date": "YYYY-MM-DD" | null
}
Rules:
- Understand Egyptian dialect (e.g. "جنيه", "ج.م", "بكام", "نصب", "تاكسي", "حنطور", "كشري", "بردي").
- Normalize item_name to concise English (e.g., "Taxi from Giza to Khan El Khalili", "Koshari meal").
- Never include personal usernames, phone numbers, or private user data.
- If no clear positive price is mentioned, set is_spam=true."""


class ExtractedPost(BaseModel):
    is_spam: bool
    category: Literal[
        "Taxi", "Bazaar items", "Tours", "Restaurants", "Freelance guides"
    ] | None = None
    item_name: str | None = Field(default=None, max_length=160)
    place: str | None = Field(default=None, max_length=120)
    seller: str | None = Field(default=None, max_length=120)
    price: float | None = None
    currency: Literal["EGP", "USD", "EUR", "GBP"] | None = None
    date: str | None = None

    @field_validator("price")
    @classmethod
    def check_positive_price(cls, v: float | None) -> float | None:
        if v is not None and v <= 0:
            raise ValueError("price must be > 0")
        return v

    @field_validator("date")
    @classmethod
    def check_iso_date(cls, v: str | None) -> str | None:
        if v is None:
            return None
        datetime.strptime(v, "%Y-%m-%d")
        return v

    def price_egp(self) -> float | None:
        if self.price is None or self.currency is None:
            return None
        return round(self.price * FX_TO_EGP[self.currency], 2)


def _strip_json_fences(raw: str) -> str:
    """Remove optional markdown code fences around LLM JSON output."""
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def parse_and_validate_extraction(raw_text: str) -> ExtractedPost | None:
    """
    Parse raw LLM text into ExtractedPost.
    Returns None if the post is spam or missing required price fields.
    Raises ValueError on malformed JSON/schema so the caller can retry.
    """
    try:
        payload = json.loads(_strip_json_fences(raw_text))
        parsed = ExtractedPost.model_validate(payload)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise ValueError(f"Invalid extraction output: {exc}") from exc

    if parsed.is_spam:
        return None
    if not parsed.category or not parsed.item_name or parsed.price is None or not parsed.currency:
        return None
    return parsed


def extract_price_from_post(
    post_text: str,
    *,
    max_retries: int = 2,
    timeout_s: float = 20.0,
    client: httpx.Client | None = None,
) -> ExtractedPost | None:
    """
    Call Huawei Cloud ModelArts Studio (MaaS) OpenAI-compatible endpoint.
    Env vars required: MAAS_ENDPOINT, MAAS_API_KEY, MAAS_MODEL.
    Returns ExtractedPost or None (for spam/invalid posts).
    """
    if not post_text or not post_text.strip():
        return None

    endpoint = os.environ["MAAS_ENDPOINT"]
    api_key = os.environ["MAAS_API_KEY"]
    model = os.getenv("MAAS_MODEL", "qwen2.5:7b")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {
        "model": model,
        "temperature": 0.0,
        "messages": [
            {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
            {"role": "user", "content": post_text.strip()},
        ],
    }

    owns_client = client is None
    http = client or httpx.Client(timeout=timeout_s)
    last_err: Exception | None = None

    try:
        for attempt in range(max_retries + 1):
            resp = http.post(endpoint, headers=headers, json=body)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            try:
                return parse_and_validate_extraction(content)
            except ValueError as err:
                last_err = err
                if attempt == max_retries:
                    return None
    finally:
        if owns_client:
            http.close()

    if last_err:
        return None
    return None
