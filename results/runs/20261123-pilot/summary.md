# Run 20261123-pilot

- Machine: unknown, macOS unknown, power: unknown
- Data validation: PASS
- Index: sha256 487e655ffa27… matches the pinned graph
- Search setting: ef=52, recall@10 = 0.9504
- Prefetch window: 12 vectors, tuned on held-out queries
- Byte-identical top-10 results across all variants: yes

## Throughput, one thread, 10,000 queries

| Variant | Change | QPS | vs baseline | p99 (µs) | Bytes per vector |
|---|---|---:|---:|---:|---:|
| pip | Python package flags (no -ffast-math) | 5,778 | 0.62× | 240.4 | 652 |
| base | Baseline: hnswlib C++ build flags | 9,372 | 1.00× | 153.5 | 652 |
| control | A/A control: patched header, features off | 9,431 | 1.01× | 145.8 | 652 |
| neon | Hand-written NEON kernel | 9,203 | 0.98× | 153.5 | 652 |
| pf_stock | x86 prefetch logic ported to ARM | 10,308 | 1.10× | 137.5 | 652 |
| pf_full | Whole-vector windowed prefetch | 22,634 | 2.42× | 56.0 | 652 |
| aligned | Cache-line-aligned records | 9,562 | 1.02× | 144.0 | 768 |
| split | Vectors split from links | 9,688 | 1.03× | 140.6 | 652 |
| bfs | BFS graph reordering | 10,256 | 1.09× | 139.0 | 652 |
| rcm | RCM graph reordering | 10,240 | 1.09× | 138.0 | 652 |
| base_pgo | PGO only | 9,472 | 1.01× | 145.8 | 652 |
| split_pf | Split layout + prefetch | 23,730 | 2.53× | 53.8 | 652 |
| split_pf_rcm | Split layout + prefetch + RCM | 24,033 | 2.56× | 52.9 | 652 |
| full_pgo | Split layout + prefetch + RCM + PGO | 24,731 | 2.64× | 51.8 | 652 |

## Effects measured within each cycle

An effect is clear when its ratio in every cycle falls outside the A/A control's range.

| Effect | Median | Range | Clear |
|---|---:|---|---|
| A/A control (noise floor) | 1.002× | 0.978 to 1.051 | n/a |
| Compiler: -ffast-math vs Python flags | 1.616× | 1.580 to 1.668 | yes |
| ISA: hand-written NEON | 0.998× | 0.947 to 1.023 | no |
| Prefetch: x86 logic ported to ARM | 1.091× | 1.050 to 1.104 | no |
| Prefetch: whole-vector window | 2.427× | 2.329 to 2.474 | yes |
| Layout: aligned records | 1.012× | 1.000 to 1.059 | no |
| Layout: vectors split from links | 1.021× | 1.016 to 1.058 | no |
| Order: BFS | 1.084× | 1.029 to 1.087 | no |
| Order: RCM | 1.076× | 1.000 to 1.143 | no |
| Compiler: PGO | 1.012× | 0.992 to 1.045 | no |
| Stack: add split layout to prefetch | 1.047× | 1.032 to 1.061 | no |
| Stack: add RCM | 1.018× | 0.945 to 1.102 | no |
| Stack: add PGO | 1.006× | 0.962 to 1.098 | no |
| Full stack vs baseline | 2.622× | 2.458 to 2.759 | yes |

## CPU bottlenecks during queries (Instruments CPU Counters)

| Variant | Useful | Delivery | Processing | Discarded |
|---|---:|---:|---:|---:|
| baseline | 7.35% | 2.95% | 80.32% | 9.38% |
| full_stack | 21.2% | 3.92% | 48.33% | 26.55% |
