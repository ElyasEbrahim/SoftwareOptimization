# Run 20261125-bandwidth

- Machine: Apple M3 Max, macOS 15.8.3 (24H241), power: AC Power
- Data validation: PASS
- Index: sha256 487e655ffa27… matches the pinned graph
- Search setting: ef=52, recall@10 = 0.9504
- Prefetch window: 12 vectors, tuned on held-out queries
- Byte-identical top-10 results across all variants: yes

## Throughput, one thread, 10,000 queries

| Variant | Change | QPS | vs baseline | p99 (µs) | Bytes per vector |
|---|---|---:|---:|---:|---:|
| base | Baseline: hnswlib C++ build flags | 8,883 | 1.00× | 199.2 | 652 |
| full_v2_pgo | Full stack + branchless filter + PGO | 23,921 | 2.69× | 68.2 | 652 |
| full_v2_u8 | Stack v2 with lossless uint8 vectors | 36,638 | 4.12× | 42.8 | 268 |

## Effects measured within each cycle

Median of the per-cycle throughput ratios, with a 95% bootstrap interval. p-values come from an exact sign-flip test, adjusted with Benjamini-Hochberg.

| Effect | Median | 95% CI | Adjusted p | Significant |
|---|---:|---|---:|---|
| Representation: lossless uint8 vectors | 1.531× | 1.478 to 1.540 | 0.0019 | yes |
| Full stack v2 vs baseline | 2.701× | 2.644 to 2.736 | 0.0019 | yes |
| Full stack v2 with uint8 vs baseline | 4.121× | 4.010 to 4.150 | 0.0019 | yes |

## Multi-thread scaling

| Variant | Threads | QoS | QPS | vs 1 thread | Efficiency | vs baseline | Identical |
|---|---:|---|---:|---:|---:|---:|---|
| base | 1 | interactive | 8,567 | 1.00× | 1.0 | 1.00× | True |
| base | 2 | interactive | 16,822 | 1.96× | 0.982 | 1.00× | True |
| base | 4 | interactive | 31,477 | 3.67× | 0.919 | 1.00× | True |
| base | 6 | interactive | 44,895 | 5.24× | 0.873 | 1.00× | True |
| base | 8 | interactive | 61,470 | 7.17× | 0.897 | 1.00× | True |
| base | 10 | interactive | 75,503 | 8.81× | 0.881 | 1.00× | True |
| base | 12 | interactive | 87,907 | 10.26× | 0.855 | 1.00× | True |
| base | 14 | interactive | 91,993 | 10.74× | 0.767 | 1.00× | True |
| base | 16 | interactive | 94,636 | 11.05× | 0.69 | 1.00× | True |
| base | 4 | background | 9,902 | 1.16× | 0.289 | 1.00× | True |
| full_v2_pgo | 1 | interactive | 23,219 | 1.00× | 1.0 | 2.71× | True |
| full_v2_pgo | 2 | interactive | 46,152 | 1.99× | 0.994 | 2.74× | True |
| full_v2_pgo | 4 | interactive | 83,160 | 3.58× | 0.895 | 2.64× | True |
| full_v2_pgo | 6 | interactive | 116,397 | 5.01× | 0.836 | 2.59× | True |
| full_v2_pgo | 8 | interactive | 141,657 | 6.10× | 0.763 | 2.31× | True |
| full_v2_pgo | 10 | interactive | 159,925 | 6.89× | 0.689 | 2.12× | True |
| full_v2_pgo | 12 | interactive | 173,004 | 7.45× | 0.621 | 1.97× | True |
| full_v2_pgo | 14 | interactive | 166,511 | 7.17× | 0.512 | 1.81× | True |
| full_v2_pgo | 16 | interactive | 167,536 | 7.21× | 0.451 | 1.77× | True |
| full_v2_pgo | 4 | background | 21,725 | 0.94× | 0.234 | 2.19× | True |
| full_v2_u8 | 1 | interactive | 35,977 | 1.00× | 1.0 | 4.20× | True |
| full_v2_u8 | 2 | interactive | 69,470 | 1.93× | 0.965 | 4.13× | True |
| full_v2_u8 | 4 | interactive | 132,284 | 3.68× | 0.919 | 4.20× | True |
| full_v2_u8 | 6 | interactive | 183,667 | 5.11× | 0.851 | 4.09× | True |
| full_v2_u8 | 8 | interactive | 226,366 | 6.29× | 0.787 | 3.68× | True |
| full_v2_u8 | 10 | interactive | 277,640 | 7.72× | 0.772 | 3.68× | True |
| full_v2_u8 | 12 | interactive | 321,678 | 8.94× | 0.745 | 3.66× | True |
| full_v2_u8 | 14 | interactive | 330,896 | 9.20× | 0.657 | 3.60× | True |
| full_v2_u8 | 16 | interactive | 342,358 | 9.52× | 0.595 | 3.62× | True |
| full_v2_u8 | 4 | background | 38,824 | 1.08× | 0.27 | 3.92× | True |

## Measured memory read bandwidth (GB/s)

| Threads | sequential | random512 | random128 |
|---:|---:|---:|---:|
| 1 | 62.84 | 29.87 | 29.79 |
| 2 | 108.3 | 55.92 | 55.93 |
| 4 | 115.87 | 96.13 | 94.01 |
| 6 | 120.38 | 104.57 | 107.17 |
| 8 | 120.83 | 108.67 | 111.17 |
| 10 | 120.83 | 113.1 | 111.76 |
| 12 | 119.84 | 109.58 | 112.96 |
| 14 | 120.58 | 105.82 | 111.4 |
| 16 | 119.73 | 105.55 | 109.8 |

## Memory demand versus measured bandwidth

Demand assumes every vector and neighbor list a query touches comes from memory, so it is an upper bound.

| Variant | Threads | QPS | KB per query | Demand (GB/s) | Capacity (GB/s) | Utilization | p50 latency (µs) |
|---|---:|---:|---:|---:|---:|---:|---:|
| base | 1 | 8,567 | 679.6 | 6.0 | 29.87 | 0.2 | 117.3 |
| base | 2 | 16,822 | 679.6 | 11.7 | 55.92 | 0.209 | 119.8 |
| base | 4 | 31,477 | 679.6 | 21.9 | 96.13 | 0.228 | 127.3 |
| base | 6 | 44,895 | 679.6 | 31.2 | 104.57 | 0.299 | 132.9 |
| base | 8 | 61,470 | 679.6 | 42.8 | 108.67 | 0.394 | 129.6 |
| base | 10 | 75,503 | 679.6 | 52.5 | 113.1 | 0.465 | 131.6 |
| base | 12 | 87,907 | 679.6 | 61.2 | 109.58 | 0.558 | 134.5 |
| base | 14 | 91,993 | 679.6 | 64.0 | 105.82 | 0.605 | 139.2 |
| base | 16 | 94,636 | 679.6 | 65.9 | 105.55 | 0.624 | 141.3 |
| full_v2_pgo | 1 | 23,219 | 549.7 | 13.1 | 29.87 | 0.438 | 42.6 |
| full_v2_pgo | 2 | 46,152 | 549.7 | 26.0 | 55.92 | 0.465 | 42.8 |
| full_v2_pgo | 4 | 83,160 | 549.7 | 46.8 | 96.13 | 0.487 | 47.0 |
| full_v2_pgo | 6 | 116,397 | 549.7 | 65.5 | 104.57 | 0.627 | 50.1 |
| full_v2_pgo | 8 | 141,657 | 549.7 | 79.7 | 108.67 | 0.734 | 55.2 |
| full_v2_pgo | 10 | 159,925 | 549.7 | 90.0 | 113.1 | 0.796 | 61.0 |
| full_v2_pgo | 12 | 173,004 | 549.7 | 97.4 | 109.58 | 0.889 | 67.8 |
| full_v2_pgo | 14 | 166,511 | 549.7 | 93.7 | 105.82 | 0.886 | 76.1 |
| full_v2_pgo | 16 | 167,536 | 549.7 | 94.3 | 105.55 | 0.893 | 80.2 |
| full_v2_u8 | 1 | 35,977 | 147.5 | 5.4 | 29.79 | 0.182 | 27.5 |
| full_v2_u8 | 2 | 69,470 | 147.5 | 10.5 | 55.93 | 0.188 | 28.5 |
| full_v2_u8 | 4 | 132,284 | 147.5 | 20.0 | 94.01 | 0.213 | 29.7 |
| full_v2_u8 | 6 | 183,667 | 147.5 | 27.7 | 107.17 | 0.259 | 31.2 |
| full_v2_u8 | 8 | 226,366 | 147.5 | 34.2 | 111.17 | 0.308 | 34.3 |
| full_v2_u8 | 10 | 277,640 | 147.5 | 41.9 | 111.76 | 0.375 | 34.6 |
| full_v2_u8 | 12 | 321,678 | 147.5 | 48.6 | 112.96 | 0.43 | 35.7 |
| full_v2_u8 | 14 | 330,896 | 147.5 | 50.0 | 111.4 | 0.449 | 37.4 |
| full_v2_u8 | 16 | 342,358 | 147.5 | 51.7 | 109.8 | 0.471 | 38.6 |

## Formal verification

```
Kernel lemmas for 128-dimensional vectors with integer components in [0, 255]; largest sum 8,323,200 < 2^24 = 16,777,216
  K0 subtracting two components is exact                             PROVED  [0.96s]
  K1 squaring a difference is exact                                  PROVED  [6.39s]
  K2 every partial sum up to the maximum is representable            PROVED  [0.04s]
  K3 adding two partial sums is exact                                PROVED  [5.44s]
  K4 fused square-and-add is exact, all 511 differences              PROVED  [8.61s]
  K5 uint8 absolute difference squared equals the true square        PROVED  [12.20s]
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

## Stage durations

```
env: 0 s
fetch: 1 s
build: 19 s
data: 7 s
index: 1 s
tune: 226 s
matrix: 189 s
scaling: 332 s
bandwidth: 11 s
verify: 71 s
```
