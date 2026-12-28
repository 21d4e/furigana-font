#!/bin/sh
# The Wasm font with the tiny Transformer in place of Mecari: wasm/ of the claude/gsub-rules tree, unchanged, with engine/ as its "analyzer".
# usage: TREE=path/to/that/tree sh build_wasm.sh model.bin out.ttf        (WORK: a folder for the build)
set -e
HERE=$(cd "$(dirname "$0")" && pwd); TREE=${TREE:?}; WORK=${WORK:-/dev/shm/wasm-tiny}
mkdir -p "$WORK/wasm"
rm -rf "$WORK/analyzer"; cp -r "$HERE/engine" "$WORK/analyzer"; cp -r "$TREE/wasm/src" "$TREE/wasm/Cargo.toml" "$TREE/wasm/Cargo.lock" "$WORK/wasm/"
(cd "$WORK/wasm" && RUSTFLAGS="-C link-arg=--initial-memory=33554432 -C link-arg=--max-memory=33554432" CARGO_TARGET_DIR="$WORK/target" \
  cargo build -q --release --target wasm32-unknown-unknown)
cp "$WORK/target/wasm32-unknown-unknown/release/mecari_hb.wasm" "${2%.ttf}.wasm"
"$TREE/.venv/bin/python" "$TREE/wasm/make_font.py" "$TREE/build/SawarabiMincho-Regular.ttf" "${2%.ttf}.wasm" "$1" "$2"
