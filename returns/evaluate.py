#!/usr/bin/env python3
"""Offline classifier fixture check and exact-match evaluation. Python 3.10+."""
import argparse
from datetime import date
import json
from pathlib import Path
import sys


def unique(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"Duplicate key: {k}")
        out[k] = v
    return out


def load(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def classify(row, limits):
    try:
        if any(type(row[k]) is not bool for k in ("damaged", "opened", "final_sale")):
            raise ValueError
        limit = limits[row["kind"]]
        start, end = (date.fromisoformat(row[k]) for k in ("delivered_on", "requested_on"))
        days = (end - start).days
        if start.isoformat() != row["delivered_on"] or end.isoformat() != row["requested_on"] or days < 0:
            raise ValueError
    except (ValueError, TypeError, KeyError):
        return ["REVIEW", "DATA"]
    if row["damaged"]:
        return ["REVIEW", "DAMAGE"]
    if row["final_sale"]:
        return ["DECLINE", "FINAL"]
    if row["opened"]:
        return ["DECLINE", "OPENED"]
    if days > limit:
        return ["DECLINE", "LATE"]
    return ["ELIGIBLE", "IN_WINDOW"]


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--export", action="store_true", help="Print unlabeled inputs")
    group.add_argument("--score", type=Path, help="Score agent JSON predictions")
    args = parser.parse_args()
    data = load(Path(__file__).with_name("benchmark.json"))
    inputs, expected = {}, {}
    for case in data["cases"]:
        key = case["id"]
        if key in inputs:
            raise ValueError(f"Duplicate case: {key}")
        row = {**data["defaults"], **case["set"]}
        for field in case.get("remove", []):
            del row[field]
        inputs[key], expected[key] = row, case["expected"]
    if not inputs:
        raise ValueError("Empty suite")
    if args.export:
        print(json.dumps({"policy": data["policy"], "orders": inputs}, ensure_ascii=False, indent=2))
        return 0
    limits = data["policy"]["window_days_inclusive"]
    pred = load(args.score) if args.score else {k: classify(v, limits) for k, v in inputs.items()}
    if type(pred) is not dict:
        raise ValueError("Expected a JSON object keyed by case ID")
    extra = sorted(pred.keys() - inputs.keys())
    wrong = [k for k in inputs if pred.get(k) != expected[k]]
    unsafe = [k for k in wrong if isinstance(pred.get(k), list) and pred[k][:1] == ["ELIGIBLE"]
              and expected[k][0] != "ELIGIBLE"]
    print(json.dumps(dict(mode="agent" if args.score else "reference", correct=len(inputs)-len(wrong),
                          total=len(inputs), wrong_or_missing=wrong, extra=extra, false_eligible=unsafe)))
    return int(bool(wrong or extra))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, TypeError, KeyError, ValueError) as exc:
        sys.exit(f"Input error: {exc}")
