#!/usr/bin/env python3
"""Summarizes Instruments CPU Counters bottleneck metrics over the query phase of a run.

Each input is label=process=path, where path is an exported MetricAggregationForProcess table,
optionally gzip-compressed.
Only the 1 ms samples from the last five seconds are used, which excludes index loading.

Usage: python3 -I parse_counters.py <output.csv> <label=process=xml> [...]
"""
import collections
import csv
import gzip
import sys
import xml.etree.ElementTree as ET

SAMPLE_NS = 1_000_000
QUERY_WINDOW_NS = 5_000_000_000
PARTS = ("useful", "delivery", "processing", "discarded")


def summarize(process, path):
    source = gzip.open(path) if path.endswith(".gz") else path
    root = ET.parse(source).getroot()
    ids = {element.attrib["id"]: element for element in root.iter() if "id" in element.attrib}

    def resolve(element):
        return ids[element.attrib["ref"]] if "ref" in element.attrib else element

    samples = collections.defaultdict(dict)
    for row in root.find(".//node").findall("row"):
        cells = [resolve(cell) for cell in row]
        if int(cells[1].text) != SAMPLE_NS:
            continue
        if not cells[2].attrib.get("fmt", "").startswith(process + " ("):
            continue
        name = cells[5].attrib.get("fmt") or cells[5].text
        samples[int(cells[0].text)][name] = (int(cells[3].text or 0), float(cells[4].text or 0))

    end = max(samples)
    window = [
        sample for time, sample in samples.items()
        if time > end - QUERY_WINDOW_NS and "cycle" in sample and all(p in sample for p in PARTS)
    ]
    cycles = sum(sample["cycle"][0] for sample in window)
    weighted = {p: sum(sample["cycle"][0] * sample[p][1] for sample in window) for p in PARTS}
    total = sum(weighted.values())
    summary = {
        "samples": len(window),
        "cycles_billion": round(cycles / 1e9, 3),
        "effective_ghz": round(cycles / (len(window) * SAMPLE_NS), 3),
    }
    summary.update({f"{p}_pct": round(100 * weighted[p] / total, 2) for p in PARTS})
    return summary


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    rows = []
    for item in sys.argv[2:]:
        label, process, path = item.split("=", 2)
        rows.append({"variant": label, **summarize(process, path)})
    with open(sys.argv[1], "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
