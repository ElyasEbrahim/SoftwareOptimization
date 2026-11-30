# Run 20261128-clean-clone

- Machine: Apple M3 Max, macOS 15.8.3 (24H241), power: AC Power
- Data validation: PASS
- Index: sha256 487e655ffa27… matches the pinned graph
- Search setting: ef=52, recall@10 = 0.9504
- Prefetch window: 16 vectors, tuned on held-out queries
- Byte-identical top-10 results across all variants: yes

## Throughput, one thread, 10,000 queries

| Variant | Change | QPS | vs baseline | p99 (µs) | Bytes per vector |
|---|---|---:|---:|---:|---:|
| pip | Python package flags (no -ffast-math) | 5,920 | 0.63× | 239.8 | 652 |
| base | Baseline: hnswlib C++ build flags | 9,394 | 1.00× | 152.2 | 652 |
| control | A/A control: patched header, features off | 9,138 | 0.97× | 162.6 | 652 |
| neon | Hand-written NEON kernel | 9,368 | 1.00× | 149.6 | 652 |
| pf_stock | x86 prefetch logic ported to ARM | 10,296 | 1.10× | 136.2 | 652 |
| pf_full | Whole-vector windowed prefetch | 21,984 | 2.34× | 59.6 | 652 |
| aligned | Cache-line-aligned records | 9,517 | 1.01× | 148.4 | 768 |
| split | Vectors split from links | 9,524 | 1.01× | 150.2 | 652 |
| bfs | BFS graph reordering | 10,178 | 1.08× | 142.8 | 652 |
| rcm | RCM graph reordering | 10,152 | 1.08× | 142.2 | 652 |
| base_pgo | PGO only | 9,474 | 1.01× | 146.5 | 652 |
| split_pf | Split layout + prefetch | 23,201 | 2.47× | 57.5 | 652 |
| split_pf_rcm | Split layout + prefetch + RCM | 24,287 | 2.58× | 52.5 | 652 |
| full_pgo | Split layout + prefetch + RCM + PGO | 24,504 | 2.61× | 51.8 | 652 |
| pf_branchless | Prefetch + branchless visited filter | 23,328 | 2.48× | 55.6 | 652 |
| pf_batch | Prefetch + batched distances | 22,398 | 2.38× | 57.5 | 652 |
| pf_batch_ea | Prefetch + batched distances + early abandon | 19,845 | 2.11× | 69.5 | 652 |
| full_v2_pgo | Full stack + branchless filter + PGO | 25,330 | 2.70× | 51.6 | 652 |
| full_v2_u8 | Stack v2 with lossless uint8 vectors | 38,818 | 4.13× | 33.7 | 268 |

## Effects measured within each cycle

Median of the per-cycle throughput ratios, with a 95% bootstrap interval. p-values come from an exact sign-flip test, adjusted with Benjamini-Hochberg.

| Effect | Median | 95% CI | Adjusted p | Significant |
|---|---:|---|---:|---|
| A/A control (noise floor) | 0.975× | 0.952 to 1.006 | 0.1250 | no |
| Compiler: -ffast-math vs Python flags | 1.585× | 1.535 to 1.645 | 0.0833 | no |
| ISA: hand-written NEON | 0.998× | 0.983 to 1.015 | 1.0000 | no |
| Prefetch: x86 logic ported to ARM | 1.103× | 1.043 to 1.139 | 0.0833 | no |
| Prefetch: whole-vector window | 2.355× | 2.319 to 2.365 | 0.0833 | no |
| Layout: aligned records | 1.014× | 1.000 to 1.049 | 0.0833 | no |
| Layout: vectors split from links | 1.005× | 0.994 to 1.057 | 0.2941 | no |
| Order: BFS | 1.087× | 1.025 to 1.127 | 0.0833 | no |
| Order: RCM | 1.088× | 1.018 to 1.123 | 0.0833 | no |
| Compiler: PGO | 1.007× | 0.979 to 1.042 | 0.6250 | no |
| Branches: branchless visited filter | 1.057× | 1.039 to 1.063 | 0.0833 | no |
| Loop: batched distances | 1.011× | 0.989 to 1.039 | 0.2344 | no |
| Loop: early abandon | 0.904× | 0.863 to 0.922 | 0.0833 | no |
| Stack: add split layout to prefetch | 1.077× | 1.003 to 1.083 | 0.0833 | no |
| Stack: add RCM | 1.033× | 1.014 to 1.080 | 0.0833 | no |
| Stack: add PGO | 1.007× | 0.957 to 1.019 | 1.0000 | no |
| Stack: add branchless filter | 1.049× | 1.008 to 1.100 | 0.0833 | no |
| Representation: lossless uint8 vectors | 1.527× | 1.439 to 1.581 | 0.0833 | no |
| Full stack vs baseline | 2.582× | 2.521 to 2.713 | 0.0833 | no |
| Full stack v2 vs baseline | 2.745× | 2.600 to 2.773 | 0.0833 | no |
| Full stack v2 with uint8 vs baseline | 4.168× | 3.917 to 4.264 | 0.0833 | no |

## Multi-thread scaling

| Variant | Threads | QoS | QPS | vs 1 thread | Efficiency | vs baseline | Identical |
|---|---:|---|---:|---:|---:|---:|---|
| base | 1 | interactive | 9,278 | 1.00× | 1.0 | 1.00× | True |
| base | 2 | interactive | 18,053 | 1.95× | 0.973 | 1.00× | True |
| base | 4 | interactive | 32,714 | 3.53× | 0.882 | 1.00× | True |
| base | 6 | interactive | 48,486 | 5.23× | 0.871 | 1.00× | True |
| base | 8 | interactive | 66,824 | 7.20× | 0.9 | 1.00× | True |
| base | 10 | interactive | 80,878 | 8.72× | 0.872 | 1.00× | True |
| base | 12 | interactive | 95,854 | 10.33× | 0.861 | 1.00× | True |
| base | 14 | interactive | 101,522 | 10.94× | 0.782 | 1.00× | True |
| base | 16 | interactive | 108,326 | 11.68× | 0.73 | 1.00× | True |
| base | 4 | background | 9,338 | 1.01× | 0.252 | 1.00× | True |
| full_v2_pgo | 1 | interactive | 25,506 | 1.00× | 1.0 | 2.75× | True |
| full_v2_pgo | 2 | interactive | 50,858 | 1.99× | 0.997 | 2.82× | True |
| full_v2_pgo | 4 | interactive | 84,413 | 3.31× | 0.827 | 2.58× | True |
| full_v2_pgo | 6 | interactive | 133,313 | 5.23× | 0.871 | 2.75× | True |
| full_v2_pgo | 8 | interactive | 153,475 | 6.02× | 0.752 | 2.30× | True |
| full_v2_pgo | 10 | interactive | 169,125 | 6.63× | 0.663 | 2.09× | True |
| full_v2_pgo | 12 | interactive | 180,324 | 7.07× | 0.589 | 1.88× | True |
| full_v2_pgo | 14 | interactive | 177,230 | 6.95× | 0.496 | 1.75× | True |
| full_v2_pgo | 16 | interactive | 178,951 | 7.02× | 0.438 | 1.65× | True |
| full_v2_pgo | 4 | background | 19,932 | 0.78× | 0.195 | 2.13× | True |
| full_v2_u8 | 1 | interactive | 38,608 | 1.00× | 1.0 | 4.16× | True |
| full_v2_u8 | 2 | interactive | 76,822 | 1.99× | 0.995 | 4.25× | True |
| full_v2_u8 | 4 | interactive | 143,911 | 3.73× | 0.932 | 4.40× | True |
| full_v2_u8 | 6 | interactive | 206,993 | 5.36× | 0.894 | 4.27× | True |
| full_v2_u8 | 8 | interactive | 235,374 | 6.10× | 0.762 | 3.52× | True |
| full_v2_u8 | 10 | interactive | 280,871 | 7.28× | 0.727 | 3.47× | True |
| full_v2_u8 | 12 | interactive | 319,229 | 8.27× | 0.689 | 3.33× | True |
| full_v2_u8 | 14 | interactive | 322,616 | 8.36× | 0.597 | 3.18× | True |
| full_v2_u8 | 16 | interactive | 335,523 | 8.69× | 0.543 | 3.10× | True |
| full_v2_u8 | 4 | background | 41,845 | 1.08× | 0.271 | 4.48× | True |

## Measured memory read bandwidth (GB/s)

| Threads | sequential | random512 | random128 | random3840 |
|---:|---:|---:|---:|---:|
| 1 | 66.35 | 31.73 | 33.2 | 25.66 |
| 2 | 123.07 | 60.48 | 63.31 | 52.36 |
| 4 | 127.02 | 103.83 | 110.83 | 94.04 |
| 6 | 127.21 | 110.6 | 100.39 | 95.83 |
| 8 | 127.86 | 113.03 | 112.27 | 95.55 |
| 10 | 127.66 | 117.05 | 110.19 | 98.12 |
| 12 | 127.87 | 116.68 | 118.22 | 97.5 |
| 14 | 127.55 | 113.36 | 118.8 | 93.79 |
| 16 | 127.31 | 112.06 | 116.05 | 95.09 |

## Memory demand versus measured bandwidth

Demand assumes every vector and neighbor list a query touches comes from memory, so it is an upper bound.

| Variant | Threads | QPS | KB per query | Demand (GB/s) | Capacity (GB/s) | Utilization | p50 latency (µs) |
|---|---:|---:|---:|---:|---:|---:|---:|
| base | 1 | 9,278 | 679.5 | 6.5 | 31.73 | 0.203 | 110.3 |
| base | 2 | 18,053 | 679.5 | 12.6 | 60.48 | 0.208 | 113.2 |
| base | 4 | 32,714 | 679.5 | 22.8 | 103.83 | 0.219 | 122.6 |
| base | 6 | 48,486 | 679.5 | 33.7 | 110.6 | 0.305 | 124.7 |
| base | 8 | 66,824 | 679.5 | 46.5 | 113.03 | 0.411 | 121.4 |
| base | 10 | 80,878 | 679.5 | 56.3 | 117.05 | 0.481 | 125.5 |
| base | 12 | 95,854 | 679.5 | 66.7 | 116.68 | 0.572 | 126.2 |
| base | 14 | 101,522 | 679.5 | 70.6 | 113.36 | 0.623 | 130.4 |
| base | 16 | 108,326 | 679.5 | 75.4 | 112.06 | 0.673 | 133.4 |
| full_v2_pgo | 1 | 25,506 | 549.7 | 14.4 | 31.73 | 0.452 | 39.5 |
| full_v2_pgo | 2 | 50,858 | 549.7 | 28.6 | 60.48 | 0.473 | 39.7 |
| full_v2_pgo | 4 | 84,413 | 549.7 | 47.5 | 103.83 | 0.458 | 46.5 |
| full_v2_pgo | 6 | 133,313 | 549.7 | 75.0 | 110.6 | 0.678 | 45.1 |
| full_v2_pgo | 8 | 153,475 | 549.7 | 86.4 | 113.03 | 0.764 | 51.6 |
| full_v2_pgo | 10 | 169,125 | 549.7 | 95.2 | 117.05 | 0.813 | 58.2 |
| full_v2_pgo | 12 | 180,324 | 549.7 | 101.5 | 116.68 | 0.87 | 65.3 |
| full_v2_pgo | 14 | 177,230 | 549.7 | 99.8 | 113.36 | 0.88 | 73.9 |
| full_v2_pgo | 16 | 178,951 | 549.7 | 100.7 | 112.06 | 0.899 | 80.4 |
| full_v2_u8 | 1 | 38,608 | 147.5 | 5.8 | 33.2 | 0.176 | 26.0 |
| full_v2_u8 | 2 | 76,822 | 147.5 | 11.6 | 63.31 | 0.183 | 26.2 |
| full_v2_u8 | 4 | 143,911 | 147.5 | 21.7 | 110.83 | 0.196 | 27.8 |
| full_v2_u8 | 6 | 206,993 | 147.5 | 31.3 | 100.39 | 0.311 | 29.0 |
| full_v2_u8 | 8 | 235,374 | 147.5 | 35.5 | 112.27 | 0.317 | 33.8 |
| full_v2_u8 | 10 | 280,871 | 147.5 | 42.4 | 110.19 | 0.385 | 34.9 |
| full_v2_u8 | 12 | 319,229 | 147.5 | 48.2 | 118.22 | 0.408 | 36.9 |
| full_v2_u8 | 14 | 322,616 | 147.5 | 48.7 | 118.8 | 0.41 | 39.4 |
| full_v2_u8 | 16 | 335,523 | 147.5 | 50.7 | 116.05 | 0.437 | 41.1 |

## Formal verification

```
Kernel lemmas for 128-dimensional vectors with integer components in [0, 255]; largest sum 8,323,200 < 2^24 = 16,777,216
  K0 subtracting two components is exact                             PROVED  [0.96s]
  K1 squaring a difference is exact                                  PROVED  [6.35s]
  K2 every partial sum up to the maximum is representable            PROVED  [0.04s]
  K3 adding two partial sums is exact                                PROVED  [5.41s]
  K4 fused square-and-add is exact, all 511 differences              PROVED  [8.43s]
  K5 uint8 absolute difference squared equals the true square        PROVED  [12.21s]
  K5 the uint8 kernel's sum converts to float exactly                PROVED  [0.05s]
  Control: summation order matters above 2^24                        COUNTEREXAMPLE FOUND (expected)  [0.13s]
  Control: components up to 5000 make some squares inexact           COUNTEREXAMPLE FOUND (expected)  [0.08s]
  ALL KERNEL CHECKS PASSED (9 of 9)
Search-loop lemmas (inductive steps, any list length, any distance values)
  S1 filter-first loop tracks the stock loop, one neighbor per step      PROVED  [0.00s]
  S1 pending entries below the count are never overwritten               PROVED  [0.00s]
  S2 branchless filter tracks the branchy filter, one neighbor per step  PROVED  [0.00s]
  Control: branchless filter that counts before writing                  COUNTEREXAMPLE FOUND (expected)  [0.00s]
  S3 precomputing a distance keeps D[j] = dist(P[j]) for every filled slot PROVED  [0.00s]
  S3 the batched body sees the same distance as the unbatched body       PROVED  [0.00s]
  S4 early abandon makes the same decision as the full distance          PROVED  [0.00s]
  Control: early abandon even when the result set is not full            COUNTEREXAMPLE FOUND (expected)  [0.00s]
  Control: early abandon against a bound below the starting bound        COUNTEREXAMPLE FOUND (expected)  [0.00s]
  S5 relabeled search tracks the original, one neighbor per step         PROVED  [0.00s]
  S5 next node to expand, stop decision, and pop commute with relabeling PROVED  [0.00s]
  S5 upper-layer greedy step picks the relabeled node                    PROVED  [0.00s]
  S5 each extracted result has the same distance and label               PROVED  [0.00s]
  Control: relabeling that reorders a neighbor list                      COUNTEREXAMPLE FOUND (expected)  [0.00s]
  ALL SEARCH CHECKS PASSED (14 of 14)
Hardware: FMLA is exact on all 4,242,036,351 kernel inputs             CHECKED
  inputs checked 4242036351 of 4242036351, mismatches 0
  Control: validator rejects a reordered neighbor list: error: validation: neighbor list not renamed in order
  Rewrite check validate_base_aligned_none_float: 22,115,572 neighbor entries match
  Rewrite check validate_split_split_none_float: 22,115,572 neighbor entries match
  Rewrite check validate_base_packed_bfs_float: 22,115,572 neighbor entries match
  Rewrite check validate_base_packed_rcm_float: 22,115,572 neighbor entries match
  Rewrite check validate_full_v2_pgo_split_rcm_float: 22,115,572 neighbor entries match
  Rewrite check validate_full_v2_pgo_split_rcm_u8: 22,115,572 neighbor entries match
```

## CPU bottlenecks during queries (Instruments CPU Counters)

| Variant | Useful | Delivery | Processing | Discarded |
|---|---:|---:|---:|---:|
| baseline | 7.73% | 3.09% | 79.27% | 9.9% |
| full_stack | 21.45% | 3.91% | 48.14% | 26.5% |
| full_stack_v2 | 22.25% | 3.28% | 51.84% | 22.63% |

## Stage durations

```
env: 1 s
fetch: 72 s
build: 19 s
data: 8 s
index: 296 s
tune: 224 s
matrix: 694 s
scaling: 330 s
bandwidth: 15 s
verify: 69 s
counters: 258 s
```
