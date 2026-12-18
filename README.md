# SplitProof

**Code Olympics Winter Championship 2026 — Precision lane.**
Solo entry by Treza Junianto (junikovlak@gmail.com).

Group money splitting that never loses a cent. When friends split a bill
(*patungan*) or run a rotating-savings circle (*arisan*) in Indonesia,
floats and naive rounding quietly eat money and start arguments.
SplitProof does all maths in integer minor units and exact rational
arithmetic (`fractions.Fraction`), allocates by largest remainder with
deterministic tie-breaking, and proves — in its own test suite — that
shares always sum back to the total.

## Run it (Python 3, standard library only, nothing to install)

```bash
python3 splitproof.py demo                       # built-in demo bill
python3 splitproof.py split examples/bill.json   # your bill
python3 splitproof.py split examples/bill.json --html report.html
python3 splitproof.py schedule examples/arisan.json
echo '{"people":["A","B"],"items":[{"name":"x","price":"Rp90.000"}],"tax_percent":10}' \
  | python3 splitproof.py split
```

## Run the tests (one command)

```bash
python3 -m unittest discover -s tests -v
```

22 tests, including 2,000-case and 300-case seeded property tests:
allocations always sum exactly and land within one cent of the exact
rational share; random bills with tax/service/discount always reconcile.

## What it handles

- **Money parsing, both conventions:** `Rp1.500.000,50` (Indonesian) and
  `$1,500,000.50` (English), currency prefixes, plain integers.
  A lone `1.500` reads as thousands (Indonesian convention).
- **Bills:** items shared by subsets or weighted (`{"Budi": 2, "Treza": 1}`),
  tax / service / discount percent and fixed discount amount, allocated
  in proportion to each person's subtotal; settlement list for whoever paid.
- **Arisan schedules:** monthly (with month-end clamping — Jan 31 → Feb 29
  in a leap year → Mar 31), weekly, or every N days; pot and rotation.
- **Audit chain:** append-only SHA-256 hash chain over canonical JSON;
  `verify` detects tampering and reordering.
- **HTML report** with escaped names (no script injection via a name).

## Edge cases covered by tests

Negative / signed / empty / non-numeric / scientific-notation amounts,
bad digit grouping (`1.00.000`), more than 2 decimal places, absurd
magnitudes, duplicate or empty names, unknown people in `shared_by` /
`weights` / `paid_by`, discounts larger than the bill, zero bills,
zero weights, leap-year month-end dates, impossible dates (`2026-02-30`),
tampered and reordered audit chains, malformed JSON on the CLI
(clean `error:` + exit 2, never a traceback).

**Not handled, honestly:** multi-currency conversion (one currency per
bill), amounts with more than 2 decimal places (rejected, not rounded),
and names that differ only by surrounding whitespace (trimmed, then
duplicates are rejected).

## Design decisions

- Integer minor units + `Fraction` everywhere: no float ever touches money.
- Largest-remainder allocation, ties by input order: deterministic output
  for identical input, which is what makes disputes resolvable.
- Hostile input raises one exception type (`InputError`); the CLI maps it
  to a clean message. Judges feeding garbage get errors, not crashes.

## AI use

Built during the competition window (18–21 Dec 2026 UTC) with an AI
coding assistant (Muse) directed by the entrant: architecture, edge-case
selection and review by the entrant; code and tests written with the
assistant and verified by running the suite. The entrant can explain
every part of the code.
