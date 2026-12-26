# Wasm font

A font that runs the [analyzer](../analyzer/README.md) in HarfBuzz's Wasm shaper and draws the readings as ruby. The model is inside the font too.
It is a demonstration, not a font for distribution. It needs a [HarfBuzz built with the Wasm shaper](#enabling-the-wasm-shaper-in-harfbuzz); anywhere else, such as in ordinary browsers, it looks like the original font, without ruby.

![Ruby from HarfBuzz's Wasm shaper](images/sample.png)

[How the Wasm font works](../README.md#how-the-wasm-font-works) shows the steps in a diagram.
See [sample-digits.png](images/sample-digits.png) for text with numbers and [sample-dates.png](images/sample-dates.png) for fractions and dates.
The other pictures in `images/` belong to the [record of the experiments](../docs/wasm-experiments.md) (in Japanese); they show earlier versions, some of which put ruby over digits as well.

## Building the font

On Linux, at the top of the repository. Preparation, once:

```bash
uv venv .venv && uv pip install --python .venv/bin/python fonttools uharfbuzz
sudo apt-get install -y libabsl-dev libmarisa-dev libicu-dev
sh analyzer/tools/build_tools.sh
rustup target add wasm32-unknown-unknown
```

Then:

```bash
sh wasm/build_font.sh
```

This makes `build/furigana-wasm.ttf`. The model and the original font (Sawarabi Mincho) are downloaded if they are missing.
The model is fixed to the release named in `analyzer/model.txt`. The URL of the public demo is not used, because what it serves changes without notice.

## Enabling the Wasm shaper in HarfBuzz

HarfBuzz's Wasm shaper is experimental and off by default, so the HarfBuzz in Linux distributions, browsers and `uharfbuzz` does not run this font's program.
There is no setting that turns it on afterwards: HarfBuzz has to be built with `-Dwasm=enabled`, on top of the WebAssembly runtime [wasm-micro-runtime](https://github.com/bytecodealliance/wasm-micro-runtime) (WAMR).
The steps below install both into `build/harfbuzz` and leave the system's HarfBuzz alone. They were tried on Ubuntu 24.04 and take a few minutes.

1. Install what the build needs, and choose where the result goes. Run all steps in the same shell, at the top of the repository.

   ```bash
   sudo apt-get install -y git cmake ninja-build meson g++ pkg-config libglib2.0-dev libcairo2-dev libfreetype-dev
   PREFIX=$PWD/build/harfbuzz
   ```

2. Build WAMR. HarfBuzz uses its instruction metering to limit how long a font may run.

   ```bash
   git clone https://github.com/bytecodealliance/wasm-micro-runtime build/wamr-src
   git -C build/wamr-src checkout a1153ed126ab20070c233e9c5f594d818ee7f0e9   # 2.4.3
   cmake -S build/wamr-src -B build/wamr-src/build -G Ninja -DCMAKE_BUILD_TYPE=Release \
     -DBUILD_SHARED_LIBS=ON -DWAMR_BUILD_INSTRUCTION_METERING=1 -DCMAKE_INSTALL_PREFIX="$PREFIX"
   cmake --build build/wamr-src/build
   cmake --install build/wamr-src/build
   ```

3. Build HarfBuzz with the Wasm shaper. The commits here and above are the ones this font is checked with.

   ```bash
   git clone https://github.com/harfbuzz/harfbuzz build/harfbuzz-src
   git -C build/harfbuzz-src checkout 55bf903bbe1ef1410afbb4e7eae613689ac165be   # 15.2.0 and later changes
   CPPFLAGS="-I$PREFIX/include" LDFLAGS="-L$PREFIX/lib -Wl,-rpath,$PREFIX/lib" \
     meson setup build/harfbuzz-src/build build/harfbuzz-src --prefix="$PREFIX" --libdir=lib \
     --buildtype=release -Dwasm=enabled -Dglib=enabled -Dcairo=enabled -Dfreetype=enabled \
     -Dtests=disabled -Ddocs=disabled
   meson install -C build/harfbuzz-src/build
   ```

4. Check that it worked. The list has to contain `wasm`.

   ```bash
   build/harfbuzz/bin/hb-shape --list-shapers
   ```

5. Draw some text with the font. HarfBuzz chooses the Wasm shaper by itself for a font with a `Wasm` table; `--shapers=ot` shows the same text without ruby.

   ```bash
   build/harfbuzz/bin/hb-view --font-size=64 --margin=48,16,16,16 -o build/out.png \
     build/furigana-wasm.ttf '今日は東京で美味しい寿司を食べた。'
   ```

### In other programs

A Linux program that uses the system's `libharfbuzz.so.0` can be started with this HarfBuzz instead. For example, with Pango's `pango-view` (package `pango1.0-tools`), after installing the font (copy it to `~/.local/share/fonts` and run `fc-cache`):

```bash
LD_LIBRARY_PATH=$PWD/build/harfbuzz/lib pango-view -q --no-display -o build/pango.png \
  --font='Sawarabi Mincho 40' --margin=40 --text='今日は東京で寿司を食べた。'
```

- The font keeps the name of the original, Sawarabi Mincho. If the original is installed too, remove it first, or the program may choose that one.
- The readings can be worse than with `hb-view`. Pango passes kanji and kana to HarfBuzz separately, so the font cannot see the kana that follow a kanji: 食べた gets しょく instead of た.
- Programs that contain their own HarfBuzz, such as Chrome and Firefox, are not affected by this. They would have to be built with the Wasm shaper themselves.

HarfBuzz's own description is in [docs/wasm-shaper.md](https://github.com/harfbuzz/harfbuzz/blob/main/docs/wasm-shaper.md).

## Replacing the model

```bash
sh wasm/check/check_model.sh
```

This builds the font with the newest model and checks it. If it passes, write that model's name in `analyzer/model.txt`. See [check/README.md](check/README.md).

## Where the ruby goes

- Kanji and Latin letters get ruby; kana, spaces, Arabic digits, symbols and emoji do not. When digits and kanji form one word, as in 100万, only 万 gets まん;
  a word of only Latin letters and digits, such as 12:00p.m., gets none. In a date that starts with the character of an era, such as 大5.9.4, only 大 gets たいしょう.
- The program works out the place of each reading from the free space around it: a long one is first made a little narrower, down to 80%, then reaches over its neighbours as far as it still needs and there is room; only if that is not enough is it made narrower still.
  The width of the text never changes. See [ruby/README.md](../ruby/README.md).

How it came to this, and the figures for speed and size, are in [docs/wasm-experiments.md](../docs/wasm-experiments.md) (in Japanese).

## Files

| File | Role |
| --- | --- |
| `src/lib.rs` | The module for HarfBuzz's Wasm shaper (exports only `shape`) |
| `make_font.py` | Adds `Wasm`, `Mrs ` (the model), the ruby glyphs (in 46 widths) and `Rby ` (how far ruby may reach, and the table from kana to ruby glyphs) to a font |
| `build_font.sh` | Does everything from converting the model to the font |
| `check/` | Replacing the model, and the checks |
