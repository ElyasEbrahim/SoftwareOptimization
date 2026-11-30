# Patched hnswlib

These are the headers of [hnswlib](https://github.com/nmslib/hnswlib) at commit `ca426729609b3221563047ceb269cc1213e0d376`, the version in `third_party/hnswlib/`. Only `hnswalg.h` is modified. It adds the optimizations this project measures, each behind a compile-time flag, and `bench/build_variants.sh` builds the combinations:

| Flag | Optimization |
|---|---|
| `PILOT_PREFETCH` | Software prefetch: `1` ports hnswlib's x86 prefetch to ARM unchanged, `2` prefetches whole vectors a tuned number of neighbors ahead |
| `PILOT_SPLIT_LAYOUT` | Stores vectors in their own cache-line-aligned array, apart from the neighbor lists |
| `PILOT_BRANCHLESS` | A branch-free visited check |
| `PILOT_BATCH` | Computes all of a node's new distances before any heap update |
| `PILOT_EARLY_ABANDON` | Stops a distance once a partial sum exceeds the bound |
| `PILOT_COUNT_HOPS` | Counts level-0 node expansions, for the memory-traffic analysis |

With every flag off, it runs upstream's search. The benchmark's `control` variant is that build, the A/A control that must perform like unmodified hnswlib. The other headers are unmodified copies.

hnswlib is licensed under the Apache License 2.0; see [LICENSE](LICENSE).
