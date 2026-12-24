#!/bin/sh
# Builds the programs convert.py uses, into $OUT (default build/tools at the top of the repository). Run once, on Linux.
#   usage: sh analyzer/tools/build_tools.sh
#   apt-get install libabsl-dev libmarisa-dev libicu-dev
# dump_dict reads Mecari's dictionary (marisa tries + gloop's ShrunkArray); gen_unicode writes ICU's properties.
# dump_trie prints the salient context tokens (a marisa trie in the feature extractor config).
set -e
cd "$(dirname "$0")"
OUT=${OUT:-../../build/tools}
mkdir -p "$OUT"
GLOOP=${GLOOP:-$OUT/gloop}
GLOOP_COMMIT=c4740cbd3e55be3d75f62cc0939ce0ceaf07b43c # the sed below is written for this version
[ -d "$GLOOP" ] || git clone -q --filter=blob:none https://github.com/abseil/gloop "$GLOOP"
git -C "$GLOOP" checkout -q "$GLOOP_COMMIT"
# gloop wants Clang 22 and libc++; its ShrunkArray only needs a few helpers, which stub/mini.h provides.
sed -e 's|#include "gloop/base/port.h"|#include "mini.h"|; s|#include "gloop/util/bits/bits.h"||;' \
    -e 's|#include "gloop/util/endian/endian.h"||; s|#include "gloop/enforce_gloop_support.h"||;' \
    -e 's|absl::down_cast<|static_cast<|g' "$GLOOP/gloop/util/coding/shrunk-array.cc" > "$OUT/sa.cc"
g++ -std=c++20 -O2 -fno-exceptions -Istub -I"$GLOOP" -c "$OUT/sa.cc" -o "$OUT/sa.o"
g++ -std=c++20 -O2 -fno-exceptions -Istub -I"$GLOOP" dump_dict.cc "$OUT/sa.o" -lmarisa -labsl_raw_hash_set \
    -labsl_hash -labsl_city -labsl_low_level_hash -labsl_raw_logging_internal -o "$OUT/dump_dict"
g++ -O2 gen_unicode.cc -licuuc -o "$OUT/gen_unicode"
g++ -O2 dump_trie.cc -lmarisa -o "$OUT/dump_trie"
