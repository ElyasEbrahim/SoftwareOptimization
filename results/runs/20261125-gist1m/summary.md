# Run 20261125-gist1m

- Machine: Apple M3 Max, macOS 15.8.3 (24H241), power: AC Power
- Data validation: PASS
- Index: sha256 43146d634bce…
- Search setting: ef=300, recall@10 = 0.9533
- Prefetch window: 1 vectors, tuned on held-out queries
- Byte-identical top-10 results across all variants: NO

## Throughput, one thread, 10,000 queries

| Variant | Change | QPS | vs baseline | p99 (µs) | Bytes per vector |
|---|---|---:|---:|---:|---:|
| pip | Python package flags (no -ffast-math) | 246 | 0.51× | 5400.2 | 3980 |
| base | Baseline: hnswlib C++ build flags | 484 | 1.00× | 2735.6 | 3980 |
| control | A/A control: patched header, features off | 484 | 1.00× | 2736.8 | 3980 |
| neon | Hand-written NEON kernel | 483 | 1.00× | 2728.4 | 3980 |
| pf_full | Whole-vector windowed prefetch | 1,000 | 2.07× | 1379.3 | 3980 |
| split_pf | Split layout + prefetch | 1,061 | 2.19× | 1212.3 | 3980 |
| split_pf_rcm | Split layout + prefetch + RCM | 1,070 | 2.21× | 1220.0 | 3980 |
| full_pgo | Split layout + prefetch + RCM + PGO | 1,081 | 2.24× | 1186.1 | 3980 |
| pf_branchless | Prefetch + branchless visited filter | 1,008 | 2.08× | 1329.2 | 3980 |
| pf_batch | Prefetch + batched distances | 985 | 2.04× | 1361.3 | 3980 |
| pf_batch_ea | Prefetch + batched distances + early abandon | 956 | 1.98× | 1404.8 | 3980 |
| full_v2_pgo | Full stack + branchless filter + PGO | 1,084 | 2.24× | 1204.6 | 3980 |

## Effects measured within each cycle

Median of the per-cycle throughput ratios, with a 95% bootstrap interval. p-values come from an exact sign-flip test, adjusted with Benjamini-Hochberg.

| Effect | Median | 95% CI | Adjusted p | Significant |
|---|---:|---|---:|---|
| A/A control (noise floor) | 1.002× | 0.991 to 1.004 | 0.6992 | no |
| Compiler: -ffast-math vs Python flags | 1.968× | 1.963 to 1.974 | 0.0059 | yes |
| ISA: hand-written NEON | 0.999× | 0.995 to 1.003 | 0.9043 | no |
| Prefetch: whole-vector window | 2.068× | 2.032 to 2.087 | 0.0059 | yes |
| Branches: branchless visited filter | 1.014× | 0.982 to 1.027 | 0.7336 | no |
| Loop: batched distances | 0.993× | 0.978 to 0.997 | 0.0732 | no |
| Loop: early abandon | 0.966× | 0.948 to 0.987 | 0.3620 | no |
| Stack: add split layout to prefetch | 1.061× | 1.056 to 1.078 | 0.0094 | yes |
| Stack: add RCM | 1.012× | 1.003 to 1.016 | 0.0502 | no |
| Stack: add PGO | 1.009× | 1.004 to 1.015 | 0.0502 | no |
| Stack: add branchless filter | 1.006× | 0.993 to 1.012 | 0.9043 | no |
| Full stack vs baseline | 2.235× | 2.214 to 2.251 | 0.0059 | yes |
| Full stack v2 vs baseline | 2.242× | 2.226 to 2.260 | 0.0059 | yes |

## Multi-thread scaling

| Variant | Threads | QoS | QPS | vs 1 thread | Efficiency | vs baseline | Identical |
|---|---:|---|---:|---:|---:|---:|---|
| base | 1 | interactive | 485 | 1.00× | 1.0 | 1.00× | True |
| base | 2 | interactive | 856 | 1.77× | 0.883 | 1.00× | True |
| base | 4 | interactive | 1,639 | 3.38× | 0.845 | 1.00× | True |
| base | 6 | interactive | 2,363 | 4.87× | 0.812 | 1.00× | True |
| base | 8 | interactive | 2,817 | 5.81× | 0.726 | 1.00× | True |
| base | 10 | interactive | 2,923 | 6.03× | 0.603 | 1.00× | True |
| base | 12 | interactive | 2,994 | 6.18× | 0.515 | 1.00× | True |
| base | 14 | interactive | 2,827 | 5.83× | 0.417 | 1.00× | True |
| base | 16 | interactive | 3,066 | 6.33× | 0.395 | 1.00× | True |
| base | 4 | background | 447 | 0.92× | 0.231 | 1.00× | True |
| full_v2_pgo | 1 | interactive | 1,095 | 1.00× | 1.0 | 2.26× | True |
| full_v2_pgo | 2 | interactive | 2,100 | 1.92× | 0.959 | 2.45× | True |
| full_v2_pgo | 4 | interactive | 3,782 | 3.46× | 0.864 | 2.31× | True |
| full_v2_pgo | 6 | interactive | 4,355 | 3.98× | 0.663 | 1.84× | True |
| full_v2_pgo | 8 | interactive | 4,139 | 3.78× | 0.473 | 1.47× | True |
| full_v2_pgo | 10 | interactive | 4,371 | 3.99× | 0.399 | 1.50× | True |
| full_v2_pgo | 12 | interactive | 4,330 | 3.96× | 0.33 | 1.45× | True |
| full_v2_pgo | 14 | interactive | 4,182 | 3.82× | 0.273 | 1.48× | True |
| full_v2_pgo | 16 | interactive | 4,300 | 3.93× | 0.246 | 1.40× | True |
| full_v2_pgo | 4 | background | 603 | 0.55× | 0.138 | 1.35× | True |

## Measured memory read bandwidth (GB/s)

| Threads | sequential | random512 | random128 | random3840 |
|---:|---:|---:|---:|---:|
| 1 | 71.53 | 32.13 | 32.95 | 27.5 |
| 2 | 123.31 | 59.94 | 55.6 | 52.79 |
| 4 | 127.45 | 97.96 | 110.51 | 95.84 |
| 6 | 127.63 | 110.74 | 97.78 | 97.72 |
| 8 | 127.85 | 108.43 | 110.45 | 99.61 |
| 10 | 127.9 | 112.5 | 110.05 | 100.4 |
| 12 | 127.58 | 116.92 | 118.14 | 97.17 |
| 14 | 126.59 | 112.11 | 117.89 | 93.34 |
| 16 | 127.61 | 112.5 | 118.29 | 96.65 |

## Memory demand versus measured bandwidth

Demand assumes every vector and neighbor list a query touches comes from memory, so it is an upper bound.

| Variant | Threads | QPS | KB per query | Demand (GB/s) | Capacity (GB/s) | Utilization | p50 latency (µs) |
|---|---:|---:|---:|---:|---:|---:|---:|
| base | 1 | 485 | 20151.3 | 10.0 | 27.5 | 0.364 | 2159.2 |
| base | 2 | 856 | 20151.3 | 17.7 | 52.79 | 0.335 | 2421.4 |
| base | 4 | 1,639 | 20151.3 | 33.8 | 95.84 | 0.353 | 2472.2 |
| base | 6 | 2,363 | 20151.3 | 48.8 | 97.72 | 0.499 | 2433.5 |
| base | 8 | 2,817 | 20151.3 | 58.1 | 99.61 | 0.584 | 2805.5 |
| base | 10 | 2,923 | 20151.3 | 60.3 | 100.4 | 0.601 | 3263.2 |
| base | 12 | 2,994 | 20151.3 | 61.8 | 97.17 | 0.636 | 3689.6 |
| base | 14 | 2,827 | 20151.3 | 58.3 | 93.34 | 0.625 | 4402.0 |
| base | 16 | 3,066 | 20151.3 | 63.3 | 96.65 | 0.655 | 4532.8 |
| full_v2_pgo | 1 | 1,095 | 19523.3 | 21.9 | 27.5 | 0.796 | 952.0 |
| full_v2_pgo | 2 | 2,100 | 19523.3 | 42.0 | 52.79 | 0.795 | 987.0 |
| full_v2_pgo | 4 | 3,782 | 19523.3 | 75.6 | 95.84 | 0.789 | 1066.7 |
| full_v2_pgo | 6 | 4,355 | 19523.3 | 87.1 | 97.72 | 0.891 | 1341.9 |
| full_v2_pgo | 8 | 4,139 | 19523.3 | 82.8 | 99.61 | 0.831 | 1815.6 |
| full_v2_pgo | 10 | 4,371 | 19523.3 | 87.4 | 100.4 | 0.87 | 2253.2 |
| full_v2_pgo | 12 | 4,330 | 19523.3 | 86.6 | 97.17 | 0.891 | 2677.0 |
| full_v2_pgo | 14 | 4,182 | 19523.3 | 83.6 | 93.34 | 0.896 | 3211.7 |
| full_v2_pgo | 16 | 4,300 | 19523.3 | 86.0 | 96.65 | 0.89 | 3281.6 |

## Formal verification

```
Kernel exactness lemmas apply only to integer data, so they are skipped for gist.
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
  Control: validator rejects a reordered neighbor list: error: validation: neighbor list not renamed in order
  Rewrite check validate_base_aligned_none_float: 13,215,362 neighbor entries match
  Rewrite check validate_split_split_none_float: 13,215,362 neighbor entries match
  Rewrite check validate_base_packed_bfs_float: 13,215,362 neighbor entries match
  Rewrite check validate_base_packed_rcm_float: 13,215,362 neighbor entries match
  Rewrite check validate_full_v2_pgo_split_rcm_float: 13,215,362 neighbor entries match
```

## Stage durations

```
env: 0 s
fetch: 17 s
build: 19 s
data: 12 s
index: 1344 s
tune: 393 s
matrix: 1602 s
scaling: 393 s
bandwidth: 18 s
verify: 54 s
```
