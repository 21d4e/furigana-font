#!/bin/sh
# Puts a released Mecari model into the font and checks everything but the readings themselves, which are the model's:
#   program    Mecari's program has not changed where the engine follows it (check_upstream.py)
#   format     the model has the format the engine knows (tools/convert.py); stops here if not
#   letters    the ruby is whole, over its own characters, and the text is untouched (check_text.py)
#   demo       the engine reads as Mecari itself does with this model (check_demo.py)
# usage, from prototype/:  sh feasibility/wasm/mecari-rs/eval/check_model.sh [models-YYYYMMDD]
#   without a tag: the newest release.   TOOLS  where build_runtime.sh put its programs (default $HOME/mecari-runtime/bin)
#   MECARI_TOOLS  where build_tools.sh put its programs (default /tmp/mecari-tools)
# Writes build/mecari-rs.bin and build/mecari-rs.ttf. Exits with 1 if a check fails, after running the others.
# Needs ../README.md's 作り方 once (.venv with uharfbuzz, the base font, the tools) and build/jpn_sentences.tsv.bz2.
set -e
HERE=feasibility/wasm/mecari-rs
export PY=.venv/bin/python CLI=$HERE/target/release/mecari-cli W=build/check-model
export T=${TOOLS:-$HOME/mecari-runtime/bin} WASM=$HERE/hb/target/wasm32-unknown-unknown/release/mecari_hb.wasm
CLONE=build/mecari-src
[ -d $CLONE ] || git clone -q --filter=blob:none https://github.com/google/mecari $CLONE
git -C $CLONE fetch -q --tags origin
TAG=${1:-$(git -C $CLONE tag -l 'models-*' | sort | tail -1)}
echo "model: $TAG"

bad=0
python3 $HERE/eval/check_upstream.py $CLONE || bad=1

MODEL=build/$TAG.bin
if [ ! -s "$MODEL" ]; then # releases before models-20261223 have the .xz only; convert.py reads both
  URL=https://github.com/google/mecari/releases/download/$TAG/mecari_readings.bin
  curl -sfL -o "$MODEL.part" "$URL" || curl -sSfL -o "$MODEL.part" "$URL.xz"
  mv "$MODEL.part" "$MODEL"
fi
$PY $HERE/tools/convert.py "$MODEL" "${MECARI_TOOLS:-/tmp/mecari-tools}" build/mecari-rs.bin > /dev/null
echo "format: known"
(cd $HERE && cargo build -q --release --features std)
(cd $HERE/hb && RUSTFLAGS="-C link-arg=--initial-memory=33554432 -C link-arg=--max-memory=33554432" \
  cargo build -q --release --target wasm32-unknown-unknown)
$PY $HERE/tools/make_font.py build/SawarabiMincho-Regular.ttf $WASM build/mecari-rs.bin build/mecari-rs.ttf

rm -rf $W
mkdir -p $W/rs $W/rs-shaped $W/rs-spans
$PY $HERE/eval/make_sets.py build/jpn_sentences.tsv.bz2 build/mecari-rs.bin $W/sets > /dev/null
# shellcheck disable=SC2016 # the inner shell expands these
find $W/sets -name '*.txt' | xargs -P 4 -I{} sh -ec 's=$(basename {} .txt)
  $CLI build/mecari-rs.bin {} 2> /dev/null > $W/rs/$s.jsonl
  $T/shape_json build/mecari-rs.ttf {} 4 2> /dev/null > $W/rs-shaped/$s.jsonl
  $T/meter $WASM build/mecari-rs.bin {} 2> $W/rs-spans/$s.err > $W/rs-spans/$s.jsonl'

$PY $HERE/eval/check_text.py build/mecari-rs.ttf $W $W/sets/*.txt || bad=1
$PY $HERE/eval/check_demo.py "$TAG" feasibility/distill/teacher.js $W || bad=1
if [ $bad = 0 ]; then echo "all checks passed"; else echo "CHECKS FAILED: see above"; fi
exit $bad
