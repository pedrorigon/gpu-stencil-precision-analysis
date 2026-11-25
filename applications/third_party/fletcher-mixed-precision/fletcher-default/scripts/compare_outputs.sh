#!/bin/bash
# Compares the .rsf@ output of every backend against CUDA using md5sum.
# Usage: ./compare_outputs.sh [output_directory]

OUTPUT_DIR=${1:-.}

CUDA_REF=$(find "$OUTPUT_DIR" -maxdepth 1 \( -name "*_CUDA_*.rsf@" -o -name "*_CUDA.rsf@" \) 2>/dev/null | sort | head -1)

if [ -z "$CUDA_REF" ]; then
    echo "Error: CUDA reference file not found in '$OUTPUT_DIR'"
    exit 1
fi

REF_MD5=$(md5sum "$CUDA_REF" | cut -d' ' -f1)

echo "Reference : $(basename "$CUDA_REF")"
echo "MD5       : $REF_MD5"
echo "=========================================================="

PASS=0
FAIL=0

for OUTPUT_FILE in "$OUTPUT_DIR"/*.rsf@; do
    [ -f "$OUTPUT_FILE" ] || continue
    [ "$OUTPUT_FILE" = "$CUDA_REF" ] && continue

    CMP_MD5=$(md5sum "$OUTPUT_FILE" | cut -d' ' -f1)

    if [ "$REF_MD5" = "$CMP_MD5" ]; then
        echo "OK   $(basename "$OUTPUT_FILE")"
        PASS=$((PASS + 1))
    else
        echo "DIFF $(basename "$OUTPUT_FILE")  [$CMP_MD5]"
        FAIL=$((FAIL + 1))
    fi
done

echo "=========================================================="
echo "Result: $PASS OK | $FAIL DIFF"
[ $FAIL -eq 0 ] && exit 0 || exit 1
