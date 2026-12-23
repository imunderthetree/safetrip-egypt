"""
SafeTrip Egypt — Task 8: Unit Tests (pytest)
Covers LLM extraction parsing/retries, IQR fair-price logic, and agent tool calling.
"""

from __future__ import annotations

import json
import httpx
import pytest

from app.agent import run_agent
from app.extractor import extract_price_from_post, parse_and_validate_extraction
from app.pricing import assess_quoted_price, compute_fair_range, remove_iqr_outliers


def test_parse_valid_arabic_dialect_extraction() -> None:
    raw = json.dumps({
        "is_spam": False,
        "category": "Taxi",
        "item_name": "Taxi from Giza to Khan El Khalili",
        "place": "Giza",
        "seller": None,
        "price": 200,
        "currency": "EGP",
        "date": "2026-10-12",
    })
    parsed = parse_and_validate_extraction(raw)
    assert parsed is not None
    assert parsed.category == "Taxi"
    assert parsed.price_egp() == 200.0


def test_parse_fenced_json_and_fx_conversion() -> None:
    raw = """```json
    {"is_spam": false, "category": "Tours", "item_name": "Pyramids half-day tour",
     "place": "Giza", "seller": null, "price": 25, "currency": "USD", "date": null}
    ```"""
    parsed = parse_and_validate_extraction(raw)
    assert parsed is not None
    assert parsed.price_egp() == 1250.0


def test_parse_rejects_spam_and_missing_fields() -> None:
    spam = json.dumps({"is_spam": True, "category": None, "item_name": None, "price": None, "currency": None})
    assert parse_and_validate_extraction(spam) is None

    incomplete = json.dumps({"is_spam": False, "category": "Taxi", "item_name": "Taxi", "price": None, "currency": "EGP"})
    assert parse_and_validate_extraction(incomplete) is None


def test_parse_raises_on_malformed_json() -> None:
    with pytest.raises(ValueError):
        parse_and_validate_extraction("{not valid json")


def test_extract_retries_on_bad_output(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAAS_ENDPOINT", "https://maas.example.com/v1/chat/completions")
    monkeypatch.setenv("MAAS_API_KEY", "test-key")

    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            content = "bad-json"
        else:
            content = json.dumps({
                "is_spam": False,
                "category": "Restaurants",
                "item_name": "Koshari meal",
                "place": "Downtown Cairo",
                "seller": "Abou Tarek",
                "price": 80,
                "currency": "EGP",
                "date": "2026-11-01",
            })
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        res = extract_price_from_post("أكلت كشري بـ 80 جنيه في وسط البلد", client=client)

    assert calls["n"] == 2
    assert res is not None
    assert res.item_name == "Koshari meal"
    assert res.price_egp() == 80.0


def test_iqr_outlier_removal_and_verdicts() -> None:
    raw = [140, 160, 180, 190, 200, 210, 220, 250, 2500]  # 2500 is an extreme outlier
    cleaned = remove_iqr_outliers(raw)
    assert 2500 not in cleaned

    pr = compute_fair_range("Taxi from Giza to Khan El Khalili", "Giza", raw)
    assert pr.low <= pr.typical <= pr.high
    assert pr.sample_count == 8

    fair = assess_quoted_price(pr, 200)
    assert fair.verdict == "Fair"
    assert fair.scam_risk is False

    high = assess_quoted_price(pr, pr.high * 1.2)
    assert high.verdict == "Slightly high"
    assert high.scam_risk is False

    scam = assess_quoted_price(pr, pr.high * 2.0)
    assert scam.verdict == "Likely scam"
    assert scam.scam_risk is True


def test_agent_tool_calling_uses_backend_data(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAAS_ENDPOINT", "https://maas.example.com/v1/chat/completions")
    monkeypatch.setenv("MAAS_API_KEY", "test-key")

    step = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        step["n"] += 1
        if step["n"] == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [{
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [{
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "check_price",
                                    "arguments": json.dumps({
                                        "item": "Taxi from Giza to Khan El Khalili",
                                        "place": "Giza",
                                        "quoted_egp": 300,
                                    }),
                                },
                            }],
                        }
                    }]
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [{
                    "message": {
                        "role": "assistant",
                        "content": "300 EGP is slightly high. Fair range is 140-250 EGP; offer 200 EGP.",
                    }
                }]
            },
        )

    handlers = {
        "check_price": lambda item, place=None, quoted_egp=None: {
            "item": item, "low_egp": 140, "typical_egp": 200, "high_egp": 250, "verdict": "Slightly high"
        }
    }
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        out = run_agent("Is 300 EGP fair for a taxi from Giza to Khan El Khalili?", handlers, client=client)

    assert out["tools_used"] == ["check_price"]
    assert "300 EGP" in out["reply"]
