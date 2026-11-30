#!/usr/bin/env python3
"""Measures throughput as search threads are added, for the baseline and the final stack with
float vectors and with lossless uint8 vectors, which read a quarter of the bytes per distance.

Threads run at the user-interactive QoS class, which macOS schedules on performance cores
first. One extra configuration runs four threads at background QoS, which macOS confines to the
efficiency cores. Each cycle runs every configuration once in a new random order, and every
run's top-10 results must match the single-threaded baseline byte for byte.

Usage: python3 -I run_scaling.py <project_root> <results_dir> <ef> <window> [cycles]
"""
import csv
import hashlib
import json
import os
import random
import statistics
import subprocess
import sys

VARIANTS = [
    ("base", "base", "packed", "none", []),
    ("full_v2_pgo", "full_v2_pgo", "split", "rcm", []),
    ("full_v2_u8", "full_v2_pgo", "split", "rcm", ["vectors=u8"]),
]
CONFIGS = [(t, "interactive") for t in (1, 2, 4, 6, 8, 10, 12, 14, 16)] + [(4, "background")]


def sha256(path):
    with open(path, "rb") as file:
        return hashlib.sha256(file.read()).hexdigest()


def main():
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    root, results, ef, window = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    cycles = int(sys.argv[5]) if len(sys.argv) > 5 else 3
    build = os.path.join(root, "bench", "build")
    data = os.environ.get("BENCH_DATA", os.path.join(root, "data", "sift1m"))
    index = os.environ.get("BENCH_INDEX", os.path.join(data, "hnsw_M16_efC200_seed100.idx"))
    only = [name for name in os.environ.get("SCALING_VARIANTS", "").split(",") if name]
    variants = [v for v in VARIANTS if not only or v[0] in only or v[0] == "base"]
    hits = os.path.join(results, "hits")
    os.makedirs(hits, exist_ok=True)
    window_u8 = window
    u8_file = os.path.join(results, "best_window_u8.txt")
    if os.path.exists(u8_file):
        with open(u8_file) as file:
            window_u8 = int(file.read())

    shuffler = random.Random(20261125)
    records = []
    with open(os.path.join(results, "scaling_raw.jsonl"), "w") as raw:
        for cycle in range(cycles):
            runs = [(v, c) for v in variants for c in CONFIGS]
            shuffler.shuffle(runs)
            for (name, binary, layout, order, extra), (threads, qos) in runs:
                result = os.path.join(hits, f"scaling_{name}_{threads}_{qos}.bin")
                run_window = window_u8 if "vectors=u8" in extra else window
                command = [
                    os.path.join(build, binary), f"index={index}", f"data={data}", f"ef={ef}",
                    "rounds=3", "warmup=1", f"layout={layout}", f"order={order}",
                    f"window={run_window}", f"threads={threads}", f"qos={qos}", *extra,
                    f"result={result}", f"variant={name}",
                ]
                output = subprocess.run(command, check=True, capture_output=True, text=True).stdout
                record = json.loads(output.strip().splitlines()[-1])
                record["cycle"] = cycle
                record["hits_sha256"] = sha256(result)
                records.append(record)
                raw.write(json.dumps(record) + "\n")
                raw.flush()
            print(f"finished scaling cycle {cycle + 1} of {cycles}", flush=True)

    def runs_for(name, threads, qos):
        return [r for r in records
                if r["variant"] == name and r["threads"] == threads and r["qos"] == qos]

    reference = runs_for("base", 1, "interactive")[0]["hits_sha256"]
    medians = {}
    for name, *_ in variants:
        for threads, qos in CONFIGS:
            medians[(name, threads, qos)] = statistics.median(
                q for r in runs_for(name, threads, qos) for q in r["qps"])

    rows = []
    for name, *_ in variants:
        single = medians[(name, 1, "interactive")]
        for threads, qos in CONFIGS:
            qps = medians[(name, threads, qos)]
            rows.append({
                "variant": name, "threads": threads, "qos": qos, "qps_median": round(qps, 1),
                "speedup_vs_1_thread": round(qps / single, 3),
                "efficiency": round(qps / single / threads, 3),
                "vs_base_same_threads": round(qps / medians[("base", threads, qos)], 3),
                "identical_to_base": all(r["hits_sha256"] == reference
                                         for r in runs_for(name, threads, qos)),
            })
    with open(os.path.join(results, "scaling_summary.csv"), "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(f"{row['variant']:<12} {row['threads']:>2} threads {row['qos']:<11} "
              f"{row['qps_median']:>10.0f} qps  {row['speedup_vs_1_thread']:>6.2f}x vs 1 thread  "
              f"{row['vs_base_same_threads']:>5.2f}x vs base  identical={row['identical_to_base']}")


if __name__ == "__main__":
    main()
