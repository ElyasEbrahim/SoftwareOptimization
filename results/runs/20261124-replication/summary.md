# Run 20261124-replication

- Machine: Apple M3 Max, macOS 15.8.3 (24H241), power: AC Power
- Data validation: PASS
- Index: sha256 487e655ffa27… matches the pinned graph
- Search setting: ef=52, recall@10 = 0.9504
- Prefetch window: 8 vectors, tuned on held-out queries
- Byte-identical top-10 results across all variants: yes

## Throughput, one thread, 10,000 queries

| Variant | Change | QPS | vs baseline | p99 (µs) | Bytes per vector |
|---|---|---:|---:|---:|---:|
| pip | Python package flags (no -ffast-math) | 6,007 | 0.63× | 228.8 | 652 |
| base | Baseline: hnswlib C++ build flags | 9,501 | 1.00× | 145.0 | 652 |
| control | A/A control: patched header, features off | 9,491 | 1.00× | 143.7 | 652 |
| neon | Hand-written NEON kernel | 9,503 | 1.00× | 144.1 | 652 |
| pf_stock | x86 prefetch logic ported to ARM | 10,462 | 1.10× | 131.6 | 652 |
| pf_full | Whole-vector windowed prefetch | 22,763 | 2.40× | 55.6 | 652 |
| aligned | Cache-line-aligned records | 9,670 | 1.02× | 141.1 | 768 |
| split | Vectors split from links | 9,740 | 1.02× | 144.0 | 652 |
| bfs | BFS graph reordering | 10,362 | 1.09× | 133.1 | 652 |
| rcm | RCM graph reordering | 10,268 | 1.08× | 140.3 | 652 |
| base_pgo | PGO only | 9,617 | 1.01× | 142.1 | 652 |
| split_pf | Split layout + prefetch | 23,189 | 2.44× | 55.3 | 652 |
| split_pf_rcm | Split layout + prefetch + RCM | 23,884 | 2.51× | 52.8 | 652 |
| full_pgo | Split layout + prefetch + RCM + PGO | 23,854 | 2.51× | 53.2 | 652 |

## Effects measured within each cycle

An effect is clear when its ratio in every cycle falls outside the A/A control's range.

| Effect | Median | Range | Clear |
|---|---:|---|---|
| A/A control (noise floor) | 1.000× | 0.888 to 1.008 | n/a |
| Compiler: -ffast-math vs Python flags | 1.583× | 1.557 to 1.729 | yes |
| ISA: hand-written NEON | 0.998× | 0.942 to 1.013 | no |
| Prefetch: x86 logic ported to ARM | 1.103× | 0.978 to 1.119 | no |
| Prefetch: whole-vector window | 2.393× | 2.350 to 2.424 | yes |
| Layout: aligned records | 1.012× | 1.007 to 1.022 | no |
| Layout: vectors split from links | 1.019× | 0.968 to 1.037 | no |
| Order: BFS | 1.096× | 1.071 to 1.106 | yes |
| Order: RCM | 1.084× | 1.011 to 1.099 | yes |
| Compiler: PGO | 1.006× | 0.895 to 1.019 | no |
| Stack: add split layout to prefetch | 1.022× | 0.909 to 1.033 | no |
| Stack: add RCM | 1.023× | 0.990 to 1.159 | no |
| Stack: add PGO | 1.003× | 0.911 to 1.040 | no |
| Full stack vs baseline | 2.510× | 2.255 to 2.549 | yes |

## CPU bottlenecks during queries (Instruments CPU Counters)

| Variant | Useful | Delivery | Processing | Discarded |
|---|---:|---:|---:|---:|
| baseline | 7.81% | 3.13% | 79.11% | 9.94% |
| full_stack | 21.16% | 4.26% | 48.09% | 26.48% |

## Stage durations

```
env: 1 s
fetch: 1 s
build: 13 s
data: 8 s
index: 2 s
tune: 194 s
matrix: 572 s
counters: 143 s
```
