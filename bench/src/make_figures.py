#!/usr/bin/env python3
"""Draws the figures as SVG, in light and dark versions, from the raw results.

Every number comes from a results/runs/<run>/ file, so rerunning the pipeline and this script
regenerates the figures. Uses only the standard library.

Usage: python3 -I bench/src/make_figures.py [--translation LABELS.json [--translation-dir DIR]]
Writes results/figures/<name>-light.svg and <name>-dark.svg. A translation of the labels, a JSON
file with the same keys as LANGUAGES["en"], adds a set of figures named <name><suffix>-<theme>.svg
in the translation directory.
"""
import argparse
import csv
import json
import math
import os
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUNS = os.path.join(ROOT, "results", "runs")
OUT = os.path.join(ROOT, "results", "figures")
SECOND_LAYER = "20261125-second-layer"
BANDWIDTH = "20261125-bandwidth"
GIST = "20261125-gist1m"

THEMES = {
    "light": {"surface": "#fcfcfb", "ink": "#0b0b0b", "ink2": "#52514e", "muted": "#898781",
              "grid": "#e1e0d9", "axis": "#c3c2b7", "s1": "#2a78d6", "s2": "#eb6834",
              "s3": "#1baf7a", "s4": "#eda100", "on_fill": "#ffffff", "on_s4": "#0b0b0b"},
    "dark": {"surface": "#1a1a19", "ink": "#f0efec", "ink2": "#c3c2b7", "muted": "#898781",
             "grid": "#2c2c2a", "axis": "#383835", "s1": "#3987e5", "s2": "#d95926",
             "s3": "#199e70", "s4": "#c98500", "on_fill": "#ffffff", "on_s4": "#ffffff"},
}
# Color follows the entity, in fixed slot order, in every figure.
ENTITY = {"base": "s1", "full_v2_pgo": "s2", "full_v2_u8": "s3"}

# Every word drawn in a figure. Each language writes its own set of files; translations are
# loaded from the JSON files given with --translation.
LANGUAGES = {
    "en": {
        "suffix": "",
        "lang": None,
        "font": "system-ui, -apple-system, 'Segoe UI', sans-serif",
        "names": {"base": "Baseline", "full_v2_pgo": "Float stack", "full_v2_u8": "uint8 stack"},
        "uint8_sift_only": "uint8 stack (SIFT only)",
        "p_cores": "12 P-cores",
        "threads": "Search threads",
        "stack": {
            "title": "Each layer's contribution on SIFT1M, one thread",
            "subtitle": "Throughput relative to the baseline at 95.04% recall@10, identical "
                        "results in every row",
            "rows": ["Baseline: hnswlib's C++ build", "+ whole-vector prefetch",
                     "+ vectors split from links", "+ RCM graph order", "+ PGO",
                     "+ branch-free visited check", "+ lossless uint8 vectors †"],
            "axis": "Speedup over baseline (queries per second)",
            "note": "† From the 10-cycle bandwidth run on 25 Nov 2026; all other rows from the "
                    "10-cycle second-layer run the same day.",
            "label": "Cumulative speedup by layer on SIFT1M",
        },
        "effects": {
            "title": "Effect of each change, measured within cycles",
            "subtitle": "Median of 10 per-cycle throughput ratios with a 95% bootstrap interval, "
                        "log scale",
            "legend": ["SIFT1M: 128-d, integer", "GIST1M: 960-d, real-valued",
                       "Hollow: not significant"],
            "rows": ["-ffast-math, vs Python flags", "Whole-vector prefetch",
                     "Lossless uint8 vectors", "Split layout, on prefetch",
                     "Branch-free check, on stack", "RCM graph order, on stack", "PGO, on stack",
                     "Hand-written NEON kernel", "Batched distances", "Early abandon"],
            "not_applicable": "not applicable: GIST is real-valued",
            "axis": "Throughput ratio, change versus without it",
            "label": "Effect of each change on SIFT1M and GIST1M",
        },
        "scaling": {
            "title": "Throughput as search threads are added",
            "subtitle": "Queries per second; threads 13-16 land on the efficiency cores",
            "label": "Thread scaling on SIFT1M and GIST1M",
        },
        "utilization": {
            "title": "Memory demand as a share of measured bandwidth",
            "subtitle": "Upper bound: assumes every vector and neighbor list read misses the caches",
            "capacity": "measured capacity",
            "label": "Memory bandwidth utilization",
        },
        "bottlenecks": {
            "title": "Where the pipeline's capacity goes, SIFT1M",
            "subtitle": "Instruments CPU Counters, cycle-weighted over the query phase, one thread",
            "parts": ["Useful work", "Front-end delivery", "Back-end processing",
                      "Discarded speculation"],
            "bars": ["Baseline", "Float stack", "+ branch-free check"],
            "label": "CPU bottleneck breakdown",
        },
    },
}
# Where each language's figures go.
OUTPUT = {"en": OUT}
# Rows of the effects figure, in order, as named in each run's paired_effects.csv.
EFFECT_KEYS = ["Compiler: -ffast-math vs Python flags", "Prefetch: whole-vector window",
               "Representation: lossless uint8 vectors", "Stack: add split layout to prefetch",
               "Stack: add branchless filter", "Stack: add RCM", "Stack: add PGO",
               "ISA: hand-written NEON", "Loop: batched distances", "Loop: early abandon"]


def read_csv(run, name):
    with open(os.path.join(RUNS, run, name), newline="") as file:
        return list(csv.DictReader(file))


def escape(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text_width(text, size):
    """Rough rendered width: about 0.58 em per character, and a full em for CJK characters."""
    text = str(text)
    wide = sum(unicodedata.east_asian_width(ch) in ("W", "F") for ch in text)
    return len(text) * size * 0.58 + wide * size * 0.42


def figure_path(name, theme, lang):
    return os.path.join(OUTPUT[lang], f"{name}{LANGUAGES[lang]['suffix']}-{theme}.svg")


class Svg:
    def __init__(self, width, height, theme, lang):
        self.width, self.height, self.t = width, height, THEMES[theme]
        self.language = LANGUAGES[lang]
        self.parts = []

    def text(self, x, y, value, size=12, color="ink", anchor="start", weight=400):
        self.parts.append(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{self.t[color]}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{escape(value)}</text>')

    def line(self, x1, y1, x2, y2, color="grid", width=1):
        self.parts.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{self.t[color]}" stroke-width="{width}" stroke-linecap="round"/>')

    def polyline(self, points, color, width=2):
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        self.parts.append(
            f'<polyline points="{path}" fill="none" stroke="{self.t[color]}" '
            f'stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round"/>')

    def dot(self, x, y, color, radius=4.5, hollow=False):
        self.parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius + 2}" '
                          f'fill="{self.t["surface"]}"/>')
        if hollow:
            self.parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius - 1}" '
                              f'fill="{self.t["surface"]}" stroke="{self.t[color]}" '
                              f'stroke-width="2"/>')
        else:
            self.parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}" '
                              f'fill="{self.t[color]}"/>')

    def bar(self, x0, y, x1, height, color, radius=4):
        """Horizontal bar from a baseline at x0, square there, rounded at the data end."""
        r = min(radius, max(x1 - x0, 0), height / 2)
        self.parts.append(
            f'<path d="M{x0:.1f},{y:.1f} H{x1 - r:.1f} A{r},{r} 0 0 1 {x1:.1f},{y + r:.1f} '
            f'V{y + height - r:.1f} A{r},{r} 0 0 1 {x1 - r:.1f},{y + height:.1f} '
            f'H{x0:.1f} Z" fill="{self.t[color]}"/>')

    def block(self, x, y, width, height, color, radius=4):
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" '
                          f'height="{height}" rx="{radius}" fill="{self.t[color]}"/>')

    def save(self, path, label):
        body = "\n".join(self.parts)
        lang = self.language["lang"]
        lang_attribute = f' xml:lang="{lang}"' if lang else ""
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" '
               f'height="{self.height}" viewBox="0 0 {self.width} {self.height}" '
               f'font-family="{self.language["font"]}"{lang_attribute} role="img" '
               f'aria-label="{escape(label)}">\n'
               f'<rect width="100%" height="100%" fill="{self.t["surface"]}"/>\n{body}\n</svg>\n')
        with open(path, "w", encoding="utf-8") as file:
            file.write(svg)


def header(svg, title, subtitle):
    svg.text(24, 28, title, size=15, weight=600)
    svg.text(24, 47, subtitle, size=12, color="ink2")


def legend(svg, x, y, items):
    """items: (color, label, hollow) tuples laid out in one row."""
    for color, label, hollow in items:
        svg.dot(x + 5, y - 4, color, radius=4.5, hollow=hollow)
        svg.text(x + 15, y, label, size=12, color="ink2")
        x += 15 + text_width(label, 12) + 22


def stack_figure(theme, lang):
    words = LANGUAGES[lang]["stack"]
    second = {r["variant"]: float(r["speedup_vs_base"]) for r in read_csv(SECOND_LAYER, "matrix_summary.csv")}
    bandwidth = {r["variant"]: float(r["speedup_vs_base"]) for r in read_csv(BANDWIDTH, "matrix_summary.csv")}
    values = [second["base"], second["pf_full"], second["split_pf"], second["split_pf_rcm"],
              second["full_pgo"], second["full_v2_pgo"], bandwidth["full_v2_u8"]]
    svg = Svg(720, 386, theme, lang)
    header(svg, words["title"], words["subtitle"])
    x0, x1, top, row = 262, 680, 72, 34
    scale = lambda v: x0 + v / 4.5 * (x1 - x0)
    bottom = top + row * len(values)
    for tick in range(0, 5):
        svg.line(scale(tick), top - 6, scale(tick), bottom, "grid" if tick else "axis")
        svg.text(scale(tick), bottom + 18, f"{tick}×", size=11, color="muted", anchor="middle")
    for i, (label, value) in enumerate(zip(words["rows"], values)):
        y = top + i * row + 8
        svg.text(x0 - 12, y + 13, label, size=12.5, anchor="end")
        svg.bar(x0, y, scale(value), 18, "s1")
        svg.text(scale(value) + 8, y + 13, f"{value:.2f}×", size=12, color="ink2")
    svg.text(x0, bottom + 38, words["axis"], size=11, color="muted")
    svg.text(24, bottom + 62, words["note"], size=11, color="muted")
    svg.save(figure_path("stack", theme, lang), words["label"])


def effects_figure(theme, lang):
    words = LANGUAGES[lang]["effects"]

    def effects(run):
        return {r["effect"]: r for r in read_csv(run, "paired_effects.csv")}
    sift, gist, uint8 = effects(SECOND_LAYER), effects(GIST), effects(BANDWIDTH)
    svg = Svg(720, 430, theme, lang)
    header(svg, words["title"], words["subtitle"])
    legend(svg, 24, 76, [("s1", words["legend"][0], False), ("s2", words["legend"][1], False),
                         ("muted", words["legend"][2], True)])
    lo, hi = 0.85, 2.6
    x0, x1, top, row = 262, 680, 102, 30
    scale = lambda v: x0 + (math.log(v) - math.log(lo)) / (math.log(hi) - math.log(lo)) * (x1 - x0)
    bottom = top + row * len(EFFECT_KEYS)
    for tick in (0.9, 1.0, 1.25, 1.5, 2.0, 2.5):
        svg.line(scale(tick), top - 4, scale(tick), bottom, "axis" if tick == 1.0 else "grid")
        label = f"{tick:g}×"
        svg.text(scale(tick), bottom + 18, label, size=11, color="muted", anchor="middle")
    for i, (label, key) in enumerate(zip(words["rows"], EFFECT_KEYS)):
        center = top + i * row + row / 2
        svg.text(x0 - 12, center + 4, label, size=12.5, anchor="end")
        for offset, source, color in ((-5, uint8 if key.startswith("Representation") else sift, "s1"),
                                      (5, gist, "s2")):
            record = source.get(key)
            if record is None:
                svg.text(scale(1.62), center + offset + 4, words["not_applicable"],
                         size=10.5, color="muted")
                continue
            y = center + offset
            svg.line(scale(float(record["ci_low"])), y, scale(float(record["ci_high"])), y, color, 2)
            svg.dot(scale(float(record["median_ratio"])), y, color,
                    hollow=record["significant"] != "yes")
    svg.text(x0, bottom + 38, words["axis"], size=11, color="muted")
    svg.save(figure_path("effects", theme, lang), words["label"])


def panels(svg, lang, top, height, specs, y_ticks_for, y_value, y_format, reference=None):
    """Two side-by-side line panels sharing the entity colors."""
    language = LANGUAGES[lang]
    for p, (title, run, variants, y_max) in enumerate(specs):
        left = 72 + p * 350
        right = left + 222
        bottom = top + height
        x_scale = lambda t: left + (t - 1) / 15 * (right - left)
        y_scale = lambda v: bottom - v / y_max * height
        svg.text(left, top - 14, title, size=13, weight=600)
        for tick in y_ticks_for(y_max):
            svg.line(left, y_scale(tick), right, y_scale(tick), "axis" if tick == 0 else "grid")
            svg.text(left - 8, y_scale(tick) + 4, y_format(tick), size=11, color="muted",
                     anchor="end")
        for tick in (1, 4, 8, 12, 16):
            svg.text(x_scale(tick), bottom + 17, str(tick), size=11, color="muted", anchor="middle")
        svg.line(x_scale(12), top, x_scale(12), bottom, "axis")
        svg.text(x_scale(12) - 4, top + 11, language["p_cores"], size=10.5, color="muted",
                 anchor="end")
        if reference is not None:
            svg.line(left, y_scale(reference[0]), right, y_scale(reference[0]), "ink2", 1)
            svg.text(right, y_scale(reference[0]) - 6, reference[1], size=10.5, color="ink2",
                     anchor="end")
        svg.text((left + right) / 2, bottom + 36, language["threads"], size=11, color="muted",
                 anchor="middle")
        ends = []
        for variant in variants:
            rows = sorted(run[variant], key=lambda r: int(r["threads"]))
            points = [(x_scale(int(r["threads"])), y_scale(y_value(r))) for r in rows]
            svg.polyline(points, ENTITY[variant])
            svg.dot(*points[-1], ENTITY[variant], radius=4)
            ends.append([points[-1][1], language["names"][variant]])
        ends.sort()
        for i in range(1, len(ends)):  # keep end labels at least 14px apart
            ends[i][0] = max(ends[i][0], ends[i - 1][0] + 14)
        for y, name in ends:
            svg.text(right + 10, y + 4, name, size=11.5, color="ink2")


def scaling_rows(run, name):
    grouped = {}
    for r in read_csv(run, name):
        if r.get("qos", "interactive") == "interactive":
            grouped.setdefault(r["variant"], []).append(r)
    return grouped


def entity_legend(svg, lang):
    language = LANGUAGES[lang]
    legend(svg, 24, 76, [("s1", language["names"]["base"], False),
                         ("s2", language["names"]["full_v2_pgo"], False),
                         ("s3", language["uint8_sift_only"], False)])


def scaling_figure(theme, lang):
    words = LANGUAGES[lang]["scaling"]
    sift, gist = scaling_rows(BANDWIDTH, "scaling_summary.csv"), scaling_rows(GIST, "scaling_summary.csv")
    svg = Svg(720, 352, theme, lang)
    header(svg, words["title"], words["subtitle"])
    entity_legend(svg, lang)
    panels(svg, lang, 128, 160,
           [("SIFT1M", sift, ["base", "full_v2_pgo", "full_v2_u8"], 350000),
            ("GIST1M", gist, ["base", "full_v2_pgo"], 5000)],
           lambda top: [0, top / 3.5, top / 1.75, top * 3 / 3.5] if top > 10000 else [0, 1000, 2000, 3000, 4000, 5000],
           lambda r: float(r["qps_median"]),
           lambda v: f"{v / 1000:g}K" if v else "0")
    svg.save(figure_path("scaling", theme, lang), words["label"])


def utilization_figure(theme, lang):
    words = LANGUAGES[lang]["utilization"]
    sift = scaling_rows(BANDWIDTH, "scaling_analysis.csv")
    gist = scaling_rows(GIST, "scaling_analysis.csv")
    svg = Svg(720, 352, theme, lang)
    header(svg, words["title"], words["subtitle"])
    entity_legend(svg, lang)
    panels(svg, lang, 128, 160,
           [("SIFT1M", sift, ["base", "full_v2_pgo", "full_v2_u8"], 1.0),
            ("GIST1M", gist, ["base", "full_v2_pgo"], 1.0)],
           lambda top: [0, 0.25, 0.5, 0.75, 1.0],
           lambda r: float(r["utilization"]),
           lambda v: f"{v * 100:.0f}%",
           reference=(1.0, words["capacity"]))
    svg.save(figure_path("utilization", theme, lang), words["label"])


def bottleneck_figure(theme, lang):
    words = LANGUAGES[lang]["bottlenecks"]
    rows = {r["variant"]: r for r in read_csv(SECOND_LAYER, "cpu_bottlenecks.csv")}
    parts = list(zip(["useful_pct", "delivery_pct", "processing_pct", "discarded_pct"],
                     words["parts"], ["s1", "s2", "s3", "s4"]))
    bars = list(zip(words["bars"], [rows["baseline"], rows["full_stack"], rows["full_stack_v2"]]))
    svg = Svg(720, 248, theme, lang)
    header(svg, words["title"], words["subtitle"])
    x = 24
    for _, label, color in parts:
        svg.block(x, 66, 12, 12, color, radius=3)
        svg.text(x + 18, 76, label, size=12, color="ink2")
        x += 18 + text_width(label, 12) + 22
    left, right, top, height, gap = 172, 680, 104, 28, 2
    for i, (name, record) in enumerate(bars):
        y = top + i * (height + 14)
        svg.text(left - 12, y + 18, name, size=12.5, anchor="end")
        total = sum(float(record[key]) for key, _, _ in parts)
        x = left
        span = right - left - gap * (len(parts) - 1)
        for key, _, color in parts:
            share = float(record[key]) / total
            width = share * span
            if width > 0:
                svg.block(x, y, width, height, color)
                label = f"{share * 100:.0f}%"
                if width >= text_width(label, 12) + 14:
                    ink = "on_s4" if color == "s4" else "on_fill"
                    svg.text(x + 7, y + 18, label, size=12, color=ink, weight=600)
            x += width + gap
    svg.save(figure_path("bottlenecks", theme, lang), words["label"])


def main():
    parser = argparse.ArgumentParser(description="Draws the figures from the results.")
    parser.add_argument("--translation", action="append", default=[], metavar="LABELS.json",
                        help="a translation of the labels; adds a set of figures in its language")
    parser.add_argument("--translation-dir", default=OUT, metavar="DIR",
                        help="where translated figures go (default: results/figures)")
    args = parser.parse_args()
    for path in args.translation:
        with open(path, encoding="utf-8") as file:
            labels = json.load(file)
        LANGUAGES[labels["lang"]] = labels
        OUTPUT[labels["lang"]] = args.translation_dir
    figures = (stack_figure, effects_figure, scaling_figure, utilization_figure, bottleneck_figure)
    for lang in LANGUAGES:
        os.makedirs(OUTPUT[lang], exist_ok=True)
        for theme in THEMES:
            for figure in figures:
                figure(theme, lang)
        print(f"wrote {len(THEMES) * len(figures)} figures to {os.path.relpath(OUTPUT[lang], ROOT)}")


if __name__ == "__main__":
    main()
