#!/bin/sh
# Runs the port (Mecari itself) and the Rust engine on every test set and leaves what check.py reads in WORKDIR.
# usage, from prototype/:  sh feasibility/wasm/mecari-rs/eval/run_all.sh SETS_DIR WORKDIR
#   SETS_DIR  what make_sets.py wrote
#   TOOLS     where build_runtime.sh put run, meter and shape_json (default: $HOME/mecari-runtime/bin)
# Needs, from README.md's 作り方 and docs 2e: build/mecari-rs.bin, build/mecari-rs.ttf, the hb crate's Wasm,
# mecari-cli, and the port's build/mecari-run.wasm, build/mecari_readings.store.xz, build/mecari_pron_aligner.bin
# and build/mecari.ttf.
set -e
SETS=$1
W=$2
TOOLS=${TOOLS:-$HOME/mecari-runtime/bin}
HERE=feasibility/wasm/mecari-rs
WASM=$HERE/hb/target/wasm32-unknown-unknown/release/mecari_hb.wasm
CLI=$HERE/target/release/mecari-cli
mkdir -p "$W/gold" "$W/rs" "$W/port-shaped" "$W/rs-shaped" "$W/rs-spans"
cp build/mecari.ttf "$W/port.ttf"
cp build/mecari-rs.ttf "$W/rs.ttf"
for f in "$SETS"/*.txt; do
  s=$(basename "$f" .txt)
  echo "$s" >&2
  # The port's answer is the same every time: keep it once it is there (it takes the longest).
  [ -s "$W/gold/$s.jsonl" ] || TOKENS=1 "$TOOLS/run" build/mecari-run.wasm build/mecari_readings.store.xz \
    build/mecari_pron_aligner.bin "$f" 2>/dev/null > "$W/gold/$s.jsonl"
  [ -s "$W/port-shaped/$s.jsonl" ] || "$TOOLS/shape_json" build/mecari.ttf "$f" 4 2>/dev/null > "$W/port-shaped/$s.jsonl"
  "$CLI" build/mecari-rs.bin "$f" 2>/dev/null > "$W/rs/$s.jsonl"
  "$TOOLS/shape_json" build/mecari-rs.ttf "$f" 4 2>/dev/null > "$W/rs-shaped/$s.jsonl"
  # The meter's last line on stderr: instructions and time per character after the first call.
  "$TOOLS/meter" "$WASM" build/mecari-rs.bin "$f" 2> "$W/rs-spans/$s.err" > "$W/rs-spans/$s.jsonl"
  tail -1 "$W/rs-spans/$s.err" >&2
done
