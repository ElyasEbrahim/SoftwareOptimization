#!/bin/bash
# Builds the index builder, the data validator, and every search variant.
#   bench/build_variants.sh                     build all non-PGO variants
#   bench/build_variants.sh pgo <ef> [window]   train on held-out queries, then build PGO variants
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/bench/src"
OUT="$ROOT/bench/build"
STOCK="$ROOT/third_party/hnswlib"
PATCHED="$ROOT/bench/patched"
DATA="${BENCH_DATA:-$ROOT/data/sift1m}"
INDEX="${BENCH_INDEX:-$DATA/hnsw_M16_efC200_seed100.idx}"

CXX="$(xcrun --find clang++ 2>/dev/null)"
PROFDATA="$(xcrun --find llvm-profdata 2>/dev/null)"
SDK="$(xcrun --show-sdk-path 2>/dev/null)"

COMMON=(-isysroot "$SDK" -std=c++17 -DNDEBUG -DHAVE_CXX0X -fpic "-I$SRC")
# hnswlib's CMake flags for Clang, without -openmp, which clang parses as an output file name.
BASE=(-O3 -ffast-math -ftree-vectorize -march=native)
# hnswlib's setup.py flags on macOS.
PIP=(-O3 -march=native -mcpu=apple-m1)
PATCH_FLAGS=("-I$PATCHED" -DPILOT_PATCHED)
FULL=("${PATCH_FLAGS[@]}" -DPILOT_PREFETCH=2 -DPILOT_SPLIT_LAYOUT)
# The second-generation stack adds only the branchless filter. Batched distances and early abandon
# were slower on held-out queries (0.99x and 0.91x on 2026-11-25) and are measured on their own.
LOOP_V2=(-DPILOT_BRANCHLESS=1)

mkdir -p "$OUT"

build() {
    local name="$1"
    shift
    "$CXX" "${COMMON[@]}" "$@" "$SRC/search_bench.cpp" -o "$OUT/$name"
    echo "built $name"
}

if [ "${1:-}" = "pgo" ]; then
    EF="${2:?usage: build_variants.sh pgo <ef> [window]}"
    WINDOW="${3:-8}"
    PROFILES="$OUT/pgo"
    mkdir -p "$PROFILES"

    train() {
        local name="$1" layout="$2" order="$3"
        shift 3
        build "${name}_instr" "$@" -fprofile-instr-generate
        rm -f "$PROFILES/$name.profraw"
        LLVM_PROFILE_FILE="$PROFILES/$name.profraw" "$OUT/${name}_instr" \
            "index=$INDEX" "data=$DATA" "ef=$EF" rounds=1 warmup=1 queries=train \
            "layout=$layout" "order=$order" "window=$WINDOW" "variant=${name}_instr" > /dev/null
        "$PROFDATA" merge -o "$PROFILES/$name.profdata" "$PROFILES/$name.profraw"
        build "$name" "$@" "-fprofile-instr-use=$PROFILES/$name.profdata" \
            -Wno-profile-instr-out-of-date -Wno-profile-instr-unprofiled
        rm -f "$OUT/${name}_instr"
    }

    train base_pgo packed none "-I$STOCK" "${BASE[@]}"
    train full_pgo split rcm "${BASE[@]}" "${FULL[@]}"
    train full_v2_pgo split rcm "${BASE[@]}" "${FULL[@]}" "${LOOP_V2[@]}"
    exit 0
fi

"$CXX" "${COMMON[@]}" -O3 -march=native "$SRC/validate_data.cpp" -o "$OUT/validate_data"
echo "built validate_data"
"$CXX" "${COMMON[@]}" -O3 -march=native "$SRC/membw.cpp" -o "$OUT/membw"
echo "built membw"
"$CXX" -isysroot "$SDK" -std=c++20 -O3 -march=native "$ROOT/verify/fma_exhaustive.cpp" \
    -o "$OUT/fma_exhaustive"
echo "built fma_exhaustive"
"$CXX" "${COMMON[@]}" "-I$STOCK" "${BASE[@]}" "$SRC/build_index.cpp" -o "$OUT/build_index"
echo "built build_index"

build pip "-I$STOCK" "${PIP[@]}"
build base "-I$STOCK" "${BASE[@]}"
build count "-I$STOCK" "${BASE[@]}" -DPILOT_COUNT_DISTANCES
build neon "-I$STOCK" "${BASE[@]}" -DPILOT_NEON_KERNEL
build control "${BASE[@]}" "${PATCH_FLAGS[@]}" -DPILOT_PREFETCH=0
build pf_stock "${BASE[@]}" "${PATCH_FLAGS[@]}" -DPILOT_PREFETCH=1
build pf_full "${BASE[@]}" "${PATCH_FLAGS[@]}" -DPILOT_PREFETCH=2
build split "${BASE[@]}" "${PATCH_FLAGS[@]}" -DPILOT_PREFETCH=0 -DPILOT_SPLIT_LAYOUT
build split_pf "${BASE[@]}" "${FULL[@]}"
build pf_branchless "${BASE[@]}" "${PATCH_FLAGS[@]}" -DPILOT_PREFETCH=2 -DPILOT_BRANCHLESS=1
build pf_batch "${BASE[@]}" "${PATCH_FLAGS[@]}" -DPILOT_PREFETCH=2 -DPILOT_BATCH=1
build pf_batch_ea "${BASE[@]}" "${PATCH_FLAGS[@]}" -DPILOT_PREFETCH=2 -DPILOT_BATCH=1 \
    -DPILOT_EARLY_ABANDON=1
build count_hops "${BASE[@]}" "${PATCH_FLAGS[@]}" -DPILOT_PREFETCH=0 -DPILOT_COUNT_HOPS \
    -DPILOT_COUNT_DISTANCES
