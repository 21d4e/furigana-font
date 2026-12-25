#!/bin/sh
# Builds the Wasm font: build/furigana-wasm.ttf, from a released Mecari model.
# usage:  sh wasm/build_font.sh [models-YYYYMMDD]     (default: the release in analyzer/model.txt)
# Needs, once, the preparation in wasm/README.md: .venv, build/tools and Rust's wasm32-unknown-unknown.
set -e
cd "$(dirname "$0")/.."
TAG=${1:-$(cat analyzer/model.txt)}
mkdir -p build

BASE=build/SawarabiMincho-Regular.ttf
if [ ! -s $BASE ]; then
  curl -sSfL -o $BASE.part https://raw.githubusercontent.com/google/fonts/main/ofl/sawarabimincho/SawarabiMincho-Regular.ttf
  mv $BASE.part $BASE
fi
MODEL=build/$TAG.bin
if [ ! -s "$MODEL" ]; then # releases before models-20261223 have the .xz only; convert.py reads both
  URL=https://github.com/google/mecari/releases/download/$TAG/mecari_readings.bin
  curl -sfL -o "$MODEL.part" "$URL" || curl -sSfL -o "$MODEL.part" "$URL.xz"
  mv "$MODEL.part" "$MODEL"
fi

.venv/bin/python analyzer/tools/convert.py "$MODEL" "${TOOLS:-build/tools}" build/analyzer-model.bin > /dev/null
(cd wasm && RUSTFLAGS="-C link-arg=--initial-memory=33554432 -C link-arg=--max-memory=33554432" \
  cargo build -q --release --target wasm32-unknown-unknown)
.venv/bin/python wasm/make_font.py $BASE wasm/target/wasm32-unknown-unknown/release/mecari_hb.wasm \
  build/analyzer-model.bin build/furigana-wasm.ttf
