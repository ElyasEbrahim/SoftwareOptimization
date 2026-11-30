#!/usr/bin/env python3
"""Runs every variant in shuffled cycles and summarizes throughput against the baseline.

Each cycle runs all variants once in a new random order, so slow drift on the machine affects
every variant alike. The script also compares each variant's top-10 results byte for byte with
the baseline.

Usage: python3 -I run_matrix.py <project_root> <results_dir> <ef> [cycles] [window] [window_u8]

Set MATRIX_VARIANTS to a comma-separated list to run only those variants plus the baseline.
"""
import csv
import hashlib
import json
import os
import random
import statistics
import subprocess
import sys

BASELINE = "base"

# name, binary, layout, order, what changed relative to the baseline
VARIANTS = [
    ("pip", "pip", "packed", "none", "Python package flags (no -ffast-math)"),
    ("base", "base", "packed", "none", "Baseline: hnswlib C++ build flags"),
    ("control", "control", "packed", "none", "A/A control: patched header, features off"),
    ("neon", "neon", "packed", "none", "Hand-written NEON kernel"),
    ("pf_stock", "pf_stock", "packed", "none", "x86 prefetch logic ported to ARM"),
    ("pf_full", "pf_full", "packed", "none", "Whole-vector windowed prefetch"),
    ("aligned", "base", "aligned", "none", "Cache-line-aligned records"),
    ("split", "split", "split", "none", "Vectors split from links"),
    ("bfs", "base", "packed", "bfs", "BFS graph reordering"),
    ("rcm", "base", "packed", "rcm", "RCM graph reordering"),
    ("base_pgo", "base_pgo", "packed", "none", "PGO only"),
    ("split_pf", "split_pf", "split", "none", "Split layout + prefetch"),
    ("split_pf_rcm", "split_pf", "split", "rcm", "Split layout + prefetch + RCM"),
    ("full_pgo", "full_pgo", "split", "rcm", "Split layout + prefetch + RCM + PGO"),
    ("pf_branchless", "pf_branchless", "packed", "none", "Prefetch + branchless visited filter"),
    ("pf_batch", "pf_batch", "packed", "none", "Prefetch + batched distances"),
    ("pf_batch_ea", "pf_batch_ea", "packed", "none", "Prefetch + batched distances + early abandon"),
    ("full_v2_pgo", "full_v2_pgo", "split", "rcm", "Full stack + branchless filter + PGO"),
    ("full_v2_u8", "full_v2_pgo", "split", "rcm", "Stack v2 with lossless uint8 vectors",
     ["vectors=u8"]),
]


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_variant(paths, variant, ef, window, window_u8):
    name, binary, layout, order = variant[:4]
    extra = list(variant[5]) if len(variant) > 5 else []
    if "vectors=u8" in extra:
        window = window_u8
    result_path = os.path.join(paths["hits"], f"{name}.bin")
    command = [
        os.path.join(paths["build"], binary),
        f"index={paths['index']}",
        f"data={paths['data']}",
        f"ef={ef}",
        f"rounds={os.environ.get('MATRIX_ROUNDS', '5')}",
        f"warmup={os.environ.get('MATRIX_WARMUP', '2')}",
        f"layout={layout}",
        f"order={order}",
        f"window={window}",
        *extra,
        f"result={result_path}",
        f"variant={name}",
    ]
    output = subprocess.run(command, check=True, capture_output=True, text=True).stdout
    record = json.loads(output.strip().splitlines()[-1])
    record["hits_sha256"] = sha256(result_path)
    return record


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    root, results, ef = sys.argv[1], sys.argv[2], int(sys.argv[3])
    cycles = int(sys.argv[4]) if len(sys.argv) > 4 else 5
    window = int(sys.argv[5]) if len(sys.argv) > 5 else 8
    window_u8 = int(sys.argv[6]) if len(sys.argv) > 6 else window
    only = [name for name in os.environ.get("MATRIX_VARIANTS", "").split(",") if name]
    selected = [v for v in VARIANTS if not only or v[0] in only or v[0] == BASELINE]
    paths = {
        "build": os.path.join(root, "bench", "build"),
        "data": os.environ.get("BENCH_DATA", os.path.join(root, "data", "sift1m")),
        "index": os.environ.get("BENCH_INDEX",
                                os.path.join(root, "data", "sift1m", "hnsw_M16_efC200_seed100.idx")),
        "hits": os.path.join(results, "hits"),
    }
    os.makedirs(paths["hits"], exist_ok=True)

    shuffler = random.Random(20261123)
    records = []
    raw_path = os.path.join(results, "matrix_raw.jsonl")
    with open(raw_path, "w") as raw:
        for cycle in range(cycles):
            order = list(selected)
            shuffler.shuffle(order)
            for variant in order:
                record = run_variant(paths, variant, ef, window, window_u8)
                record["cycle"] = cycle
                records.append(record)
                raw.write(json.dumps(record) + "\n")
                raw.flush()
            print(f"finished cycle {cycle + 1} of {cycles}", flush=True)

    by_name = {variant[0]: [r for r in records if r["variant"] == variant[0]] for variant in selected}
    medians = {name: statistics.median(q for r in rows for q in r["qps"]) for name, rows in by_name.items()}
    baseline_hash = by_name[BASELINE][0]["hits_sha256"]
    base_qps = medians[BASELINE]

    summary_path = os.path.join(results, "matrix_summary.csv")
    fields = ["variant", "change", "qps_median", "qps_min", "qps_max", "speedup_vs_base",
              "p50_us", "p99_us", "recall", "bytes_per_element", "identical_to_base", "deterministic"]
    with open(summary_path, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for variant in selected:
            name, change = variant[0], variant[4]
            rows = by_name[name]
            values = [q for r in rows for q in r["qps"]]
            row = {
                "variant": name,
                "change": change,
                "qps_median": round(medians[name], 1),
                "qps_min": round(min(values), 1),
                "qps_max": round(max(values), 1),
                "speedup_vs_base": round(medians[name] / base_qps, 3),
                "p50_us": round(statistics.median(v for r in rows for v in r["p50_us"]), 2),
                "p99_us": round(statistics.median(v for r in rows for v in r["p99_us"]), 2),
                "recall": rows[0]["recall"],
                "bytes_per_element": rows[0]["bytes_per_element"],
                "identical_to_base": all(r["hits_sha256"] == baseline_hash for r in rows),
                "deterministic": all(r["deterministic"] for r in rows),
            }
            writer.writerow(row)
            print(f"{name:<14}{row['qps_median']:>10.1f} qps  {row['speedup_vs_base']:>6.3f}x  "
                  f"p99 {row['p99_us']:>7.1f} us  identical={row['identical_to_base']}", flush=True)


if __name__ == "__main__":
    main()
