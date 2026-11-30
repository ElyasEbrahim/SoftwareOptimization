# Run 20261125-second-layer

- Machine: Apple M3 Max, macOS 15.8.3 (24H241), power: AC Power
- Data validation: PASS
- Index: sha256 487e655ffa27… matches the pinned graph
- Search setting: ef=52, recall@10 = 0.9504
- Prefetch window: 12 vectors, tuned on held-out queries
- Byte-identical top-10 results across all variants: yes

## Throughput, one thread, 10,000 queries

| Variant | Change | QPS | vs baseline | p99 (µs) | Bytes per vector |
|---|---|---:|---:|---:|---:|
| pip | Python package flags (no -ffast-math) | 5,468 | 0.63× | 308.0 | 652 |
| base | Baseline: hnswlib C++ build flags | 8,629 | 1.00× | 193.1 | 652 |
| control | A/A control: patched header, features off | 8,617 | 1.00× | 195.1 | 652 |
| neon | Hand-written NEON kernel | 8,608 | 1.00× | 195.4 | 652 |
| pf_stock | x86 prefetch logic ported to ARM | 9,400 | 1.09× | 183.9 | 652 |
| pf_full | Whole-vector windowed prefetch | 20,715 | 2.40× | 72.9 | 652 |
| aligned | Cache-line-aligned records | 8,916 | 1.03× | 177.7 | 768 |
| split | Vectors split from links | 8,926 | 1.03× | 177.4 | 652 |
| bfs | BFS graph reordering | 9,387 | 1.09× | 185.2 | 652 |
| rcm | RCM graph reordering | 9,293 | 1.08× | 187.2 | 652 |
| base_pgo | PGO only | 8,666 | 1.00× | 193.8 | 652 |
| split_pf | Split layout + prefetch | 22,043 | 2.55× | 67.5 | 652 |
| split_pf_rcm | Split layout + prefetch + RCM | 22,285 | 2.58× | 68.2 | 652 |
| full_pgo | Split layout + prefetch + RCM + PGO | 22,451 | 2.60× | 68.3 | 652 |
| pf_branchless | Prefetch + branchless visited filter | 21,441 | 2.48× | 71.8 | 652 |
| pf_batch | Prefetch + batched distances | 20,532 | 2.38× | 75.1 | 652 |
| pf_batch_ea | Prefetch + batched distances + early abandon | 19,062 | 2.21× | 78.0 | 652 |
| full_v2_pgo | Full stack + branchless filter + PGO | 23,180 | 2.69× | 66.8 | 652 |

## Effects measured within each cycle

Median of the per-cycle throughput ratios, with a 95% bootstrap interval. p-values come from an exact sign-flip test, adjusted with Benjamini-Hochberg.

| Effect | Median | 95% CI | Adjusted p | Significant |
|---|---:|---|---:|---|
| A/A control (noise floor) | 0.997× | 0.993 to 1.001 | 0.1074 | no |
| Compiler: -ffast-math vs Python flags | 1.580× | 1.570 to 1.596 | 0.0029 | yes |
| ISA: hand-written NEON | 0.991× | 0.989 to 1.000 | 0.0276 | yes |
| Prefetch: x86 logic ported to ARM | 1.093× | 1.085 to 1.097 | 0.0029 | yes |
| Prefetch: whole-vector window | 2.407× | 2.353 to 2.415 | 0.0029 | yes |
| Layout: aligned records | 1.031× | 1.010 to 1.037 | 0.1143 | no |
| Layout: vectors split from links | 1.030× | 1.023 to 1.038 | 0.0029 | yes |
| Order: BFS | 1.090× | 1.082 to 1.094 | 0.0029 | yes |
| Order: RCM | 1.080× | 1.072 to 1.084 | 0.0054 | yes |
| Compiler: PGO | 1.004× | 0.999 to 1.010 | 0.9902 | no |
| Branches: branchless visited filter | 1.035× | 1.028 to 1.039 | 0.0029 | yes |
| Loop: batched distances | 0.990× | 0.985 to 0.996 | 0.3578 | no |
| Loop: early abandon | 0.925× | 0.923 to 0.929 | 0.0029 | yes |
| Stack: add split layout to prefetch | 1.060× | 1.059 to 1.071 | 0.0029 | yes |
| Stack: add RCM | 1.009× | 1.006 to 1.010 | 0.0029 | yes |
| Stack: add PGO | 1.005× | 1.001 to 1.014 | 0.1143 | no |
| Stack: add branchless filter | 1.033× | 1.028 to 1.063 | 0.0029 | yes |
| Full stack vs baseline | 2.605× | 2.556 to 2.611 | 0.0029 | yes |
| Full stack v2 vs baseline | 2.690× | 2.672 to 2.732 | 0.0029 | yes |

## Multi-thread scaling

| Variant | Threads | QoS | QPS | vs 1 thread | Efficiency | vs baseline | Identical |
|---|---:|---|---:|---:|---:|---:|---|
| base | 1 | interactive | 8,591 | 1.00× | 1.0 | 1.00× | True |
| base | 2 | interactive | 16,861 | 1.96× | 0.981 | 1.00× | True |
| base | 4 | interactive | 31,771 | 3.70× | 0.925 | 1.00× | True |
| base | 8 | interactive | 61,344 | 7.14× | 0.893 | 1.00× | True |
| base | 12 | interactive | 88,292 | 10.28× | 0.856 | 1.00× | True |
| base | 16 | interactive | 92,435 | 10.76× | 0.672 | 1.00× | True |
| base | 4 | background | 10,087 | 1.17× | 0.294 | 1.00× | True |
| full_v2_pgo | 1 | interactive | 23,258 | 1.00× | 1.0 | 2.71× | True |
| full_v2_pgo | 2 | interactive | 46,130 | 1.98× | 0.992 | 2.74× | True |
| full_v2_pgo | 4 | interactive | 85,086 | 3.66× | 0.915 | 2.68× | True |
| full_v2_pgo | 8 | interactive | 141,273 | 6.07× | 0.759 | 2.30× | True |
| full_v2_pgo | 12 | interactive | 173,388 | 7.46× | 0.621 | 1.96× | True |
| full_v2_pgo | 16 | interactive | 166,570 | 7.16× | 0.448 | 1.80× | True |
| full_v2_pgo | 4 | background | 24,073 | 1.03× | 0.259 | 2.39× | True |

## CPU bottlenecks during queries (Instruments CPU Counters)

| Variant | Useful | Delivery | Processing | Discarded |
|---|---:|---:|---:|---:|
| baseline | 7.4% | 2.83% | 80.44% | 9.33% |
| full_stack | 20.63% | 3.91% | 49.43% | 26.03% |
| full_stack_v2 | 22.4% | 3.34% | 51.03% | 23.22% |

## Stage durations

```
env: 0 s
fetch: 1 s
build: 16 s
data: 8 s
index: 1 s
tune: 197 s
matrix: 1408 s
scaling: 176 s
counters: 266 s
```
