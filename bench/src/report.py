#!/usr/bin/env python3
"""Writes summary.md for one run directory and prints it.

Usage: python3 -I report.py <run_dir> [pinned_index_sha256]
"""
import csv
import json
import os
import re
import sys


def read_text(run, name):
    path = os.path.join(run, name)
    if not os.path.exists(path):
        return ""
    with open(path) as file:
        return file.read().strip()


def read_csv(run, name):
    path = os.path.join(run, name)
    if not os.path.exists(path):
        return []
    with open(path, newline="") as file:
        return list(csv.DictReader(file))


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    run = sys.argv[1]
    pinned = sys.argv[2] if len(sys.argv) == 3 else None
    env = dict(
        line.split(": ", 1) for line in read_text(run, "environment.txt").splitlines() if ": " in line
    )
    index_text = read_text(run, "index_build.txt")
    lines = [f"# Run {os.path.basename(os.path.normpath(run))}", ""]
    lines.append(f"- Machine: {env.get('machdep.cpu.brand_string', 'unknown')}, "
                 f"macOS {env.get('macOS', 'unknown')}, power: {env.get('power', 'unknown')}")
    lines.append("- Data validation: "
                 + ("PASS" if "result: PASS" in read_text(run, "data_validation.txt") else "not passed"))
    hashes = re.findall(r"\b[0-9a-f]{64}\b", index_text)
    if hashes and pinned:
        state = "matches" if hashes[-1] == pinned else "differs from"
        lines.append(f"- Index: sha256 {hashes[-1][:12]}… {state} the pinned graph")
    elif hashes:
        lines.append(f"- Index: sha256 {hashes[-1][:12]}…")

    summary = read_csv(run, "matrix_summary.csv")
    if summary:
        identical = all(row["identical_to_base"] == "True" for row in summary)
        lines.append(f"- Search setting: ef={read_text(run, 'target_ef.txt')}, "
                     f"recall@10 = {float(summary[0]['recall']):.4f}")
        lines.append(f"- Prefetch window: {read_text(run, 'best_window.txt')} vectors, "
                     "tuned on held-out queries")
        lines.append(f"- Byte-identical top-10 results across all variants: {'yes' if identical else 'NO'}")
        lines += ["", "## Throughput, one thread, 10,000 queries", "",
                  "| Variant | Change | QPS | vs baseline | p99 (µs) | Bytes per vector |",
                  "|---|---|---:|---:|---:|---:|"]
        for row in summary:
            lines.append(
                f"| {row['variant']} | {row['change']} | {float(row['qps_median']):,.0f} | "
                f"{float(row['speedup_vs_base']):.2f}× | {float(row['p99_us']):.1f} | "
                f"{row['bytes_per_element']} |")

    effects = read_csv(run, "paired_effects.csv")
    if effects and "ci_low" in effects[0]:
        lines += ["", "## Effects measured within each cycle", "",
                  "Median of the per-cycle throughput ratios, with a 95% bootstrap interval. "
                  "p-values come from an exact sign-flip test, adjusted with Benjamini-Hochberg.",
                  "", "| Effect | Median | 95% CI | Adjusted p | Significant |",
                  "|---|---:|---|---:|---|"]
        for row in effects:
            lines.append(f"| {row['effect']} | {float(row['median_ratio']):.3f}× | "
                         f"{float(row['ci_low']):.3f} to {float(row['ci_high']):.3f} | "
                         f"{float(row['q_value']):.4f} | {row['significant']} |")
    elif effects:
        lines += ["", "## Effects measured within each cycle", "",
                  "An effect is clear when its ratio in every cycle falls outside the A/A "
                  "control's range.", "",
                  "| Effect | Median | Range | Clear |", "|---|---:|---|---|"]
        for row in effects:
            lines.append(f"| {row['effect']} | {float(row['median_ratio']):.3f}× | "
                         f"{float(row['min_ratio']):.3f} to {float(row['max_ratio']):.3f} | "
                         f"{row['clear']} |")

    scaling = read_csv(run, "scaling_summary.csv")
    if scaling:
        lines += ["", "## Multi-thread scaling", "",
                  "| Variant | Threads | QoS | QPS | vs 1 thread | Efficiency | vs baseline | "
                  "Identical |", "|---|---:|---|---:|---:|---:|---:|---|"]
        for row in scaling:
            lines.append(f"| {row['variant']} | {row['threads']} | {row['qos']} | "
                         f"{float(row['qps_median']):,.0f} | "
                         f"{float(row['speedup_vs_1_thread']):.2f}× | {row['efficiency']} | "
                         f"{float(row['vs_base_same_threads']):.2f}× | {row['identical_to_base']} |")

    capacity = []
    membw_path = os.path.join(run, "membw.jsonl")
    if os.path.exists(membw_path):
        with open(membw_path) as file:
            capacity = [json.loads(line) for line in file if line.strip()]
    if capacity:
        patterns = list(dict.fromkeys(row["pattern"] for row in capacity))
        threads = sorted({row["threads"] for row in capacity})
        value = {(row["pattern"], row["threads"]): row["gbps"] for row in capacity}
        lines += ["", "## Measured memory read bandwidth (GB/s)", "",
                  "| Threads | " + " | ".join(patterns) + " |",
                  "|---:|" + "---:|" * len(patterns)]
        for count in threads:
            cells = " | ".join(f"{value.get((p, count), '')}" for p in patterns)
            lines.append(f"| {count} | {cells} |")

    analysis = read_csv(run, "scaling_analysis.csv")
    if analysis:
        lines += ["", "## Memory demand versus measured bandwidth", "",
                  "Demand assumes every vector and neighbor list a query touches comes from "
                  "memory, so it is an upper bound.", "",
                  "| Variant | Threads | QPS | KB per query | Demand (GB/s) | Capacity (GB/s) | "
                  "Utilization | p50 latency (µs) |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for row in analysis:
            lines.append(f"| {row['variant']} | {row['threads']} | {int(row['qps']):,} | "
                         f"{row['kb_per_query']} | {row['demand_gbps']} | {row['capacity_gbps']} | "
                         f"{row['utilization']} | {row['p50_us']} |")

    proof_lines = []
    for name in ("verify_kernels.txt", "verify_search.txt", "verify_fma_hardware.txt",
                 "verify_rewrite_control.txt"):
        text = read_text(run, name)
        if text:
            proof_lines += [line.rstrip() for line in text.splitlines()
                            if line.strip() and not line.startswith("error:")]
    rewrite_path = os.path.join(run, "verify_rewrite.jsonl")
    if os.path.exists(rewrite_path):
        with open(rewrite_path) as file:
            for line in file:
                if line.startswith("{"):
                    record = json.loads(line)
                    proof_lines.append(f"  Rewrite check {record['variant']}: "
                                       f"{record['validated_entries']:,} neighbor entries match")
    if proof_lines:
        lines += ["", "## Formal verification", "", "```"] + proof_lines + ["```"]

    counters = read_csv(run, "cpu_bottlenecks.csv")
    if counters:
        lines += ["", "## CPU bottlenecks during queries (Instruments CPU Counters)", "",
                  "| Variant | Useful | Delivery | Processing | Discarded |",
                  "|---|---:|---:|---:|---:|"]
        for row in counters:
            lines.append(f"| {row['variant']} | {row['useful_pct']}% | {row['delivery_pct']}% | "
                         f"{row['processing_pct']}% | {row['discarded_pct']}% |")

    timing = read_text(run, "timing.txt")
    if timing:
        lines += ["", "## Stage durations", "", "```", timing, "```"]

    text = "\n".join(lines) + "\n"
    with open(os.path.join(run, "summary.md"), "w") as file:
        file.write(text)
    print(text)


if __name__ == "__main__":
    main()
