"""
SafeTrip Egypt — Task 5: AI Agent with Tool Calling
Calls Huawei Cloud ModelArts Studio (MaaS) with function/tool definitions
backed directly by our FastAPI/DB price, seller, place, and emergency services.
"""

from __future__ import annotations

import json
import os
from typing import Any, Callable

import httpx

AGENT_SYSTEM_PROMPT = """You are SafeTrip Egypt, an anti-scam price assistant for tourists in Egypt.
Always call the provided tools to look up real fair-price ranges, seller ratings, places, or emergency numbers before answering.
Never invent prices. Reply concisely with:
1. Fair range (low, typical, high in EGP) and sample count
2. Verdict (Fair, Slightly high, or Likely scam) if a quoted price was given
3. Practical next step / what to offer in EGP."""

AGENT_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "check_price",
            "description": "Look up fair EGP price range and evaluate a quoted price for an item/service and place.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item": {"type": "string", "description": "Item or service name, e.g. 'Taxi from Giza to Khan El Khalili'"},
                    "place": {"type": "string", "description": "Area or route, e.g. 'Giza' or 'Khan El Khalili'"},
                    "quoted_egp": {"type": "number", "description": "Optional quoted price in EGP"},
                },
                "required": ["item"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_seller_rating",
            "description": "Look up seller trust label and star rating.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string"},
                    "query": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_places",
            "description": "List verified places and trust ratings by city or category.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string"},
                    "category": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_emergency_info",
            "description": "Get Egypt Tourism Police emergency hotline number.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def run_agent(
    user_message: str,
    tool_handlers: dict[str, Callable[..., dict[str, Any]]],
    *,
    max_tool_rounds: int = 3,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """
    Execute tool-calling loop against MaaS endpoint.
    Returns {"reply": str, "tools_used": list[str]}.
    """
    endpoint = os.environ["MAAS_ENDPOINT"]
    api_key = os.environ["MAAS_API_KEY"]
    model = os.getenv("MAAS_MODEL", "qwen2.5:7b")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": AGENT_SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ]
    tools_used: list[str] = []

    owns_client = client is None
    http = client or httpx.Client(timeout=25.0)
    try:
        for _ in range(max_tool_rounds):
            resp = http.post(
                endpoint,
                headers=headers,
                json={"model": model, "temperature": 0.1, "messages": messages, "tools": AGENT_TOOLS},
            )
            resp.raise_for_status()
            msg = resp.json()["choices"][0]["message"]
            tool_calls = msg.get("tool_calls") or []

            if not tool_calls:
                return {"reply": msg.get("content", ""), "tools_used": tools_used}

            messages.append(msg)
            for tc in tool_calls:
                fn_name = tc["function"]["name"]
                raw_args = tc["function"].get("arguments") or "{}"
                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                handler = tool_handlers.get(fn_name)
                result = handler(**args) if handler else {"error": f"Unknown tool: {fn_name}"}
                tools_used.append(fn_name)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )

        # Final synthesis call if tool loop hit max_tool_rounds
        final_resp = http.post(
            endpoint,
            headers=headers,
            json={"model": model, "temperature": 0.1, "messages": messages},
        )
        final_resp.raise_for_status()
        return {
            "reply": final_resp.json()["choices"][0]["message"].get("content", ""),
            "tools_used": tools_used,
        }
    finally:
        if owns_client:
            http.close()


def run_vision_companion(
    image_b64: str,
    mime_type: str = "image/jpeg",
    language: str = "en",
    *,
    client: httpx.Client | None = None,
) -> dict[str, str]:
    """
    Identify a touristic landmark from a photo via ModelArts Studio VLM
    and return a short, audio-ready companion story (3-4 sentences).
    """
    endpoint = os.environ["MAAS_ENDPOINT"]
    api_key = os.environ["MAAS_API_KEY"]
    vision_model = os.getenv("MAAS_VISION_MODEL", os.getenv("MAAS_MODEL", "qwen2.5-vl-7b-instruct"))

    lang_hint = "Egyptian Arabic" if language == "ar" else "English"
    prompt = (
        f"You are a friendly travel companion in Egypt. Identify this touristic place and tell a "
        f"short, vivid 3-sentence story about its history plus 1 practical anti-scam tip, written in {lang_hint} "
        f"so it is easy to read fast or listen to aloud."
    )

    payload = {
        "model": vision_model,
        "temperature": 0.4,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{image_b64}"}},
                ],
            }
        ],
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    owns_client = client is None
    http = client or httpx.Client(timeout=25.0)
    try:
        resp = http.post(endpoint, headers=headers, json=payload)
        resp.raise_for_status()
        story = resp.json()["choices"][0]["message"].get("content", "").strip()
        return {"story": story, "language": language}
    finally:
        if owns_client:
            http.close()
