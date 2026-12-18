#!/usr/bin/env python3
"""SplitProof — exact group-money splitting that never loses a cent.

Built for the Code Olympics Winter Championship 2026, Precision lane.
Standard library only. All money is integer minor units (cents/sen);
all proportional maths is exact rational arithmetic (fractions.Fraction),
so allocations always sum back to the total — provably, and tested.
"""
from __future__ import annotations

import argparse
import calendar
import hashlib
import html
import json
import re
import sys
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

MAX_MINOR = 10**15          # reject absurd amounts instead of overflowing trust
MAX_PEOPLE = 10_000
MAX_ITEMS = 10_000


class InputError(ValueError):
    """Any hostile or malformed input. CLI turns this into a clean message."""


# ---------------------------------------------------------------- money parse
_CURRENCY = re.compile(r"^(?:rp\.?|idr|usd|\$|€|£)\s*", re.IGNORECASE)


def parse_money(text, *, locale="auto"):
    """Parse a money string to integer minor units.

    Accepts Indonesian (1.500.000,50) and English (1,500,000.50) grouping,
    an optional currency prefix, and plain integers. Rejects negatives,
    more than 2 decimal places, bad grouping, empty and non-numeric input.
    With locale="auto" a lone separator followed by exactly 3 digits and
    nothing else (e.g. "1.500") is read as thousands grouping, the
    Indonesian convention; pass locale="en" to read it as a decimal.
    """
    if isinstance(text, bool) or text is None:
        raise InputError(f"not a money amount: {text!r}")
    if isinstance(text, int):
        if text < 0 or text > MAX_MINOR // 100:
            raise InputError(f"amount out of range: {text!r}")
        return text * 100
    if not isinstance(text, str):
        raise InputError(f"not a money amount: {text!r}")
    s = _CURRENCY.sub("", text.strip())
    s = s.replace(" ", "").replace("\u00a0", "")
    if not s:
        raise InputError("empty money amount")
    if s[0] in "+-":
        raise InputError(f"signed amounts are not accepted: {text!r}")
    if not re.fullmatch(r"[0-9.,]+", s):
        raise InputError(f"not a money amount: {text!r}")

    def grouped_int(part, sep):
        groups = part.split(sep)
        if any(not g.isdigit() for g in groups):
            raise InputError(f"bad digit grouping: {text!r}")
        if len(groups) > 1:
            if not (1 <= len(groups[0]) <= 3) or any(len(g) != 3 for g in groups[1:]):
                raise InputError(f"bad digit grouping: {text!r}")
        return "".join(groups)

    has_dot, has_comma = "." in s, "," in s
    if has_dot and has_comma:
        dec_sep = "." if s.rfind(".") > s.rfind(",") else ","
        grp_sep = "," if dec_sep == "." else "."
        whole, _, frac = s.rpartition(dec_sep)
        whole_digits = grouped_int(whole, grp_sep)
    elif has_dot or has_comma:
        sep = "." if has_dot else ","
        parts = s.split(sep)
        if len(parts) > 2:                       # repeated sep = grouping
            whole_digits, frac = grouped_int(s, sep), ""
        elif len(parts[1]) == 3 and parts[0] not in ("", "0") and locale != "en":
            whole_digits, frac = grouped_int(s, sep), ""   # 1.500 = 1500
        else:
            whole_digits, frac = parts[0] or "0", parts[1]
            if not whole_digits.isdigit():
                raise InputError(f"not a money amount: {text!r}")
    else:
        whole_digits, frac = s, ""
    if len(frac) > 2:
        raise InputError(f"more than 2 decimal places: {text!r}")
    if frac and not frac.isdigit():
        raise InputError(f"not a money amount: {text!r}")
    minor = int(whole_digits) * 100 + int((frac + "00")[:2] or 0)
    if minor > MAX_MINOR:
        raise InputError(f"amount too large: {text!r}")
    return minor


def format_money(minor, *, currency="Rp", locale="id"):
    """Format integer minor units; id: Rp1.500.000,50  en: $1,500,000.50"""
    if isinstance(minor, bool) or not isinstance(minor, int):
        raise InputError(f"minor units must be int: {minor!r}")
    sign = "-" if minor < 0 else ""
    whole, frac = divmod(abs(minor), 100)
    grp, dec = (".", ",") if locale == "id" else (",", ".")
    digits = f"{whole:,}".replace(",", grp)
    return f"{sign}{currency}{digits}{dec}{frac:02d}"


# ---------------------------------------------------------------- allocation
def _weight(value):
    if isinstance(value, bool) or value is None:
        raise InputError(f"bad weight: {value!r}")
    try:
        w = Fraction(str(value)) if not isinstance(value, Fraction) else value
    except (ValueError, ZeroDivisionError):
        raise InputError(f"bad weight: {value!r}") from None
    if w < 0:
        raise InputError(f"negative weight: {value!r}")
    if w > 10**9:
        raise InputError(f"weight too large: {value!r}")
    return w


def allocate(total_minor, weights):
    """Split total_minor proportionally; result sums EXACTLY to total.

    Largest-remainder method over exact fractions; ties break by input
    order, so the same input always yields the same output. Zero-weight
    entries receive zero. A zero total allocates all zeros.
    """
    if isinstance(total_minor, bool) or not isinstance(total_minor, int):
        raise InputError(f"total must be int minor units: {total_minor!r}")
    if total_minor < 0 or total_minor > MAX_MINOR:
        raise InputError(f"total out of range: {total_minor!r}")
    ws = [_weight(w) for w in weights]
    if not ws:
        raise InputError("no recipients")
    if len(ws) > MAX_PEOPLE:
        raise InputError("too many recipients")
    total_w = sum(ws)
    if total_w == 0:
        if total_minor == 0:
            return [0] * len(ws)
        raise InputError("all weights are zero but total is not")
    exact = [Fraction(total_minor) * w / total_w for w in ws]
    floors = [e.numerator // e.denominator for e in exact]
    leftover = total_minor - sum(floors)
    order = sorted(range(len(ws)),
                   key=lambda i: (-(exact[i] - floors[i]), i))
    for i in order[:leftover]:
        floors[i] += 1
    assert sum(floors) == total_minor
    return floors


def _names(raw, field="people"):
    if not isinstance(raw, list) or not raw:
        raise InputError(f"{field} must be a non-empty list")
    if len(raw) > MAX_PEOPLE:
        raise InputError(f"too many {field}")
    names = []
    for n in raw:
        if not isinstance(n, str) or not n.strip():
            raise InputError(f"bad name in {field}: {n!r}")
        names.append(n.strip())
    if len(set(names)) != len(names):
        raise InputError(f"duplicate names in {field}")
    return names


def _percent(value, field):
    if value is None:
        return Fraction(0)
    p = _weight(value)
    if p > 1000:
        raise InputError(f"{field} percent too large: {value!r}")
    return p / 100


def split_bill(spec):
    """Split a bill spec (dict) exactly. Returns a JSON-ready dict.

    spec: {people:[...], items:[{name, price, shared_by?|weights?}],
           tax_percent?, service_percent?, discount_percent?,
           discount_amount?, paid_by?}
    Charges (tax/service/discount) are allocated in proportion to each
    person's item subtotal; if every subtotal is zero they split equally.
    Per-person totals always sum to the grand total.
    """
    if not isinstance(spec, dict):
        raise InputError("bill spec must be a JSON object")
    people = _names(spec.get("people"))
    items = spec.get("items")
    if not isinstance(items, list) or not items:
        raise InputError("items must be a non-empty list")
    if len(items) > MAX_ITEMS:
        raise InputError("too many items")
    idx = {p: i for i, p in enumerate(people)}
    subtotal = [0] * len(people)
    item_rows = []
    for item in items:
        if not isinstance(item, dict):
            raise InputError(f"bad item: {item!r}")
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            raise InputError(f"item needs a name: {item!r}")
        price = parse_money(item.get("price"))
        if "weights" in item and item["weights"] is not None:
            wmap = item["weights"]
            if not isinstance(wmap, dict) or not wmap:
                raise InputError(f"bad weights for {name!r}")
            weights = [0] * len(people)
            for person, w in wmap.items():
                if person not in idx:
                    raise InputError(f"unknown person {person!r} in {name!r}")
                weights[idx[person]] = w
        else:
            shared = item.get("shared_by") or people
            shared = _names(shared, "shared_by")
            weights = [0] * len(people)
            for person in shared:
                if person not in idx:
                    raise InputError(f"unknown person {person!r} in {name!r}")
                weights[idx[person]] = 1
        shares = allocate(price, weights)
        for i, share in enumerate(shares):
            subtotal[i] += share
        item_rows.append({"name": name.strip(), "price_minor": price,
                          "shares": {people[i]: s for i, s in enumerate(shares) if s}})
    items_total = sum(subtotal)

    def charge(rate, sign):
        amount = Fraction(items_total) * rate
        # round half-up to the nearest minor unit, exactly
        rounded = (amount.numerator * 2 + amount.denominator) // (2 * amount.denominator)
        base = subtotal if items_total else [1] * len(people)
        return sign * rounded, [sign * s for s in allocate(rounded, base)]

    tax_total, tax = charge(_percent(spec.get("tax_percent"), "tax"), 1)
    svc_total, svc = charge(_percent(spec.get("service_percent"), "service"), 1)
    disc_total, disc = charge(_percent(spec.get("discount_percent"), "discount"), -1)
    if spec.get("discount_amount") is not None:
        amt = parse_money(spec["discount_amount"])
        base = subtotal if items_total else [1] * len(people)
        disc_total -= amt
        disc = [d - s for d, s in zip(disc, allocate(amt, base))]
    grand = items_total + tax_total + svc_total + disc_total
    if grand < 0:
        raise InputError("discount exceeds the bill total")
    totals = [subtotal[i] + tax[i] + svc[i] + disc[i] for i in range(len(people))]
    assert sum(totals) == grand
    paid_by = spec.get("paid_by")
    if paid_by is not None and paid_by not in idx:
        raise InputError(f"unknown paid_by: {paid_by!r}")
    result = {
        "people": people, "items": item_rows,
        "items_total_minor": items_total, "tax_minor": tax_total,
        "service_minor": svc_total, "discount_minor": disc_total,
        "grand_total_minor": grand,
        "per_person": {people[i]: {"items_minor": subtotal[i], "tax_minor": tax[i],
                                   "service_minor": svc[i], "discount_minor": disc[i],
                                   "total_minor": totals[i]}
                       for i in range(len(people))},
    }
    if paid_by:
        result["settlement"] = {p: totals[idx[p]] for p in people if p != paid_by}
        result["paid_by"] = paid_by
    return result


# ------------------------------------------------------------------- arisan
def _add_months(d, months):
    month = d.month - 1 + months
    year, month = d.year + month // 12, month % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])  # Jan 31 -> Feb 28/29
    return date(year, month, day)


def arisan_schedule(spec):
    """Rotating-savings (arisan) schedule: everyone pays in each round,
    one member takes the pot, rotating until all have received once."""
    if not isinstance(spec, dict):
        raise InputError("schedule spec must be a JSON object")
    members = _names(spec.get("members"), "members")
    if len(members) < 2:
        raise InputError("arisan needs at least 2 members")
    contribution = parse_money(spec.get("contribution"))
    if contribution == 0:
        raise InputError("contribution must be positive")
    raw_start = spec.get("start")
    try:
        start = date.fromisoformat(str(raw_start))
    except ValueError:
        raise InputError(f"bad start date (want YYYY-MM-DD): {raw_start!r}") from None
    every = spec.get("every", "monthly")
    pot = contribution * len(members)
    rounds = []
    for r, receiver in enumerate(members):
        if every == "monthly":
            when = _add_months(start, r)
        elif every == "weekly":
            when = start + timedelta(weeks=r)
        elif isinstance(every, int) and not isinstance(every, bool) and 1 <= every <= 366:
            when = start + timedelta(days=every * r)
        else:
            raise InputError(f"bad 'every': {every!r} (monthly|weekly|days int)")
        rounds.append({"round": r + 1, "date": when.isoformat(),
                       "receiver": receiver, "pot_minor": pot,
                       "contribution_minor": contribution})
    return {"members": members, "rounds": rounds, "pot_minor": pot,
            "total_contributed_minor": pot * len(members)}


# ---------------------------------------------------------------- audit log
def _canonical(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def audit_append(chain, record):
    """Append a record to a hash chain; returns the new entry."""
    if not isinstance(chain, list):
        raise InputError("chain must be a list")
    if not isinstance(record, dict):
        raise InputError("record must be a JSON object")
    prev = chain[-1]["hash"] if chain else "0" * 64
    entry = {"seq": len(chain), "prev": prev, "record": record}
    entry["hash"] = hashlib.sha256(prev.encode() + _canonical(record)).hexdigest()
    chain.append(entry)
    return entry


def audit_verify(chain):
    """True iff every link, sequence number and hash checks out."""
    if not isinstance(chain, list):
        return False
    prev = "0" * 64
    for i, entry in enumerate(chain):
        if not isinstance(entry, dict):
            return False
        if entry.get("seq") != i or entry.get("prev") != prev:
            return False
        expect = hashlib.sha256(
            prev.encode() + _canonical(entry.get("record"))).hexdigest()
        if entry.get("hash") != expect:
            return False
        prev = entry["hash"]
    return True


# -------------------------------------------------------------------- report
def render_html(result, *, currency="Rp"):
    rows = "".join(
        f"<tr><td>{html.escape(p)}</td>"
        f"<td>{format_money(v['items_minor'], currency=currency)}</td>"
        f"<td>{format_money(v['tax_minor'] + v['service_minor'] + v['discount_minor'], currency=currency)}</td>"
        f"<td><strong>{format_money(v['total_minor'], currency=currency)}</strong></td></tr>"
        for p, v in result["per_person"].items())
    return ("<!doctype html><meta charset=utf-8><title>SplitProof</title>"
            "<style>body{font-family:system-ui;margin:2rem}table{border-collapse:collapse}"
            "td,th{border:1px solid #ccc;padding:.4rem .8rem;text-align:right}"
            "td:first-child{text-align:left}</style>"
            f"<h1>SplitProof</h1><p>Grand total "
            f"<strong>{format_money(result['grand_total_minor'], currency=currency)}</strong>"
            " — shares sum exactly, to the cent.</p>"
            "<table><tr><th>Person</th><th>Items</th><th>Tax/service/discount</th>"
            f"<th>Total</th></tr>{rows}</table>")


DEMO_BILL = {
    "people": ["Treza", "Ana", "Budi"],
    "items": [
        {"name": "Nasi padang x3", "price": "Rp135.000"},
        {"name": "Es teh", "price": "Rp15.000", "shared_by": ["Treza", "Ana"]},
        {"name": "Kopi", "price": "28.000", "weights": {"Budi": 2, "Treza": 1}},
    ],
    "tax_percent": 10, "service_percent": 5, "discount_percent": 10,
    "paid_by": "Treza",
}


def _load_spec(path):
    text = sys.stdin.read() if path in (None, "-") else Path(path).read_text("utf-8")
    if len(text) > 5_000_000:
        raise InputError("input too large")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise InputError(f"invalid JSON: {e.msg} at line {e.lineno}") from None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="splitproof", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, help_ in [("split", "split a bill JSON"), ("schedule", "arisan schedule JSON"),
                        ("demo", "run the built-in demo bill")]:
        p = sub.add_parser(name, help=help_)
        p.add_argument("file", nargs="?", help="JSON file (default: stdin)")
        p.add_argument("--html", metavar="OUT", help="also write an HTML report")
    p = sub.add_parser("verify", help="verify an audit-chain JSON file")
    p.add_argument("file", nargs="?")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "demo":
            result = split_bill(DEMO_BILL)
        elif args.cmd == "split":
            result = split_bill(_load_spec(args.file))
        elif args.cmd == "schedule":
            result = arisan_schedule(_load_spec(args.file))
        else:
            chain = _load_spec(args.file)
            ok = audit_verify(chain)
            print(json.dumps({"valid": ok, "entries": len(chain) if isinstance(chain, list) else 0}))
            return 0 if ok else 1
        if getattr(args, "html", None):
            if "per_person" not in result:
                raise InputError("--html is only for split/demo")
            Path(args.html).write_text(render_html(result), "utf-8")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except InputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except (OSError, UnicodeDecodeError) as e:
        print(f"error: cannot read input: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
