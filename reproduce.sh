#!/bin/bash
# One-click reproduction of the HNSW-on-Apple-Silicon case study.
#
#   ./reproduce.sh               run every stage into results/runs/<timestamp>/
#   ./reproduce.sh <stage>...    run the given stages against the latest run, or the run named by RUN
#
# Stages, in order: env fetch build data index tune matrix scaling bandwidth verify counters report
# Settings: DATASET (sift or gist, default sift), RUN (results directory name),
#           CYCLES (measurement cycles, default 5), FORCE_INDEX=1 (rebuild the index),
#           KEEP_TRACES=1 (keep Instruments traces, ~300 MB each), MATRIX_VARIANTS and
#           SCALING_VARIANTS (comma-separated subsets of variants), MATRIX_ROUNDS (default 5)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BENCH="$ROOT/bench"
SRC="$BENCH/src"
BUILD="$BENCH/build"
RAW="$ROOT/data/raw"
CYCLES="${CYCLES:-5}"
TARGET_RECALL=0.95
WINDOWS="1 2 3 4 6 8 12 16 24 32"
WINDOWS_U8="4 8 12 16 24 32 48 64"
ALL_STAGES="env fetch build data index tune matrix scaling bandwidth verify counters"
HNSWLIB_COMMIT=ca426729609b3221563047ceb269cc1213e0d376

DATASET="${DATASET:-sift}"
case "$DATASET" in
    sift)
        HDF5_NAME=sift-128-euclidean.hdf5
        HDF5_SHA256=dd6f0a6ed6b7ebb8934680f861a33ed01ff33991eaee4fd60914d854a0ca5984
        DATA="$ROOT/data/sift1m"
        INDEX_SHA256=487e655ffa27e1c802aa4bcd590870653b7b5db5b847c0f977765d2bf8e82f78
        INTEGER_DATA=1
        EF_SWEEP=10,20,30,40,45,48,50,51,52,53,54,55,56,58,60,70,80,100,150,200
        ;;
    gist)
        HDF5_NAME=gist-960-euclidean.hdf5
        HDF5_SHA256=8e95831936bfdbfa0a56086942e2cf98cd703517c67f985914183eb4cdbf026a
        DATA="$ROOT/data/gist1m"
        # Pinned from the first build on 2026-11-25; not yet confirmed by a rebuild.
        INDEX_SHA256=43146d634bce6eb2afd72f46443055f25d8ad9c231e63b2cde4073c8815d411b
        INTEGER_DATA=0
        EF_SWEEP=20,40,60,80,100,120,140,160,180,200,250,300,350,400,500,600,800
        # GIST is real-valued, so uint8 storage would be lossy and those variants are left out.
        MATRIX_VARIANTS="${MATRIX_VARIANTS:-pip,control,neon,pf_full,pf_branchless,pf_batch,pf_batch_ea,split_pf,split_pf_rcm,full_pgo,full_v2_pgo}"
        SCALING_VARIANTS="${SCALING_VARIANTS:-base,full_v2_pgo}"
        ;;
    *)
        echo "unknown DATASET $DATASET; use sift or gist" >&2
        exit 2
        ;;
esac
HDF5_URL="https://ann-benchmarks.com/$HDF5_NAME"
INDEX="$DATA/hnsw_M16_efC200_seed100.idx"
export BENCH_DATA="$DATA" BENCH_INDEX="$INDEX"
export MATRIX_VARIANTS="${MATRIX_VARIANTS:-}" SCALING_VARIANTS="${SCALING_VARIANTS:-}"

if [ $# -eq 0 ]; then STAGES=(all); else STAGES=("$@"); fi
STAGE="${STAGES[0]}"
if [ -z "${RUN:-}" ]; then
    if [ "$STAGE" = all ]; then
        RUN="$(date +%Y%m%d-%H%M%S)"
    else
        RUN="$(/bin/ls -1 "$ROOT/results/runs" 2>/dev/null | sort | tail -1)"
        [ -n "$RUN" ] || { echo "no runs yet; run ./reproduce.sh first" >&2; exit 1; }
    fi
fi
OUT="$ROOT/results/runs/$RUN"
mkdir -p "$OUT"

log() { printf '\n== %s ==\n' "$*"; }
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }

stage_env() {
    log "environment"
    {
        echo "run: $RUN"
        echo "dataset: $DATASET"
        echo "date: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
        echo "macOS: $(sw_vers -productVersion 2>/dev/null || echo unknown) ($(sw_vers -buildVersion 2>/dev/null || echo unknown))"
        echo "kernel: $(uname -srm)"
        local key
        for key in machdep.cpu.brand_string hw.perflevel0.physicalcpu hw.perflevel1.physicalcpu \
                   hw.memsize hw.pagesize hw.cachelinesize hw.perflevel0.l1dcachesize \
                   hw.perflevel0.l2cachesize; do
            echo "$key: $(sysctl -n "$key" 2>/dev/null || echo unavailable)"
        done
        echo "power: $(pmset -g ps 2>/dev/null | head -1 | sed "s/^Now drawing from //; s/'//g")"
        echo "developer dir: $(xcode-select -p 2>/dev/null || echo unknown)"
        echo "clang: $("$(xcrun --find clang++ 2>/dev/null)" --version 2>/dev/null | head -1)"
        echo "python: $(python3 --version 2>&1)"
        echo "hnswlib commit: $HNSWLIB_COMMIT"
        echo "cycles: $CYCLES"
    } > "$OUT/environment.txt"
    cat "$OUT/environment.txt"
}

stage_fetch() {
    log "fetch hnswlib and $HDF5_NAME"
    if (cd "$ROOT/third_party" && shasum -a 256 -c --quiet hnswlib.sha256 2>/dev/null); then
        echo "hnswlib headers match commit ${HNSWLIB_COMMIT:0:7}"
    else
        local dir="$ROOT/third_party/hnswlib"
        if [ -n "$(/bin/ls -A "$dir" 2>/dev/null)" ]; then
            echo "third_party/hnswlib does not match the pinned headers; move it aside to re-download" >&2
            exit 1
        fi
        mkdir -p "$dir"
        local tarball="$ROOT/third_party/hnswlib-$HNSWLIB_COMMIT.tar.gz"
        curl -fsSL -o "$tarball" "https://codeload.github.com/nmslib/hnswlib/tar.gz/$HNSWLIB_COMMIT"
        tar -xzf "$tarball" -C "$dir" --strip-components=1
        (cd "$ROOT/third_party" && shasum -a 256 -c --quiet hnswlib.sha256)
        echo "$HNSWLIB_COMMIT" > "$dir/PINNED_COMMIT"
    fi
    local hdf5="$RAW/$HDF5_NAME"
    if [ -f "$hdf5" ] && { [ -z "$HDF5_SHA256" ] || [ "$(sha "$hdf5")" = "$HDF5_SHA256" ]; }; then
        echo "$HDF5_NAME is present"
    else
        mkdir -p "$RAW"
        curl -fL --retry 3 -C - -o "$hdf5" "$HDF5_URL"
    fi
    local hash
    hash="$(sha "$hdf5")"
    if [ -n "$HDF5_SHA256" ] && [ "$hash" != "$HDF5_SHA256" ]; then
        echo "$HDF5_NAME hash mismatch" >&2
        exit 1
    fi
    echo "$HDF5_NAME sha256 $hash${HDF5_SHA256:+ matches the pinned hash}" | tee "$OUT/data_source.txt"
}

stage_build() {
    log "build"
    "$BENCH/build_variants.sh"
}

stage_data() {
    log "convert and validate $DATASET"
    python3 -I "$SRC/convert_hdf5.py" "$RAW/$HDF5_NAME" "$DATA"
    cp "$DATA/manifest.json" "$OUT/data_manifest.json"
    "$BUILD/validate_data" "$DATA" "integer=$INTEGER_DATA" | tee "$OUT/data_validation.txt"
}

stage_index() {
    log "index"
    if [ ! -f "$INDEX" ] || [ "${FORCE_INDEX:-0}" = 1 ]; then
        "$BUILD/build_index" "$DATA/train.fbin" "$INDEX" 16 200 100 | tee "$OUT/index_build.txt"
    else
        echo "reusing the existing index; set FORCE_INDEX=1 to rebuild it" | tee "$OUT/index_build.txt"
    fi
    local hash
    hash="$(sha "$INDEX")"
    if [ -z "$INDEX_SHA256" ]; then
        echo "index sha256 $hash (no pinned graph for $DATASET yet)" | tee -a "$OUT/index_build.txt"
    elif [ "$hash" = "$INDEX_SHA256" ]; then
        echo "index sha256 $hash matches the pinned graph" | tee -a "$OUT/index_build.txt"
    else
        echo "warning: index sha256 $hash differs from the pinned graph" | tee -a "$OUT/index_build.txt"
    fi
}

stage_tune() {
    log "recall sweep"
    "$BUILD/base" "index=$INDEX" "data=$DATA" "ef=$EF_SWEEP" rounds=3 warmup=1 variant=base \
        > "$OUT/recall_sweep.jsonl"
    "$BUILD/count" "index=$INDEX" "data=$DATA" "ef=$EF_SWEEP" rounds=1 warmup=0 variant=count \
        > "$OUT/recall_sweep_counts.jsonl"
    python3 -I "$SRC/tune.py" ef "$OUT/recall_sweep.jsonl" "$TARGET_RECALL" "$OUT/target_ef.txt"
    local ef window w
    ef="$(cat "$OUT/target_ef.txt")"

    log "prefetch window, tuned on held-out queries"
    for w in $WINDOWS; do
        "$BUILD/pf_full" "index=$INDEX" "data=$DATA" "ef=$ef" rounds=5 warmup=2 queries=train \
            "window=$w" "variant=pf_w$w"
    done > "$OUT/window_tuning.jsonl"
    python3 -I "$SRC/tune.py" window "$OUT/window_tuning.jsonl" "$OUT/best_window.txt"
    window="$(cat "$OUT/best_window.txt")"

    log "PGO builds, trained on held-out queries"
    "$BENCH/build_variants.sh" pgo "$ef" "$window"

    [ "$INTEGER_DATA" = 1 ] || return 0
    log "prefetch window for uint8 vectors, tuned on held-out queries"
    for w in $WINDOWS_U8; do
        "$BUILD/full_v2_pgo" "index=$INDEX" "data=$DATA" "ef=$ef" rounds=5 warmup=2 queries=train \
            layout=split order=rcm vectors=u8 "window=$w" "variant=u8_w$w"
    done > "$OUT/window_tuning_u8.jsonl"
    python3 -I "$SRC/tune.py" window "$OUT/window_tuning_u8.jsonl" "$OUT/best_window_u8.txt"
}

stage_matrix() {
    log "measurement matrix, $CYCLES cycles"
    local window_u8
    window_u8="$(cat "$OUT/best_window_u8.txt" 2>/dev/null || cat "$OUT/best_window.txt")"
    python3 -I "$SRC/run_matrix.py" "$ROOT" "$OUT" "$(cat "$OUT/target_ef.txt")" "$CYCLES" \
        "$(cat "$OUT/best_window.txt")" "$window_u8" | tee "$OUT/matrix_run.log"
    python3 -I "$SRC/paired_effects.py" "$OUT/matrix_raw.jsonl" "$OUT/paired_effects.csv"
}

stage_scaling() {
    log "multi-thread scaling"
    python3 -I "$SRC/run_scaling.py" "$ROOT" "$OUT" "$(cat "$OUT/target_ef.txt")" \
        "$(cat "$OUT/best_window.txt")" | tee "$OUT/scaling_run.log"
}

stage_verify() {
    log "formal verification"
    local configs="base:aligned:none:float split:split:none:float base:packed:bfs:float"
    configs="$configs base:packed:rcm:float full_v2_pgo:split:rcm:float"
    if [ "$INTEGER_DATA" = 1 ]; then
        python3 -I "$ROOT/verify/kernels.py" | tee "$OUT/verify_kernels.txt"
        "$BUILD/fma_exhaustive" | tee "$OUT/verify_fma_hardware.txt"
        configs="$configs full_v2_pgo:split:rcm:u8"
    else
        echo "  Kernel exactness lemmas apply only to integer data, so they are skipped for $DATASET." \
            | tee "$OUT/verify_kernels.txt"
    fi
    python3 -I "$ROOT/verify/search.py" | tee "$OUT/verify_search.txt"

    log "checking that each index rewrite implements the proved relabeling"
    local ef config binary layout order vectors
    ef="$(cat "$OUT/target_ef.txt" 2>/dev/null || echo 52)"
    for config in $configs; do
        # Split binary:layout:order:vectors.
        binary="${config%%:*}"
        config="${config#*:}"
        layout="${config%%:*}"
        config="${config#*:}"
        order="${config%%:*}"
        vectors="${config#*:}"
        "$BUILD/$binary" "index=$INDEX" "data=$DATA" "ef=$ef" rounds=1 warmup=0 \
            "layout=$layout" "order=$order" "vectors=$vectors" validate=1 \
            "variant=validate_${binary}_${layout}_${order}_${vectors}"
    done | tee "$OUT/verify_rewrite.jsonl"
    if "$BUILD/base" "index=$INDEX" "data=$DATA" "ef=$ef" rounds=1 warmup=0 order=rcm validate=1 \
            corrupt_for_test=1 variant=validate_corrupted > /dev/null 2> "$OUT/verify_rewrite_control.txt"; then
        echo "control failed: the validator accepted a corrupted neighbor list" >&2
        exit 1
    fi
    echo "  Control: validator rejects a reordered neighbor list: $(cat "$OUT/verify_rewrite_control.txt")" \
        | tee -a "$OUT/verify_rewrite_control.txt"
}

stage_bandwidth() {
    log "memory bandwidth and per-query traffic"
    "$BUILD/membw" | tee "$OUT/membw.jsonl"
    "$BUILD/count_hops" "index=$INDEX" "data=$DATA" "ef=$(cat "$OUT/target_ef.txt")" rounds=1 \
        warmup=0 variant=count_hops > "$OUT/traffic_counts.jsonl"
    python3 -I "$SRC/analyze_scaling.py" "$OUT" | tee "$OUT/scaling_analysis.txt"
}

record_counters() {
    local binary="$1" prefix="$2"
    shift 2
    rm -rf "$prefix.trace"
    xctrace record --template 'CPU Counters' --output "$prefix.trace" --no-prompt --launch -- \
        "$BUILD/$binary" "index=$INDEX" "data=$DATA" "$@" "variant=${binary}_counters" \
        > "$prefix.log" 2>&1 || return 1
    xctrace export --input "$prefix.trace" \
        --xpath '/trace-toc/run[@number="1"]/data/table[@schema="MetricAggregationForProcess"]' \
        2>/dev/null | gzip -c > "$prefix.xml.gz" || return 1
    [ "${KEEP_TRACES:-0}" = 1 ] || rm -rf "$prefix.trace"
}

stage_counters() {
    log "hardware counters (Instruments)"
    local traces="$OUT/traces" ef window
    ef="$(cat "$OUT/target_ef.txt")"
    window="$(cat "$OUT/best_window.txt")"
    mkdir -p "$traces"
    if ! record_counters base "$traces/base" "ef=$ef" rounds=6 warmup=1 ||
       ! record_counters full_pgo "$traces/full" "ef=$ef" rounds=16 warmup=1 layout=split \
            order=rcm "window=$window" ||
       ! record_counters full_v2_pgo "$traces/full_v2" "ef=$ef" rounds=16 warmup=1 layout=split \
            order=rcm "window=$window"; then
        echo "warning: Instruments could not record here; run './reproduce.sh counters' from Terminal" >&2
        return 0
    fi
    python3 -I "$SRC/parse_counters.py" "$OUT/cpu_bottlenecks.csv" \
        "baseline=base=$traces/base.xml.gz" "full_stack=full_pgo=$traces/full.xml.gz" \
        "full_stack_v2=full_v2_pgo=$traces/full_v2.xml.gz"
}

stage_report() {
    log "report"
    python3 -I "$SRC/report.py" "$OUT" "$INDEX_SHA256"
}

timed() {
    local started
    started="$(date +%s)"
    "stage_$1"
    echo "$1: $(( $(date +%s) - started )) s" >> "$OUT/timing.txt"
}

run_stage() {
    case "$1" in
        env | fetch | build | data | index | tune | matrix | scaling | bandwidth | verify | counters)
            timed "$1"
            ;;
        report)
            stage_report
            ;;
        *)
            echo "unknown stage: $1" >&2
            exit 2
            ;;
    esac
}

if [ "$STAGE" = all ]; then
    rm -f "$OUT/timing.txt"
    for stage in $ALL_STAGES report; do
        run_stage "$stage"
    done
else
    for stage in "${STAGES[@]}"; do
        run_stage "$stage"
    done
fi
echo "results: results/runs/$RUN"
