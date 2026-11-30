#!/usr/bin/env python3
"""Compares each configuration's memory demand with the machine's measured read bandwidth.

Demand is an upper bound: it assumes every vector and neighbor list a query touches comes from
memory, with no help from caches. Bytes per query use the measured distance calls and level-0
expansions, which are the same for every variant because the search path is identical:
  - a vector in the split layout starts on a 128-byte line, so it spans size / 128 lines
  - a vector in hnswlib's packed records starts 132 bytes into each record and straddles lines,
    so the average number of lines it spans is computed from the record size
  - each expansion reads one neighbor list of at most two 128-byte lines

Capacity comes from membw's random-block pattern closest to each variant's vector size.

Usage: python3 -I analyze_scaling.py <run_dir>
"""
import csv
import json
import os
import statistics
import sys

LINE = 128
LIST_BYTES = 2 * LINE
LIST_AND_LABEL = 140  # neighbor list (132 bytes for M=16) plus the 8-byte label
VECTOR_OFFSET = 132   # where a vector starts inside a packed record


def lines_per_vector(layout, record_bytes, vector_bytes):
    if layout == "split":
        return -(-vector_bytes // LINE)
    total = 0
    for i in range(LINE):  # record start offsets repeat modulo 128 within this many records
        start = VECTOR_OFFSET + i * record_bytes
        total += (start + vector_bytes - 1) // LINE - start // LINE + 1
    return total / LINE


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    run = sys.argv[1]
    capacity = {}
    blocks = {}
    with open(os.path.join(run, "membw.jsonl")) as file:
        for line in file:
            record = json.loads(line)
            capacity[(record["pattern"], record["threads"])] = record["gbps"]
            if record["pattern"].startswith("random"):
                blocks[record["pattern"]] = int(record["pattern"][len("random"):])
    with open(os.path.join(run, "traffic_counts.jsonl")) as file:
        counts = json.loads(file.readline())
    calls, hops = counts["distance_calls_per_query"], counts["hops_per_query"]

    latency, shape = {}, {}
    with open(os.path.join(run, "scaling_raw.jsonl")) as file:
        for line in file:
            record = json.loads(line)
            key = (record["variant"], record["threads"], record["qos"])
            latency.setdefault(key, []).extend(record["p50_us"])
            shape[record["variant"]] = (record["layout"], record["bytes_per_element"])

    rows = []
    with open(os.path.join(run, "scaling_summary.csv"), newline="") as file:
        for row in csv.DictReader(file):
            variant, threads, qos = row["variant"], int(row["threads"]), row["qos"]
            if qos != "interactive" or variant not in shape:
                continue
            layout, bytes_per_element = shape[variant]
            vector_bytes = bytes_per_element - LIST_AND_LABEL
            record_bytes = bytes_per_element if layout != "split" else LIST_AND_LABEL
            per_query = (calls * lines_per_vector(layout, record_bytes, vector_bytes) * LINE
                         + hops * LIST_BYTES)
            pattern = min(blocks, key=lambda name: abs(blocks[name] - vector_bytes))
            qps = float(row["qps_median"])
            demand = qps * per_query / 1e9
            available = capacity.get((pattern, threads))
            rows.append({
                "variant": variant,
                "threads": threads,
                "qps": round(qps),
                "kb_per_query": round(per_query / 1024, 1),
                "demand_gbps": round(demand, 1),
                "capacity_pattern": pattern,
                "capacity_gbps": available if available is not None else "",
                "utilization": round(demand / available, 3) if available else "",
                "p50_us": round(statistics.median(latency.get((variant, threads, qos), [0.0])), 1),
            })

    with open(os.path.join(run, "scaling_analysis.csv"), "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    print(f"per query: {calls:.1f} distance calls, {hops:.1f} level-0 expansions")
    print(f"{'variant':<12}{'threads':>8}{'qps':>9}{'KB/q':>8}{'demand':>9}{'capacity':>10}"
          f"{'util':>7}{'p50 us':>9}")
    for row in rows:
        print(f"{row['variant']:<12}{row['threads']:>8}{row['qps']:>9}{row['kb_per_query']:>8}"
              f"{row['demand_gbps']:>9}{row['capacity_gbps']:>10}{row['utilization']:>7}"
              f"{row['p50_us']:>9}")


if __name__ == "__main__":
    main()
