#!/usr/bin/env python3
"""Picks the search setting and the prefetch window from tuning runs.

  python3 -I tune.py ef <sweep.jsonl> <target_recall> <output>
      Writes the smallest ef whose recall@10 reaches the target.
  python3 -I tune.py window <tuning.jsonl> <output>
      Writes the window with the highest median throughput on held-out queries.
"""
import json
import statistics
import sys


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "ef" and len(sys.argv) == 5:
        rows = [json.loads(line) for line in open(sys.argv[2])]
        target = float(sys.argv[3])
        reaching = [row for row in rows if row["recall"] >= target]
        if not reaching:
            sys.exit(f"no ef in the sweep reaches recall {target}")
        best = min(reaching, key=lambda row: row["ef"])
        value = best["ef"]
        print(f"smallest ef reaching recall {target}: {value} (recall {best['recall']:.4f})")
    elif mode == "window" and len(sys.argv) == 4:
        rows = [json.loads(line) for line in open(sys.argv[2])]
        for row in rows:
            print(f"window={row['window']:>3}  {statistics.median(row['qps']):>8.0f} qps")
        value = max(rows, key=lambda row: statistics.median(row["qps"]))["window"]
        print(f"best window: {value}")
    else:
        sys.exit(__doc__)
    with open(sys.argv[-1], "w") as output:
        output.write(f"{value}\n")


if __name__ == "__main__":
    main()
