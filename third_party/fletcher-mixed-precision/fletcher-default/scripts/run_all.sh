#!/bin/bash
# Runs every binary found under binaries/<subdir>/
# Usage: ./run_all.sh [block_x] [block_y] [write_data]

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# --- Simulation parameters ---
TYPE=TTI
NX=244
NY=244
NZ=244
ABSORB=16
DX=12.5
DY=12.5
DZ=12.5
DT=0.001
TMAX=0.5

# --- User-supplied parameters ---
BLOCK_X=${1:-32}
BLOCK_Y=${2:-8}
WRITE_DATA=${3:-0}

# --- Binary discovery ---
BIN_PARENT="${PROJECT_ROOT}/binaries"
BIN_DIR=$(find "$BIN_PARENT" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | head -1)

if [ -z "$BIN_DIR" ]; then
    echo "Error: no subdirectory found under $BIN_PARENT"
    exit 1
fi

# --- Subdirectory to Singularity image mapping ---
BIN_SUBDIR=$(basename "$BIN_DIR")
case "$BIN_SUBDIR" in
    nvidia_x86)  SIF="${HOME}/singularity/x86_cuda_portability.sif"  ;;
    hip_amd)     SIF="${HOME}/singularity/x86_hip_portability.sif"   ;;
    nvidia_arm)  SIF="${HOME}/singularity/arm_cuda_portability.sif"  ;;
    *) echo "Warning: subdirectory '$BIN_SUBDIR' has no Singularity image mapped. Running without a container."; SIF="" ;;
esac

if [ -n "$SIF" ]; then
    if [ ! -f "$SIF" ]; then
        echo "Error: Singularity image not found: $SIF"
        exit 1
    fi
    SING="singularity exec --nv --bind ${PROJECT_ROOT}:${PROJECT_ROOT} ${SIF}"
else
    SING=""
fi

echo "=========================================================="
echo "  Binary directory  : $BIN_DIR"
echo "  Singularity image : ${SIF:-"(none)"}"
echo "  Block size        : ${BLOCK_X}x${BLOCK_Y}"
echo "  Write to disk     : $WRITE_DATA"
echo "=========================================================="

PASS=0
FAIL=0

for BINARY in "$BIN_DIR"/fletcher_*; do
    [ -x "$BINARY" ] || continue

    BACKEND=$(basename "$BINARY" | sed 's/^fletcher_//')

    if [ "$WRITE_DATA" -eq 1 ]; then
        OUTPUT_PREFIX="${TYPE}_${BACKEND}_bx${BLOCK_X}_by${BLOCK_Y}"
    else
        OUTPUT_PREFIX="$TYPE"
    fi

    echo ""
    echo ">>> Running backend: $BACKEND"
    echo "    Output prefix : $OUTPUT_PREFIX"

    $SING "$BINARY" "$OUTPUT_PREFIX" \
        $NX $NY $NZ $ABSORB \
        $DX $DY $DZ $DT $TMAX \
        $BLOCK_X $BLOCK_Y 1 \
        $WRITE_DATA

    STATUS=$?
    if [ $STATUS -eq 0 ]; then
        echo "    OK"
        PASS=$((PASS + 1))
    else
        echo "    FAILED with exit code $STATUS"
        FAIL=$((FAIL + 1))
    fi
done

echo ""
echo "=========================================================="
echo "Result: $PASS OK | $FAIL FAILED"
[ $FAIL -eq 0 ] && exit 0 || exit 1
