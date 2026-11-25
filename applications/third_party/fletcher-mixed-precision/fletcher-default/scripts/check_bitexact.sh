#!/bin/bash
# Checks that fletcher-default reproduces fletcher-baseline kernel_type 11 bit
# for bit: runs both binaries with write_data=1 on the same problem and block
# sizes, and compares the md5 of their .rsf@ wave field dumps.
#
# Usage:
#   ./scripts/check_bitexact.sh BASELINE_BINARY DEFAULT_BINARY
#                               [--size 96] [--tmax 0.05]
#                               [--blocks "32 8;32 16;64 8;16 16"]
#                               [--runner "singularity exec --nv image.sif"]
#
# Only the Fp32 precision policy is expected to pass; reduced-precision runs
# are compared with compare_fp.py instead.

set -u
set -o pipefail

if [[ $# -lt 2 ]]; then
    sed -n '2,13p' "$0"
    exit 1
fi

BASE_BIN="$1"
DEF_BIN="$2"
shift 2

SIZE=96
TMAX=0.05
BLOCKS_STR="32 8;32 16;64 8;16 16"
RUNNER=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --size)    SIZE="$2"; shift 2 ;;
        --tmax)    TMAX="$2"; shift 2 ;;
        --blocks)  BLOCKS_STR="$2"; shift 2 ;;
        --runner)  RUNNER="$2"; shift 2 ;;
        -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
        *) echo "Unknown argument: $1"; exit 1 ;;
    esac
done

for bin in "$BASE_BIN" "$DEF_BIN"; do
    [[ -x "$bin" ]] || { echo "Error: $bin is not an executable"; exit 1; }
done
BASE_BIN="$(cd "$(dirname "$BASE_BIN")" && pwd)/$(basename "$BASE_BIN")"
DEF_BIN="$(cd "$(dirname "$DEF_BIN")" && pwd)/$(basename "$DEF_BIN")"

WORKDIR=$(mktemp -d -t fletcher_bitexact.XXXXXX)
cd "$WORKDIR" || exit 1

IFS=';' read -ra BLOCKS <<< "$BLOCKS_STR"
PROBLEM=("$SIZE" "$SIZE" "$SIZE" 16 12.5 12.5 12.5 0.001 "$TMAX")

# Prints the md5 of one run's wave field dump, or FAILED. The dump is deleted
# right away: a single run writes tens of MB.
dump_md5() {   # prefix binary block_x block_y [kernel_type]
    local prefix="$1" bin="$2" bx="$3" by="$4"
    shift 4
    # The "1 1" are BLOCK_Z (unused by this kernel) and WRITE_DATA.
    if $RUNNER "$bin" "$prefix" "${PROBLEM[@]}" "$bx" "$by" 1 1 "$@" > "${prefix}.log" 2>&1 \
       && [[ -s "${prefix}.rsf@" ]]; then
        md5sum "${prefix}.rsf@" | cut -d' ' -f1
    else
        echo "FAILED"
    fi
    rm -f "${prefix}.rsf" "${prefix}.rsf@"
}

echo "baseline : $BASE_BIN (kernel_type 11)"
echo "default  : $DEF_BIN"
echo "problem  : ${SIZE}^3, tmax=$TMAX"
echo

fail=0
printf "%-8s %-34s %-34s %s\n" "block" "baseline md5" "default md5" "result"
for blk in "${BLOCKS[@]}"; do
    read -r bx by _ <<< "$blk"
    tag="${bx}x${by}"
    ref=$(dump_md5 "baseline_${tag}" "$BASE_BIN" "$bx" "$by" 11)
    cand=$(dump_md5 "default_${tag}" "$DEF_BIN" "$bx" "$by")
    if [[ "$ref" == FAILED || "$cand" == FAILED ]]; then
        result="RUN FAILED"; fail=1
    elif [[ "$ref" == "$cand" ]]; then
        result="IDENTICAL"
    else
        result="DIFFERS"; fail=1
    fi
    printf "%-8s %-34s %-34s %s\n" "$tag" "$ref" "$cand" "$result"
done

echo
if [[ $fail -eq 0 ]]; then
    echo "PASS: every block size is bit-identical to fletcher-baseline kernel_type 11"
    rm -rf "$WORKDIR"
else
    echo "FAIL: see the logs in $WORKDIR"
fi
exit $fail
