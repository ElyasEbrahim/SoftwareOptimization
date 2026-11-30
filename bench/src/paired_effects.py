#!/usr/bin/env python3
"""Reports each optimization's effect as a within-cycle ratio, so machine drift cancels out.

For each comparison it reports the median of the per-cycle throughput ratios, a 95% bootstrap
confidence interval for that median, and an exact sign-flip permutation test on the mean log
ratio. p-values are adjusted across comparisons with Benjamini-Hochberg. An effect counts as
significant when its adjusted p-value is below 0.05 and its interval excludes 1. The A/A
control, which compares two builds that should be identical, is tested the same way but left
out of the adjustment; it should come out not significant.

With five cycles the smallest possible p-value is 0.0625, so no effect can be significant; use
ten or more cycles.

Usage: python3 -I paired_effects.py <matrix_raw.jsonl> <output.csv>
"""
import csv
import itertools
import json
import math
import random
import statistics
import sys

ALPHA = 0.05
RESAMPLES = 10000
CONTROL = ("A/A control (noise floor)", "base", "control")
COMPARISONS = [
    ("Compiler: -ffast-math vs Python flags", "pip", "base"),
    ("ISA: hand-written NEON", "base", "neon"),
    ("Prefetch: x86 logic ported to ARM", "base", "pf_stock"),
    ("Prefetch: whole-vector window", "base", "pf_full"),
    ("Layout: aligned records", "base", "aligned"),
    ("Layout: vectors split from links", "base", "split"),
    ("Order: BFS", "base", "bfs"),
    ("Order: RCM", "base", "rcm"),
    ("Compiler: PGO", "base", "base_pgo"),
    ("Branches: branchless visited filter", "pf_full", "pf_branchless"),
    ("Loop: batched distances", "pf_full", "pf_batch"),
    ("Loop: early abandon", "pf_batch", "pf_batch_ea"),
    ("Stack: add split layout to prefetch", "pf_full", "split_pf"),
    ("Stack: add RCM", "split_pf", "split_pf_rcm"),
    ("Stack: add PGO", "split_pf_rcm", "full_pgo"),
    ("Stack: add branchless filter", "full_pgo", "full_v2_pgo"),
    ("Representation: lossless uint8 vectors", "full_v2_pgo", "full_v2_u8"),
    ("Full stack vs baseline", "base", "full_pgo"),
    ("Full stack v2 vs baseline", "base", "full_v2_pgo"),
    ("Full stack v2 with uint8 vs baseline", "base", "full_v2_u8"),
]


def bootstrap_interval(values, rng):
    medians = sorted(
        statistics.median(rng.choices(values, k=len(values))) for _ in range(RESAMPLES))
    return medians[int(0.025 * RESAMPLES)], medians[int(0.975 * RESAMPLES) - 1]


def sign_flip_p(values):
    logs = [math.log(value) for value in values]
    observed = abs(sum(logs))
    extreme = sum(
        abs(sum(sign * x for sign, x in zip(signs, logs))) >= observed - 1e-12
        for signs in itertools.product((1, -1), repeat=len(logs)))
    return extreme / 2 ** len(logs)


def benjamini_hochberg(pvalues):
    order = sorted(range(len(pvalues)), key=lambda i: pvalues[i])
    adjusted = [1.0] * len(pvalues)
    running = 1.0
    for rank in range(len(order), 0, -1):
        index = order[rank - 1]
        running = min(running, pvalues[index] * len(pvalues) / rank)
        adjusted[index] = running
    return adjusted


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    per_cycle = {}
    for line in open(sys.argv[1]):
        record = json.loads(line)
        per_cycle[(record["variant"], record["cycle"])] = statistics.median(record["qps"])
    variants = {variant for variant, _cycle in per_cycle}
    cycles = sorted({cycle for _variant, cycle in per_cycle})
    rng = random.Random(20261125)

    rows = []
    for name, before, after in [CONTROL] + COMPARISONS:
        if before not in variants or after not in variants:
            continue
        values = [per_cycle[(after, c)] / per_cycle[(before, c)] for c in cycles]
        low, high = bootstrap_interval(values, rng)
        rows.append({
            "effect": name, "cycles": len(values),
            "median_ratio": round(statistics.median(values), 4),
            "ci_low": round(low, 4), "ci_high": round(high, 4),
            "min_ratio": round(min(values), 4), "max_ratio": round(max(values), 4),
            "p_value": round(sign_flip_p(values), 5),
        })

    tested = [row for row in rows if row["effect"] != CONTROL[0]]
    for row, q in zip(tested, benjamini_hochberg([row["p_value"] for row in tested])):
        row["q_value"] = round(q, 5)
    for row in rows:
        row.setdefault("q_value", row["p_value"])
        excludes_one = row["ci_low"] > 1 or row["ci_high"] < 1
        row["significant"] = "yes" if row["q_value"] < ALPHA and excludes_one else "no"

    with open(sys.argv[2], "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(f"{row['effect']:<40} {row['median_ratio']:>7.3f}x  "
              f"95% CI [{row['ci_low']:.3f}, {row['ci_high']:.3f}]  "
              f"q={row['q_value']:<8} significant={row['significant']}")


if __name__ == "__main__":
    main()
