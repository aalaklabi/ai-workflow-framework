"""Prepare, independently verify, approve and render a data-backed briefing."""

import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit

CONTRACT = "analytics-brief/v1"
FIELD = re.compile(r"[a-z][a-z0-9_]{0,39}")
PERIOD = re.compile(r"\d{4}-(0[1-9]|1[0-2])")
MONEY = re.compile(r"-?\d{1,12}(\.\d{1,2})?")
MAX_BYTES = 1_000_000


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha(value):
    return hashlib.sha256(value).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def inputs(brief_path, data_path):
    brief = read_json(brief_path)
    required = {"question", "metric", "period_field", "unit", "periods", "source_url"}
    if not isinstance(brief, dict) or set(brief) != required:
        raise ValueError("Unexpected briefing fields")
    metric, period_field = brief["metric"], brief["period_field"]
    if any(not isinstance(v, str) or not FIELD.fullmatch(v) for v in (metric, period_field)):
        raise ValueError("Invalid field name")
    if metric == period_field:
        raise ValueError("Metric and period fields must differ")
    periods = brief["periods"]
    if (not isinstance(periods, list) or not (2 <= len(periods) <= 12)
            or any(not isinstance(p, str) or not PERIOD.fullmatch(p) for p in periods)
            or len(set(periods)) != len(periods)):
        raise ValueError("Choose between two and twelve unique YYYY-MM periods")
    if not isinstance(brief["question"], str) or not 0 < len(brief["question"].strip()) <= 200:
        raise ValueError("Write a short briefing question")
    if not isinstance(brief["unit"], str) or not re.fullmatch(r"[A-Z]{2,8}", brief["unit"]):
        raise ValueError("Use a short unit, such as USD or SAR")
    source = urlsplit(brief["source_url"])
    if source.scheme != "https" or not source.hostname or source.username or source.password:
        raise ValueError("Provide an HTTPS source URL without credentials")
    data = data_path.read_bytes()
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Provide a non-empty, approved aggregate CSV up to 1 MB")
    rows = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    if not rows.fieldnames or len(set(rows.fieldnames)) != len(rows.fieldnames) or not {metric, period_field} <= set(rows.fieldnames):
        raise ValueError("CSV must provide unique headers and both requested fields")
    selected = []
    for number, row in enumerate(rows, 2):
        period = row.get(period_field)
        if None in row or not period or not PERIOD.fullmatch(period):
            raise ValueError(f"Malformed CSV row {number}")
        if period not in periods:
            continue
        amount = row.get(metric)
        if not amount or not MONEY.fullmatch(amount):
            raise ValueError(f"Invalid decimal value on row {number}")
        selected.append((period, Decimal(amount)))
    found = {period for period, _ in selected}
    if found != set(periods):
        raise ValueError("Missing selected periods: " + ", ".join(sorted(set(periods) - found)))
    return brief, sha(data), selected


def context(brief, source_sha, rows):
    totals, counts = Counter(), Counter()
    for period, amount in rows:
        totals[period] += amount
        counts[period] += 1
    return {
        "contract": CONTRACT, "question": brief["question"], "source_url": brief["source_url"],
        "source_sha256": source_sha, "brief_sha256": sha(encoded(brief)), "unit": brief["unit"],
        "evidence": [{"period": p, "total": f"{totals[p]:.2f}", "rows": counts[p]} for p in brief["periods"]],
        "constraints": ["Use only the evidence provided", "Return the draft schema without extra claims"],
    }


def draft(packet):
    return {"contract": CONTRACT, "context_sha256": sha(encoded(packet)),
            "claims": [{"period": item["period"], "total": item["total"]} for item in packet["evidence"]]}


def verify(brief, source_sha, rows, proposed):
    packet = context(brief, source_sha, rows)
    if not isinstance(proposed, dict) or set(proposed) != {"contract", "context_sha256", "claims"}:
        raise ValueError("Draft has unexpected or missing fields")
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE evidence(period TEXT NOT NULL, smallest_unit INTEGER NOT NULL)")
        db.executemany("INSERT INTO evidence VALUES (?, ?)", ((p, int(a * 100)) for p, a in rows))
        independent = dict(db.execute("SELECT period, SUM(smallest_unit) FROM evidence GROUP BY period"))
    expected = [{"period": p, "total": f"{Decimal(independent[p]) / 100:.2f}"} for p in brief["periods"]]
    if proposed["contract"] != CONTRACT or proposed["context_sha256"] != sha(encoded(packet)):
        raise ValueError("Draft context does not match the approved source and brief")
    if proposed["claims"] != expected:
        raise ValueError("At least one claim differs from the independent SQLite totals")
    return {"status": "verified", "context_sha256": sha(encoded(packet)), "draft_sha256": sha(encoded(proposed)),
            "periods_checked": len(expected)}


def render(brief, source_sha, proposed, approved):
    if not isinstance(approved.get("reviewer"), str) or not approved["reviewer"].strip():
        raise ValueError("An explicit reviewer name is required")
    return "\n".join([
        "# " + brief["question"].strip().replace("\n", " "), "",
        "| Period | " + brief["unit"] + " |", "| --- | ---: |",
        *(f"| {item['period']} | {item['total']} |" for item in proposed["claims"]), "",
        f"Source: {brief['source_url']}", f"SHA-256: {source_sha}",
        f"Human reviewer: {approved['reviewer'].strip().replace(chr(10), ' ')}", "",
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="step", required=True)
    for step in ("prepare", "draft", "verify", "approve", "release"):
        command = commands.add_parser(step)
        if step in ("prepare", "verify", "release"):
            command.add_argument("brief", type=Path)
            command.add_argument("data", type=Path)
        if step == "draft":
            command.add_argument("context", type=Path)
        if step in ("verify", "release"):
            command.add_argument("draft", type=Path)
        if step in ("approve", "release"):
            command.add_argument("review", type=Path)
        if step == "approve":
            command.add_argument("--reviewer", required=True)
        if step == "release":
            command.add_argument("approval", type=Path)
        command.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.step in ("prepare", "verify", "release"):
            brief, source_sha, rows = inputs(args.brief, args.data)
        if args.step == "prepare":
            result = context(brief, source_sha, rows)
        elif args.step == "draft":
            result = draft(read_json(args.context))
        elif args.step == "verify":
            result = verify(brief, source_sha, rows, read_json(args.draft))
        elif args.step == "approve":
            review = read_json(args.review)
            if review.get("status") != "verified" or not args.reviewer.strip():
                raise ValueError("A verified draft and named reviewer are required")
            result = {"decision": "approved", "reviewer": args.reviewer.strip(),
                      "review_sha256": sha(encoded(review))}
        else:
            proposed, approval = read_json(args.draft), read_json(args.approval)
            verified = verify(brief, source_sha, rows, proposed)
            if (read_json(args.review) != verified or approval.get("decision") != "approved"
                    or approval.get("review_sha256") != sha(encoded(verified))):
                raise ValueError("Stale or missing approval for this exact briefing")
            args.out.write_text(render(brief, source_sha, proposed, approval), encoding="utf-8")
            print(f"Rendered approved briefing: {args.out}")
            return 0
        write_json(args.out, result)
        print(f"Saved {args.step}: {args.out}")
        return 0
    except (ValueError, TypeError, KeyError, OSError, InvalidOperation) as exc:
        parser.exit(2, f"Blocked: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
