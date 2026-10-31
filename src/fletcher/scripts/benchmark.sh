#!/bin/bash
# Fletcher TTI benchmark: sweeps backends x block sizes x reps into a CSV.
#
# Usage:
#   ./scripts/benchmark.sh [--size N] [--reps 5] [--machine auto] [--build]
#                        [--tmax 0.3] [--out logs/bench.csv] [--timeout 300]
#                        [--budget 0]
#                        [--backends "CUDA HIP"]        # only these backends
#                        [--blocks "32 8;32 16;64 8"]   # block_x block_y, ; separated
#   -> to run only what is missing, filter by backend/block. Each run writes a
#      new CSV.
#
# tmax=0.3 (300 steps) is calibrated for stable measurements. --budget 0
# (default) means no time limit; --budget S aborts after S seconds.
#
# Output CSV:
#   machine,backend,nx,block_x,block_y,st,rep,t_loop_total,t_propagate,gsamples_per_s
#
# Machine and container:
#   poti1 / tupi[1-5] -> binaries/nvidia_x86 / x86_cuda_portability.sif (--nv)
#   grace1            -> binaries/nvidia_arm / arm_cuda_portability.sif (--nv)
#   sirius / lunaris  -> binaries/hip_amd    / x86_hip_portability.sif  (--rocm)
#
# Default sizes (NX=NY=NZ) calibrated to fit in VRAM:
#   poti1 504 | tupi 640 | grace1 760 | sirius/lunaris 600
# Override with --size.

set -u
set -o pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# --- Defaults ---
SIZE=""
REPS=5
MACHINE="auto"
DO_BUILD=0
TMAX="0.3"
OUT_CSV=""
TIMEOUT_S=300
BUDGET_S=0          # 0 = no limit
ONLY_BACKENDS=""    # e.g. "CUDA HIP" (empty = all)
BLOCKS_OVR=""       # e.g. "32 8;64 8" (empty = BLOCKS below)

# --- Problem parameters ---
TYPE=TTI
ABSORB=16
DX=12.5
DY=12.5
DZ=12.5
DT=0.001
WRITE_DATA=0

# --- Parse args ---
while [[ $# -gt 0 ]]; do
    case "$1" in
        --size)     SIZE="$2"; shift 2 ;;
        --reps)     REPS="$2"; shift 2 ;;
        --machine)  MACHINE="$2"; shift 2 ;;
        --build)    DO_BUILD=1; shift ;;
        --tmax)     TMAX="$2"; shift 2 ;;
        --out)      OUT_CSV="$2"; shift 2 ;;
        --timeout)  TIMEOUT_S="$2"; shift 2 ;;
        --budget)   BUDGET_S="$2"; shift 2 ;;
        --backends) ONLY_BACKENDS="$2"; shift 2 ;;
        --blocks)   BLOCKS_OVR="$2"; shift 2 ;;
        -h|--help)
            sed -n '2,17p' "$0"; exit 0 ;;
        *) echo "Unknown argument: $1"; exit 1 ;;
    esac
done

# --- Machine detection ---
detect_machine() {
    local h
    h=$(hostname -s 2>/dev/null || hostname)
    case "$h" in
        grace1*|grace)         echo "grace1"  ;;
        poti1*|poti)           echo "poti1"   ;;
        tupi*)                 echo "$h"      ;;   # tupi1..5 are identical (4090)
        sirius*|siri)          echo "sirius"  ;;
        lunaris*|luna)         echo "lunaris" ;;
        *)
            # fallback: detect by GPU
            if command -v rocminfo >/dev/null 2>&1 && rocminfo 2>/dev/null | grep -q gfx; then
                echo "sirius"
            elif command -v nvidia-smi >/dev/null 2>&1; then
                local arch
                arch=$(uname -m)
                if [[ "$arch" == "aarch64" || "$arch" == "arm64" ]]; then
                    echo "grace1"
                else
                    echo "poti1"
                fi
            else
                echo "unknown"
            fi
            ;;
    esac
}

if [[ "$MACHINE" == "auto" ]]; then
    MACHINE=$(detect_machine)
fi

# Default sizes calibrated to fit in each machine's VRAM
declare -A SIZE_DEFAULT=( [poti1]=504 [grace1]=760 [sirius]=600 [lunaris]=600 \
                          [tupi1]=640 [tupi2]=640 [tupi3]=640 [tupi4]=640 [tupi5]=640 )

case "$MACHINE" in
    poti1|tupi*)
        # tupi is x86+NVIDIA like poti (RTX 4090): same container and binaries
        BIN_DIR="$PROJECT_ROOT/binaries/nvidia_x86"
        SIF="$HOME/singularity/x86_cuda_portability.sif"
        SING_FLAGS="--nv"
        COMPILE_SH="$PROJECT_ROOT/scripts/compile_x86_cuda.sh"
        ;;
    grace1)
        BIN_DIR="$PROJECT_ROOT/binaries/nvidia_arm"
        SIF="$HOME/singularity/arm_cuda_portability.sif"
        SING_FLAGS="--nv"
        COMPILE_SH="$PROJECT_ROOT/scripts/compile_arm_cuda.sh"
        ;;
    sirius|lunaris)
        BIN_DIR="$PROJECT_ROOT/binaries/hip_amd"
        SIF="$HOME/singularity/x86_hip_portability.sif"
        SING_FLAGS="--rocm"
        COMPILE_SH="$PROJECT_ROOT/scripts/compile_x86_hip.sh"
        ;;
    *)
        echo "Unrecognized machine: $MACHINE (use poti1 | tupi[1-5] | grace1 | sirius | lunaris)"
        exit 1
        ;;
esac

if [[ -z "$SIZE" ]]; then
    SIZE="${SIZE_DEFAULT[$MACHINE]:-}"
    # every tupiN (1..n) shares the same default
    [[ -z "$SIZE" && "$MACHINE" == tupi* ]] && SIZE=640
    if [[ -z "$SIZE" ]]; then
        echo "Error: --size NX is required, no default for $MACHINE."
        exit 1
    fi
    echo "(--size not given, using the $MACHINE default: $SIZE)"
fi

if [[ ! -f "$SIF" ]]; then
    echo "Error: Singularity image not found: $SIF"
    exit 1
fi

SING="singularity exec ${SING_FLAGS} --bind ${PROJECT_ROOT}:${PROJECT_ROOT} ${SIF}"

# --- Optional build ---
if [[ "$DO_BUILD" -eq 1 ]]; then
    echo ">>> Building for $MACHINE via $COMPILE_SH"
    bash "$COMPILE_SH"
fi

if [[ ! -d "$BIN_DIR" ]] || [[ -z "$(ls -A "$BIN_DIR" 2>/dev/null)" ]]; then
    echo "Error: $BIN_DIR is empty. Run with --build."
    exit 1
fi

# --- Output CSV ---
if [[ -z "$OUT_CSV" ]]; then
    # Default under $HOME to survive a timeout or loss of access to the compute node
    # (the CSV is written line by line, so partial results survive each rep).
    OUT_CSV="$HOME/bench_${MACHINE}_$(date +%Y%m%d_%H%M%S).csv"
fi

echo "machine,backend,nx,block_x,block_y,st,rep,t_loop_total,t_propagate,gsamples_per_s" > "$OUT_CSV"

# --- Blocks swept (block_x block_y) ---
BLOCKS=("32 8" "32 16" "64 8" "16 16")
[[ -n "$BLOCKS_OVR" ]] && IFS=';' read -ra BLOCKS <<< "$BLOCKS_OVR"

# st = ceil(TMAX / DT)
ST=$(awk -v t="$TMAX" -v d="$DT" 'BEGIN{ printf "%d", (t/d) + 0.999999 }')

START_TS=$(date +%s)
echo "=========================================================="
echo "  Machine         : $MACHINE"
echo "  Binaries        : $BIN_DIR"
echo "  Container       : $SIF"
echo "  Grid            : ${SIZE}^3 (absorb=$ABSORB, dt=$DT, tmax=$TMAX => $ST steps)"
echo "  Reps            : $REPS"
echo "  Timeout/run     : ${TIMEOUT_S}s"
echo "  Budget total    : $( [[ "$BUDGET_S" -gt 0 ]] && echo "${BUDGET_S}s" || echo "unlimited" )"
echo "  Blocks          : ${BLOCKS[*]}"
echo "  CSV             : $OUT_CSV"
echo "=========================================================="

TOTAL_OK=0
TOTAL_FAIL=0

# Extracts the backend from a fletcher_<NAME> binary ("_NVIDIA" marks HIP-on-NVIDIA)
backend_of() {
    basename "$1" | sed -E 's/^fletcher_//; s/_NVIDIA$//'
}

run_one() {
    local binary="$1" backend="$2" rep="$3" bx="$4" by="$5"
    local logf
    logf=$(mktemp -t fletcher_run.XXXXXX)

    # timeout protects the overall budget against a hang; the 1 is BLOCK_Z,
    # kept in the argument layout but unused
    if timeout "${TIMEOUT_S}" $SING "$binary" "$TYPE" \
        "$SIZE" "$SIZE" "$SIZE" "$ABSORB" \
        "$DX" "$DY" "$DZ" "$DT" "$TMAX" \
        "$bx" "$by" 1 "$WRITE_DATA" >"$logf" 2>&1
    then
        # extract the line after the CSV header printed by the binary
        local data_line
        data_line=$(awk '/^backend,nx,ny,nz/{getline; print; exit}' "$logf")
        if [[ -z "$data_line" ]]; then
            echo "    [rep $rep] FAILED: no CSV found in the output (see $logf)"
            TOTAL_FAIL=$((TOTAL_FAIL+1))
            return 1
        fi
        # data_line = BACKEND,nx,ny,nz,dt,st,t_loop_total,t_propagate,GSamples
        local t_loop t_prop gs
        t_loop=$(echo "$data_line" | cut -d, -f7)
        t_prop=$(echo "$data_line" | cut -d, -f8)
        gs=$(echo    "$data_line" | cut -d, -f9)

        echo "$MACHINE,$backend,$SIZE,$bx,$by,$ST,$rep,$t_loop,$t_prop,$gs" >> "$OUT_CSV"
        printf "    [rep %d] OK   t_prop=%ss  GS/s=%s\n" "$rep" "$t_prop" "$gs"
        TOTAL_OK=$((TOTAL_OK+1))
        rm -f "$logf"
        return 0
    else
        local rc=$?
        echo "    [rep $rep] FAILED (rc=$rc, possibly OOM or timeout) -- log kept at $logf"
        TOTAL_FAIL=$((TOTAL_FAIL+1))
        return 1
    fi
}

# --- Main loop ---
for BINARY in "$BIN_DIR"/fletcher_*; do
    [[ -x "$BINARY" ]] || continue
    BACKEND=$(backend_of "$BINARY")

    # backend filter (--backends "CUDA HIP")
    if [[ -n "$ONLY_BACKENDS" && " $ONLY_BACKENDS " != *" $BACKEND "* ]]; then
        continue
    fi

    for blk in "${BLOCKS[@]}"; do
        read -r bx by _ <<< "$blk"
        echo ""
        echo ">>> $BACKEND / block=${bx}x${by}"

        for r in $(seq 1 "$REPS"); do
            if ! run_one "$BINARY" "$BACKEND" "$r" "$bx" "$by"; then
                # if the first rep already fails, repeating the combo is pointless
                if [[ "$r" -eq 1 ]]; then
                    echo "    Aborting combo after the first failure (invalid launch or OOM)"
                    break
                fi
            fi
        done

        # check the time budget (0 = unlimited)
        ELAPSED=$(( $(date +%s) - START_TS ))
        if [[ "$BUDGET_S" -gt 0 && "$ELAPSED" -gt "$BUDGET_S" ]]; then
            echo "!!! Budget exceeded (${ELAPSED}s > ${BUDGET_S}s) -- stopping"
            break 2
        fi
    done
done

END_TS=$(date +%s)
echo ""
echo "=========================================================="
echo "  OK=$TOTAL_OK  FAIL=$TOTAL_FAIL   time=$((END_TS-START_TS))s"
echo "  CSV: $OUT_CSV"
echo "=========================================================="
