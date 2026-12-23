"""
SafeTrip Egypt — Task 8: Extraction Accuracy Evaluation Script
Evaluates MaaS LLM extraction against a labeled CSV of public posts.
Usage:
  export MAAS_ENDPOINT=... MAAS_API_KEY=... MAAS_MODEL=...
  python -m eval.evaluate_extraction eval/sample_posts.csv
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from app.extractor import extract_price_from_post


def evaluate_csv(csv_path: Path, price_tolerance: float = 0.05) -> dict[str, float]:
    total = 0
    spam_correct = 0
    category_correct = 0
    price_correct = 0
    non_spam_total = 0

    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total += 1
            expected_spam = row["expected_is_spam"].strip().lower() == "true"
            extracted = extract_price_from_post(row["post_text"])

            got_spam = extracted is None
            if got_spam == expected_spam:
                spam_correct += 1

            if not expected_spam:
                non_spam_total += 1
                if extracted is not None:
                    if extracted.category == row["expected_category"].strip():
                        category_correct += 1
                    expected_price = float(row["expected_price_egp"])
                    got_price = extracted.price_egp() or 0.0
                    if abs(got_price - expected_price) <= expected_price * price_tolerance:
                        price_correct += 1

    return {
        "total_posts": float(total),
        "spam_accuracy": round(spam_correct / max(total, 1), 3),
        "category_accuracy": round(category_correct / max(non_spam_total, 1), 3),
        "price_accuracy": round(price_correct / max(non_spam_total, 1), 3),
    }


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "sample_posts.csv"
    metrics = evaluate_csv(path)
    print("Evaluation metrics:", metrics)
