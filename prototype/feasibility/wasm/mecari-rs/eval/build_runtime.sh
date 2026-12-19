#!/bin/sh
# Builds what the checks run the fonts with, into $PREFIX (default $HOME/mecari-runtime):
#   lib/libiwasm.so   wasm-micro-runtime 2.4.3 with instruction metering (HarfBuzz's Wasm shaper runs on it)
#   lib/libiwasm.a    the same, changed by one line so that a call's instruction count can be read back
#   lib/libharfbuzz.so HarfBuzz with the Wasm shaper (-Dwasm=enabled)
#   bin/shape_json    shapes each line with a font's Wasm shaper (../../mecari/shape_json.c)
#   bin/run           runs the port (Mecari itself, docs 2e) without HarfBuzz (../../mecari/run.c)
#   bin/meter         runs the Rust font's Wasm without HarfBuzz and counts its instructions (../tools/meter.c)
# usage, from this directory:  sh build_runtime.sh
# Needs git, cmake, ninja, meson, a C/C++ compiler and python3. Linux; tried on Ubuntu 24.04.
# The versions are the ones the numbers in docs 2f-2q were measured with.
set -e
PREFIX=${PREFIX:-$HOME/mecari-runtime}
SRC=${SRC:-$PREFIX/src}
WAMR_COMMIT=a1153ed126ab20070c233e9c5f594d818ee7f0e9
HB_COMMIT=55bf903bbe1ef1410afbb4e7eae613689ac165be
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$PREFIX/bin" "$PREFIX/lib" "$SRC"

fetch() { # url dir commit
  [ -d "$2/.git" ] || git clone -q --filter=blob:none "$1" "$2"
  git -C "$2" checkout -q "$3"
}

# wasm-micro-runtime, as HarfBuzz uses it
fetch https://github.com/bytecodealliance/wasm-micro-runtime "$SRC/wamr" $WAMR_COMMIT
cmake -S "$SRC/wamr" -B "$SRC/wamr/build" -G Ninja -DBUILD_SHARED_LIBS=ON -DWAMR_BUILD_INSTRUCTION_METERING=1 \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" > /dev/null
cmake --build "$SRC/wamr/build" > /dev/null
cmake --install "$SRC/wamr/build" > /dev/null

# The counting copy: the interpreter keeps the instructions left in a local; write them back to the exec env when
# a call returns to native code, so that limit - left is what the call ran (run.c and meter.c read it).
rm -rf "$SRC/wamr-count"
mkdir -p "$SRC/wamr-count"
(cd "$SRC/wamr" && git archive HEAD) | tar xf - -C "$SRC/wamr-count"
python3 - "$SRC/wamr-count" <<'EOF'
import sys
for f in ['core/iwasm/interpreter/wasm_interp_fast.c']:  # the default build uses the fast interpreter
    p = sys.argv[1] + '/' + f
    s = open(p).read()
    old = '''        if (!prev_frame->ip)
            /* Called from native. */
            return;'''
    new = '''        if (!prev_frame->ip) {
            /* Called from native. */
#if WASM_ENABLE_INSTRUCTION_METERING != 0
            exec_env->instructions_to_execute = instructions_left; /* for measuring: what is left */
#endif
            return;
        }'''
    if s.count(old) != 1:
        raise SystemExit(f + ': the place to change is not there (another wasm-micro-runtime?)')
    open(p, 'w').write(s.replace(old, new))
EOF
cmake -S "$SRC/wamr-count" -B "$SRC/wamr-count/build" -G Ninja -DWAMR_BUILD_INSTRUCTION_METERING=1 \
  -DCMAKE_BUILD_TYPE=Release > /dev/null
cmake --build "$SRC/wamr-count/build" --target vmlib > /dev/null
cp "$SRC/wamr-count/build/libiwasm.a" "$PREFIX/lib/libiwasm.a"

# HarfBuzz with the Wasm shaper
fetch https://github.com/harfbuzz/harfbuzz "$SRC/harfbuzz" $HB_COMMIT
if [ ! -d "$SRC/harfbuzz/build" ]; then
  (cd "$SRC/harfbuzz" && CPPFLAGS=-I$PREFIX/include LDFLAGS="-L$PREFIX/lib -Wl,-rpath,$PREFIX/lib" \
    meson setup build -Dwasm=enabled -Dtests=disabled -Ddocs=disabled -Dglib=disabled -Dgobject=disabled \
    -Dcairo=disabled -Dfreetype=disabled -Dicu=disabled -Dbuildtype=release > /dev/null)
fi
meson compile -C "$SRC/harfbuzz/build" > /dev/null
HB=$SRC/harfbuzz

# the three programs
M=$HERE/../../mecari
gcc -O2 -I"$HB/src" -I"$HB/build/src" "$M/shape_json.c" -L"$HB/build/src" -lharfbuzz \
  -Wl,-rpath,"$HB/build/src" -Wl,-rpath,"$PREFIX/lib" -o "$PREFIX/bin/shape_json"
gcc -O2 -I"$PREFIX/include" "$M/run.c" "$PREFIX/lib/libiwasm.a" -lm -lpthread -ldl -o "$PREFIX/bin/run"
gcc -O2 -I"$PREFIX/include" "$HERE/../tools/meter.c" "$PREFIX/lib/libiwasm.a" -lm -lpthread -ldl -o "$PREFIX/bin/meter"
echo "built into $PREFIX/bin"
